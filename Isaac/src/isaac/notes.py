"""Durable notes, segment generations, recovery and conflict-safe TXT saves."""
import hashlib
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .windows import known_folder


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Notes:
    def __init__(self, store, default_directory=None):
        self.store = store
        self.default_directory = default_directory
        for note in self.store.all("note"):
            if note["state"] == "taking":
                note["state"] = "paused"
                note["generation"] += 1
                self.store.put("note", note["id"], note)

    def directory(self):
        value = self.store.get("preference", "notes_directory")
        return Path(value or self.default_directory or (known_folder("Documents") / "Isaac voice"))

    def set_directory(self, value):
        if value is None:  # picker cancellation
            return self.directory()
        path = Path(value).absolute()
        if not path.is_dir():
            raise ValueError("Choose an existing directory")
        with tempfile.NamedTemporaryFile(dir=path, prefix=".isaac-probe-") as probe:
            probe.write(b"probe")
            probe.flush()
            os.fsync(probe.fileno())
        self.store.put("preference", "notes_directory", str(path))
        return path

    def restore_default(self):
        path = Path(self.default_directory or (known_folder("Documents") / "Isaac voice"))
        path.mkdir(parents=True, exist_ok=True)
        return self.set_directory(path)

    def start(self):
        active = next((n for n in self.store.all("note") if n["state"] == "taking"), None)
        if active:
            return active
        now = datetime.now(timezone.utc)
        key = uuid.uuid4().hex
        directory = self.directory()
        note = {"id": key, "title": f"Note — {now.astimezone():%Y-%m-%d %H:%M}",
                "created_at": now.isoformat(), "body": "", "provisional": "", "state": "taking",
                "generation": 1, "segments": [], "revision": 0,
                "directory": str(directory), "file_path": str(directory / f"{now.astimezone():%Y-%m-%d_%H-%M-%S}_{key[:12]}.txt"),
                "file_hash": None, "pending_hash": None}
        self.store.put("note", key, note)
        return note

    def get(self, key):
        note = self.store.get("note", key)
        if note is None:
            raise ValueError("Unknown note")
        return note

    def segment(self, key, generation, segment_id, text, committed=False):
        note = self.get(key)
        if note["generation"] != generation or note["state"] != "taking":
            return False
        identity = f"{generation}:{segment_id}"
        if identity in note["segments"]:
            return False
        if committed:
            note["segments"].append(identity)
            note["body"] += ("\n" if note["body"] else "") + text
            note["provisional"] = ""
        else:
            note["provisional"] = text
        note["revision"] += 1
        self.store.put("note", key, note)
        return True

    def edit(self, key, body, expected_revision):
        note = self.get(key)
        if note["revision"] != expected_revision:
            raise ValueError("Note changed; reload before editing")
        if note["state"] == "saved":
            raise ValueError("Saved-file editing requires reconciliation; create a revised copy")
        note.update(body=body, revision=note["revision"] + 1)
        self.store.put("note", key, note)
        return note

    def transition(self, key, state):
        if state not in {"taking", "paused", "cancelled"}:
            raise ValueError("Invalid note state")
        note = self.get(key)
        if note["state"] == "saved":
            raise ValueError("Saved note cannot resume")
        note.update(state=state, generation=note["generation"] + 1)
        self.store.put("note", key, note)
        return note

    def save(self, key):
        note = self.get(key)
        note.update(state="paused", generation=note["generation"] + 1)
        text = note["body"]
        if note["provisional"]:
            text += "\n\n[Provisional — review required]\n" + note["provisional"]
        data = text.encode("utf-8")
        expected = digest(data)
        note["pending_hash"] = expected
        self.store.put("note", key, note)  # durable intent before external write
        path = Path(note["file_path"])
        temp = None
        try:
            # Only the default first-use folder is created automatically.
            default = Path(self.default_directory or (known_folder("Documents") / "Isaac voice"))
            if path.parent == default:
                path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                if digest(path.read_bytes()) != expected:
                    raise FileExistsError("Existing file differs; preserved external edits. Choose a recovered-copy destination.")
            else:
                fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".isaac-", suffix=".tmp")
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                # Hard-link publishes a complete file atomically and cannot overwrite a raced-in file.
                os.link(temp, path)
            if digest(path.read_bytes()) != expected:
                raise OSError("Saved-file verification failed")
            note.update(state="saved", file_hash=expected, pending_hash=None)
            self.store.put("note", key, note)
            return path
        except OSError as exc:
            raise OSError(f"Draft retained; file save failed: {exc}") from exc
        finally:
            if temp and Path(temp).exists():
                Path(temp).unlink()

    def recover_to(self, key, directory):
        """Explicit Choose folder action for a failed write, never an automatic redirect."""
        path = Path(directory).absolute()
        if not path.is_dir():
            raise ValueError("Choose an existing directory")
        note = self.get(key)
        note["directory"] = str(path)
        note["file_path"] = str(path / (Path(note["file_path"]).stem + "_recovered.txt"))
        self.store.put("note", key, note)
        return self.save(key)
