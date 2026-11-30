"""Offscreen Qt integration tests. No real microphone, cloud, lock or browser."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"

import threading
from datetime import timedelta

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from isaac.controller import Controller
from isaac.storage import Store
from isaac.ui import Window


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    store = Store(tmp_path / "isaac.sqlite3")
    core = Controller(store, tmp_path / "notes", opener=lambda p: "launch mocked", power=lambda p: "power mocked")
    view = Window(core, tmp_path)
    yield view
    view.timer.stop()
    view.orb.hide()
    view.tray.hide()
    for card in view.cards.values():
        card.close()
    app.removeNativeEventFilter(view.native)
    view.hide()
    view.deleteLater()
    app.processEvents()
    store.close()


def test_ui_typed_note_editor_save(window):
    window.new_note()
    key = window.note_key
    window.editor.setPlainText("Open Chrome is only note text")
    assert window.core.notes.get(key)["body"] == "Open Chrome is only note text"
    window.note_action("save")
    assert window.core.notes.get(key)["state"] == "saved"
    assert window.editor.isReadOnly()


def test_picker_cancel_and_select(window, tmp_path, monkeypatch):
    old = window.core.notes.directory()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: "")
    window.pick_directory()
    assert window.core.notes.directory() == old
    selected = tmp_path / "picked"
    selected.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(selected))
    window.pick_directory()
    assert window.core.notes.directory() == selected
    assert window.location.text() == str(selected)


def test_fake_stt_partial_commit_copy_and_stale(window):
    window.new_note()
    key = window.note_key
    generation = window.core.notes.get(key)["generation"]
    event = {"note_id": key, "generation": generation, "segment": "1", "text": "Hello"}
    window.dictation_event("partial", event)
    assert window.core.notes.get(key)["provisional"] == "Hello"
    window.dictation_event("committed", event)
    window.dictation_event("committed", event)
    assert window.core.notes.get(key)["body"] == "Hello"
    window.note_action("paused")
    window.dictation_event("committed", dict(event, segment="2", text="stale"))
    assert window.core.notes.get(key)["body"] == "Hello"


def test_fake_stt_controls_literal_and_finalization(window):
    window.new_note()
    key = window.note_key
    generation = window.core.notes.get(key)["generation"]
    def event(segment, text):
        window.dictation_event("committed", {"note_id": key, "generation": generation, "segment": segment, "text": text})
    event("0", "Zic literal")
    event("1", "Stop")
    event("2", "stop at the shop")
    event("3", "Stop")
    assert window.pending_note_action == "save"
    window.dictation_event("closed", {"note_id": key, "generation": generation, "seconds": 1, "provisional": ""})
    note = window.core.notes.get(key)
    assert note["state"] == "saved"
    assert note["body"] == "Stop\nstop at the shop"


def test_reminder_cards_hide_without_acknowledgement(window):
    now = window.core.reminders.clock()
    window.core.reminders.create("Fixture card", now + timedelta(seconds=1))
    window.core.reminders.clock = lambda: now + timedelta(seconds=2)
    window.tick()
    assert len(window.cards) == 1
    key = next(iter(window.cards))
    window.cards[key].close()
    window.tick()
    assert window.core.reminders.occurrence(key)["state"] == "pending"
    window.dismiss(key)
    assert window.core.reminders.occurrence(key)["state"] == "dismissed"


def test_delayed_voice_tool_and_idempotency(window):
    def request(text, key, generation=None):
        data = {"args": {"text": text, "request_id": key}, "generation": window.core.gate.generation if generation is None else generation,
                "done": threading.Event(), "result": None}
        window.handle_tool(data)
        assert data["done"].is_set()
        return data["result"]
    initial = window.core.gate.generation
    window.core.gate.cancel()
    assert request("open report", "stale", initial)["status"] == "denied"
    first = request("find report", "stable")
    assert request("find report", "stable") == first
    assert request("find changed", "stable")["status"] == "denied"
    assert request("Isaac sleep", "power")["status"] == "denied"
    window.new_note()
    assert request("open Chrome", "note")["status"] == "denied"


def test_privacy_hides_cards_and_pauses_notes(window):
    window.new_note()
    key = window.note_key
    window.privacy(True)
    assert window.core.notes.get(key)["state"] == "paused"
    assert not window.isVisible()
    assert window.core.gate.blocked
    window.privacy(False)
    assert window.core.notes.get(key)["state"] == "paused"
    assert window.lease.owner is None


def test_quit_close_event_accepts_without_tray_notice(window):
    from PySide6.QtGui import QCloseEvent
    window.exiting = True
    event = QCloseEvent()
    window.closeEvent(event)
    assert event.isAccepted()


def test_failed_editor_checkpoint_retains_visible_text(window, monkeypatch):
    window.new_note()
    original = window.core.notes.edit
    def fail(*args):
        raise OSError("disk full")
    monkeypatch.setattr(window.core.notes, "edit", fail)
    window.editor.setPlainText("Retain this unsaved text")
    window.note_action("save")
    assert window.editor_unsaved
    assert window.editor.toPlainText() == "Retain this unsaved text"
    monkeypatch.setattr(window.core.notes, "edit", original)
    window.note_action("save")
    assert not window.editor_unsaved
    assert window.core.notes.get(window.note_key)["body"] == "Retain this unsaved text"


def test_dictation_lifecycle_waits_for_close_and_literal_protects(window):
    window.new_note()
    key = window.note_key
    generation = window.core.notes.get(key)["generation"]
    actions = []
    window.core.power = lambda op: actions.append(op) or "mock accepted"
    window.dictation_event("committed", {"note_id": key, "generation": generation, "segment": "1", "text": "Isaac lock"})
    assert not actions
    assert window.core.notes.get(key)["body"] == ""
    window.dictation_event("closed", {"note_id": key, "generation": generation, "seconds": 1, "provisional": ""})
    assert actions == ["lock"]
