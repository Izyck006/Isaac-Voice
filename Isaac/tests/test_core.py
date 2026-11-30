import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from isaac.browser import normalize_url
from isaac.controller import Controller
from isaac.notes import Notes
from isaac.policy import AudioLease, Gate
from isaac.reminders import Reminders, localize, parse_request
from isaac.resolver import Resolver
from isaac.storage import Store


@pytest.fixture
def store(tmp_path):
    value = Store(tmp_path / "state.sqlite3")
    yield value
    value.close()


@pytest.fixture
def notes(store, tmp_path):
    return Notes(store, tmp_path / "notes")


def test_notes_save_retry_and_recovery(notes, store):
    note = notes.start()
    notes.segment(note["id"], 1, "s1", "Hello Nigerian names: Isaac, Kano, 2.0", True)
    assert not notes.segment(note["id"], 1, "s1", "duplicate timestamps", True)
    notes.segment(note["id"], 1, "s2", "uncertain")
    Notes(store, notes.default_directory)
    assert notes.get(note["id"])["state"] == "paused"
    assert not notes.segment(note["id"], 1, "late", "stale", True)
    path = notes.save(note["id"])
    assert path.read_text(encoding="utf-8") == "Hello Nigerian names: Isaac, Kano, 2.0\n\n[Provisional — review required]\nuncertain"
    assert notes.save(note["id"]) == path
    assert len(list(path.parent.glob("*.txt"))) == 1


def test_note_external_edit_preserved(notes):
    note = notes.start()
    path = notes.save(note["id"])
    path.write_text("External edit", encoding="utf-8")
    with pytest.raises(OSError, match="Draft retained"):
        notes.save(note["id"])
    assert path.read_text() == "External edit"
    assert notes.get(note["id"])["state"] == "paused"


def test_directory_changes_and_cancel(notes, tmp_path):
    first = notes.start()
    notes.transition(first["id"], "paused")
    selected = tmp_path / "custom"
    selected.mkdir()
    notes.set_directory(selected)
    notes.set_directory(None)
    second = notes.start()
    assert first["directory"] != second["directory"]
    assert Path(second["directory"]) == selected
    assert Notes(notes.store, notes.default_directory).directory() == selected
    with pytest.raises(ValueError):
        notes.set_directory(tmp_path / "missing")
    assert notes.directory() == selected


def test_failed_write_retains_text(notes, tmp_path):
    custom = tmp_path / "custom"
    custom.mkdir()
    notes.set_directory(custom)
    note = notes.start()
    notes.segment(note["id"], 1, "1", "Retain this", True)
    custom.rmdir()
    with pytest.raises(OSError, match="Draft retained"):
        notes.save(note["id"])
    assert notes.get(note["id"])["body"] == "Retain this"
    assert not custom.exists()
    custom.mkdir()
    assert notes.save(note["id"]).read_text() == "Retain this"


def test_failed_database_prevents_file_write(notes, monkeypatch):
    note = notes.start()
    def fail(*args):
        raise OSError("disk full")
    monkeypatch.setattr(notes.store, "put", fail)
    with pytest.raises(OSError):
        notes.save(note["id"])
    assert not Path(note["file_path"]).exists()


def test_destination_race_does_not_overwrite(notes, monkeypatch):
    note = notes.start()
    original = os.link
    def race(source, destination):
        Path(destination).write_text("Other writer")
        original(source, destination)
    monkeypatch.setattr(os, "link", race)
    with pytest.raises(OSError):
        notes.save(note["id"])
    assert Path(note["file_path"]).read_text() == "Other writer"


@pytest.mark.parametrize("text", ["open Chrome", "stop at the shop", "Dismiss", "Isaac", "select 1", "delete this file"])
def test_dictated_content_never_executes(store, tmp_path, text):
    launched = []
    core = Controller(store, tmp_path / "notes", opener=launched.append, power=launched.append)
    core.execute("Zic take")
    key = core.active_note
    core.execute(text)
    assert core.notes.get(key)["body"] == text
    assert not launched


def test_literal_stop_and_lifecycle(store, tmp_path):
    actions = []
    core = Controller(store, tmp_path / "notes", power=lambda op: actions.append(op) or "accepted")
    core.execute("Zic take")
    key = core.active_note
    core.execute("Zic literal")
    core.execute("Isaac sleep")
    core.execute("Zic literal")
    core.execute("Stop")
    assert not actions
    assert core.notes.get(key)["body"] == "Isaac sleep\nStop"
    result = core.execute("Stop!")
    assert result.status == "success"
    assert core.notes.get(key)["state"] == "saved"
    core.execute("Isaac lock")
    assert actions == ["lock"]
    core.execute("Isaac turn off")
    assert core.exit_requested and actions == ["lock"]


def test_checkpoint_failure_blocks_sleep(store, tmp_path, monkeypatch):
    actions = []
    core = Controller(store, tmp_path / "notes", power=actions.append)
    core.execute("Zic take")
    monkeypatch.setattr(core.notes, "transition", lambda *args: (_ for _ in ()).throw(OSError("disk full")))
    assert core.execute("Isaac sleep").status == "failed"
    assert not actions


def test_resolver_exact_duplicates_fuzzy_numbers_alias(store, tmp_path):
    root = tmp_path / "fixtures"
    root.mkdir()
    for folder in ("a", "b"):
        (root / folder).mkdir()
        (root / folder / "report.txt").write_text("fixture")
    (root / "Mentally.S01E02.mp4").write_text("fixture")
    (root / "version2.0.txt").write_text("fixture")
    resolver = Resolver(store)
    resolver.add_root(root)
    resolver.index()
    assert resolver.resolve("report")["status"] == "needs_selection"
    assert resolver.resolve("Mentally.S01E02")["status"] == "success"
    assert resolver.resolve("Mentally.S01E20")["status"] == "not_found"
    assert resolver.resolve("version2")["status"] == "not_found"
    assert resolver.resolve("episode two point O")["status"] == "needs_selection"
    assert resolver.resolve("Mentally.S01E02x")["status"] == "needs_selection"
    target = resolver.resolve("version2.0")["candidates"][0]
    resolver.alias("my version", target)
    assert Resolver(store).resolve("my version")["status"] == "success"
    Path(target["path"]).unlink()
    assert resolver.resolve("my version")["status"] == "not_found"


def test_outside_root_and_scripts_denied(store, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "private.txt"
    outside.write_text("private")
    (root / "launch.ps1").write_text("bad")
    (root / ".env").write_text("secret")
    resolver = Resolver(store)
    resolver.add_root(root)
    assert resolver.index() == []
    with pytest.raises(PermissionError):
        resolver.validate({"path": str(outside), "identity": []})


def test_pending_expiry_cancel_and_audio_ownership():
    now = [0]
    gate = Gate(lambda: now[0])
    gate.offer(["a"], "open")
    now[0] = 31
    with pytest.raises(ValueError):
        gate.select(0)
    generation = gate.generation
    gate.cancel()
    with pytest.raises(PermissionError):
        gate.check(generation)
    lease = AudioLease()
    lease.acquire("agent")
    with pytest.raises(RuntimeError):
        lease.acquire("stt")
    lease.release("other")
    assert lease.owner == "agent"
    lease.release("agent")
    lease.acquire("stt")


def test_reminder_restart_snooze_dismiss_recurrence(store):
    now = [datetime(2026, 11, 17, 8, tzinfo=timezone.utc)]
    reminders = Reminders(store, lambda: now[0])
    due = now[0] + timedelta(minutes=1)
    saved = reminders.create("Do not execute: open Chrome", due, recurrence="daily", request_id="request-1")
    assert reminders.create(saved["text"], due, recurrence="daily", request_id="request-1") == saved
    now[0] += timedelta(days=3)
    occurrence = reminders.reconcile()[0]
    assert occurrence["missed_count"] == 3
    assert len(Reminders(store, lambda: now[0]).reconcile()) == 1
    reminders.snooze(occurrence["id"])
    assert reminders.reconcile() == []
    now[0] += timedelta(minutes=10)
    assert reminders.reconcile()[0]["original_due"] == due.isoformat()
    reminders.dismiss(occurrence["id"])
    assert reminders.dismiss(occurrence["id"])["state"] == "dismissed"
    remaining = reminders.reconcile()
    assert len(remaining) == 1  # A new daily occurrence became due during the snooze.
    assert remaining[0]["id"] != occurrence["id"]
    assert store.get("reminder", "request-1")["state"] == "scheduled"


def test_reminder_parse_ambiguous_and_dst():
    now = datetime(2026, 11, 17, 22, 59, tzinfo=timezone.utc)
    body, due = parse_request("Remind me tomorrow at 9 a.m. to submit report", now)
    assert body == "submit report"
    assert due == datetime(2026, 11, 18, 8, tzinfo=timezone.utc)
    assert parse_request("Remind me in 20 minutes to check", now)[1] == now + timedelta(minutes=20)
    with pytest.raises(ValueError):
        parse_request("Remind me at seven", now)
    with pytest.raises(ValueError):
        localize(datetime(2026, 3, 8, 2, 30), "America/New_York")
    with pytest.raises(ValueError):
        localize(datetime(2026, 11, 1, 1, 30), "America/New_York")


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///C:/secret", "https://user:password@host", "https://a.com\nmalicious"])
def test_unsafe_urls(url):
    with pytest.raises(ValueError):
        normalize_url(url)


def test_url_and_untrusted_source(store, tmp_path):
    assert normalize_url("house dot com") == "https://house.com"
    core = Controller(store, tmp_path / "notes")
    assert core.execute("Isaac sleep", source="document").status == "denied"
    generation = core.gate.generation
    core.execute("cancel")
    assert core.execute("open report", source="live", generation=generation).status == "failed"
