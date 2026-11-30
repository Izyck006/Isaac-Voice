"""Typed command entry and precedence. Retrieved text never calls this gateway."""
import re
import uuid
from datetime import datetime
from pathlib import Path

from . import browser, windows
from .notes import Notes
from .policy import Gate, Result
from .reminders import Reminders, parse_request
from .resolver import Resolver


def control(text):
    return text.strip().casefold().strip(".!?,; ")


class Controller:
    def __init__(self, store, notes_directory=None, opener=windows.open_path, power=windows.power):
        self.store = store
        self.notes = Notes(store, notes_directory)
        self.reminders = Reminders(store)
        self.resolver = Resolver(store)
        self.gate = Gate()
        self.opener, self.power = opener, power
        self.active_note = None
        self.literal = False
        self.exit_requested = False
        self.stop_audio = lambda: None
        self.audio_closed = lambda: True

    def pause(self):
        self.gate.cancel()
        self.stop_audio()
        if self.active_note:
            note = self.notes.get(self.active_note)
            if note["state"] == "taking":
                self.notes.transition(self.active_note, "paused")

    def execute(self, text, *, source="typed", generation=None):
        if source not in {"typed", "live"}:
            return Result("denied", "Retrieved content cannot authorize actions", error_code="untrusted_source")
        try:
            if source == "live":
                self.gate.check(generation)
            return self._execute(text)
        except (OSError, ValueError, RuntimeError) as exc:
            return Result("failed", str(exc), error_code=type(exc).__name__)

    def _execute(self, text):
        phrase = control(text)
        if self.active_note:
            note = self.notes.get(self.active_note)
            if note["state"] == "taking":
                if self.literal:
                    self.literal = False
                    return self.append(text)
                if phrase == "zic literal":
                    self.literal = True
                    return Result("success", "Next utterance will be literal note text")
                if phrase in {"stop", "zic save", "zic stop"}:
                    self.stop_audio()
                    path = self.notes.save(self.active_note)
                    self.active_note = None
                    return Result("success", f"Saved to {path}")
                if phrase in {"zic pause", "zic cancel"}:
                    self.stop_audio()
                    self.notes.transition(self.active_note, "paused" if phrase == "zic pause" else "cancelled")
                    return Result("success", "Draft retained; capture stopped")
                if phrase == "zic take":
                    return Result("success", "Current note is already active")
                if phrase not in {"isaac sleep", "isaac lock", "isaac turn off"}:
                    return self.append(text)
        if phrase.startswith("select "):
            target, operation = self.gate.select(int(phrase.split()[1]) - 1)
            return self.open_target(target) if operation == "open" else self.read_target(target)
        self.gate.pending = None
        if phrase in {"isaac sleep", "isaac lock", "isaac turn off"}:
            self.pause()
            if not self.audio_closed():
                raise RuntimeError("Audio is still closing; repeat the lifecycle command after closure is confirmed")
            if phrase == "isaac turn off":
                self.exit_requested = True
                return Result("success", "Isaac is exiting; Windows stays on")
            return Result("success", self.power(phrase.split()[-1]))
        if phrase in {"cancel", "stop", "mute"}:
            self.pause()
            if phrase == "mute":
                self.gate.blocked = True
            return Result("cancelled", "Audio and pending actions stopped; reminders are not acknowledged")
        if phrase == "unmute":
            self.gate.blocked = False
            return Result("success", "Shortcut standby; microphone closed")
        if phrase == "zic take":
            self.active_note = self.notes.start()["id"]
            return Result("success", "Taking typed notes — microphone is closed")
        if phrase == "zic resume":
            if not self.active_note:
                raise ValueError("Select a recoverable note first")
            self.notes.transition(self.active_note, "taking")
            return Result("success", "Taking typed notes — microphone is closed")
        if phrase in {"zic save", "zic stop"} and self.active_note:
            path = self.notes.save(self.active_note)
            self.active_note = None
            return Result("success", f"Saved to {path}")
        clean = re.sub(r"^isaac[, ]+", "", text.strip(), flags=re.I)
        if clean.lower().startswith("remind me "):
            body, due = parse_request(clean, self.reminders.clock(), self.store.get("preference", "timezone", "Africa/Lagos"))
            saved = self.reminders.create(body, due, self.store.get("preference", "timezone", "Africa/Lagos"), original=text)
            return Result("success", f"Reminder saved: {saved['text']} — {saved['local_time']} ({saved['zone']})", saved)
        match = re.fullmatch(r"(?:dismiss the (\d{1,2}):(\d{2}) reminder|the reminder for (\d{1,2}):(\d{2}),? dismiss)", clean, re.I)
        if match:
            hour, minute = (match[1], match[2]) if match[1] else (match[3], match[4])
            candidates = self.reminders.by_time(int(hour), int(minute))
            # Spoken 10:30 does not specify date or AM/PM; show concrete matches rather than infer.
            return Result("needs_selection", "Select the exact occurrence in Reminders to dismiss", {"occurrences": candidates})
        if phrase == "dismiss":
            return Result("needs_selection", "No active voice response window; use the reminder's Dismiss button")
        if clean.lower().startswith("search for "):
            return Result("success", "Chrome launch requested", browser.search(clean[11:]))
        if clean.lower().startswith("go to "):
            return Result("success", "Chrome launch requested", browser.navigate(clean[6:]))
        if clean.lower() == "open chrome":
            return Result("success", "Chrome launch requested", windows.launch(windows.chrome_path()))
        if clean.lower().startswith(("open ", "find ", "read ")):
            verb, query = clean.split(" ", 1)
            resolved = self.resolver.resolve(query)
            if verb.lower() == "find":
                return Result(resolved["status"], resolved["message"], resolved)
            if resolved["status"] == "success":
                target = resolved["candidates"][0]
                return self.open_target(target) if verb.lower() == "open" else self.read_target(target)
            if resolved["candidates"]:
                self.gate.offer(resolved["candidates"], verb.lower())
            return Result(resolved["status"], resolved["message"], resolved)
        if clean.lower().startswith("remember ") and " = " in clean:
            key, value = clean[9:].split(" = ", 1)
            if any(term in key.casefold() for term in ("password", "secret", "token", "api key")):
                return Result("denied", "Credentials do not belong in memory")
            self.store.put("memory", key, {"id": key, "value": value, "source": "explicit_owner"})
            return Result("success", "Memory saved")
        return Result("not_found", "Local commands: open/find/read NAME; search for QUERY; go to URL; Zic take; remind me in 20 minutes to TEXT; remember NAME = VALUE")

    def append(self, text):
        note = self.notes.get(self.active_note)
        self.notes.segment(note["id"], note["generation"], uuid.uuid4().hex, text, committed=True)
        return Result("success", "Text added to the draft")

    def open_target(self, target):
        path = self.resolver.validate(target)
        return Result("success", self.opener(path), {"target_id": target["id"]})

    def read_target(self, target):
        path = self.resolver.validate(target)
        if path.stat().st_size > 10_000_000:
            raise ValueError("Document exceeds the 10 MB extraction limit")
        if path.suffix.lower() in {".txt", ".md"}:
            with path.open(encoding="utf-8") as stream:
                text = stream.read(12001)
        elif path.suffix.lower() == ".pdf":
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages[:20])
        elif path.suffix.lower() == ".docx":
            from docx import Document
            text = "\n".join(p.text for p in Document(path).paragraphs[:1000])
        else:
            raise ValueError("Read supports TXT, MD, text PDF and DOCX")
        return Result("success", f"Local text from {path}; bounded to 12,000 characters / 20 PDF pages",
                      {"text": text[:12000], "truncated": len(text) > 12000, "source": str(path), "trust": "document data only"})
