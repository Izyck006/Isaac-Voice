"""Native Qt UI; provider workers deliver queued signals, never touch SQLite/widgets."""
import ctypes
import json
import os
import threading
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal, QObject, QPoint, QAbstractNativeEventFilter
from PySide6.QtGui import QAction, QIcon, QPainter, QColor, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QLineEdit, QPlainTextEdit, QTabWidget, QListWidget, QListWidgetItem,
    QFileDialog, QMessageBox, QInputDialog, QMenu, QSystemTrayIcon, QComboBox, QCheckBox)

from .controller import control
from .dictation import DictationAdapter
from .policy import AudioLease
from .reminders import localize
from .voice import ConversationAdapter, save_credential
from .windows import open_path


class Bus(QObject):
    voice = Signal(str, object)
    dictation = Signal(str, object)
    tool = Signal(object)
    indexed = Signal(object)


def button(text, callback, layout):
    widget = QPushButton(text)
    widget.clicked.connect(callback)
    layout.addWidget(widget)
    return widget


class Orb(QWidget):
    def __init__(self, window):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.window = window
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(52, 52)
        self.offset = None
        self.moved = False
        rect = QApplication.primaryScreen().availableGeometry()
        saved = window.core.store.get("preference", "orb_position", [rect.right() - 68, rect.top() + 80])
        self.move(*saved)
        self.clamp()
        self.setAccessibleName("Isaac — shortcut ready")
        for screen in QApplication.screens():
            screen.availableGeometryChanged.connect(self.clamp)

    def clamp(self, *unused):
        screen = QApplication.screenAt(self.pos()) or QApplication.primaryScreen()
        rect = screen.availableGeometry()
        x = min(max(self.x(), rect.left()), rect.right() - self.width())
        y = min(max(self.y(), rect.top()), rect.bottom() - self.height())
        if x + self.width() > rect.right() - 240:
            y = max(y, rect.top() + 80)
        self.move(x, y)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#172033"))
        painter.setPen(QColor("#47bf9c" if self.window.core.active_note else "#8fa2bd"))
        painter.drawEllipse(3, 3, 46, 46)
        painter.setPen(QColor("white"))
        painter.drawText(self.rect(), Qt.AlignCenter, "✎" if self.window.core.active_note else "I")

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.window.menu.exec(event.globalPosition().toPoint())
        else:
            self.offset = event.globalPosition().toPoint() - self.pos()
            self.moved = False

    def mouseMoveEvent(self, event):
        if self.offset is not None:
            self.move(event.globalPosition().toPoint() - self.offset)
            self.clamp()
            self.moved = True

    def mouseReleaseEvent(self, event):
        if self.offset is not None:
            self.window.core.store.put("preference", "orb_position", [self.x(), self.y()])
            if not self.moved:
                self.window.show_panel()
        self.offset = None


class NativeEvents(QAbstractNativeEventFilter):
    def __init__(self, window):
        super().__init__()
        self.window = window

    def nativeEventFilter(self, event_type, message):
        if os.name != "nt":
            return False, 0
        from ctypes.wintypes import MSG
        msg = MSG.from_address(int(message))
        if msg.message == 0x0312:  # WM_HOTKEY
            self.window.show_panel()
            self.window.talk()
        elif msg.message == 0x02B1:  # WM_WTSSESSION_CHANGE
            if msg.wParam == 7:
                self.window.privacy(True)
            elif msg.wParam == 8:
                self.window.privacy(False)
        elif msg.message == 0x0218:  # WM_POWERBROADCAST
            if msg.wParam == 4:
                self.window.privacy(True)
            elif msg.wParam in {7, 18}:
                self.window.privacy(False)
        return False, 0


class Window(QMainWindow):
    def __init__(self, core, data_dir):
        super().__init__()
        self.core, self.data_dir = core, Path(data_dir)
        self.locked = False
        self.exiting = False
        self.bus = Bus()
        self.lease = AudioLease()
        self.voice = ConversationAdapter(self.lease, self.bus.voice.emit, self.dispatch_tool)
        self.stt = DictationAdapter(self.lease, self.bus.dictation.emit)
        self.core.stop_audio = self.stop_audio
        self.core.audio_closed = lambda: self.lease.owner is None
        self.bus.voice.connect(self.voice_event)
        self.bus.dictation.connect(self.dictation_event)
        self.bus.tool.connect(self.handle_tool)
        self.bus.indexed.connect(self.indexed)
        self.pending_note_action = None
        self.pending_lifecycle = None
        self.pre_lock_muted = False
        self.note_key = None
        self.loading_note = False
        self.editor_unsaved = False
        self.cards = {}
        self.setWindowTitle("Isaac — local assistant")
        self.resize(780, 620)
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.build_commands()
        self.build_notes()
        self.build_reminders()
        self.build_settings()
        self.build_memory()
        self.build_usage()
        self.menu = QMenu()
        for label, callback in [("Open Isaac", self.show_panel), ("Talk", self.talk), ("Take note", self.new_note),
                                ("Notes", lambda: self.open_tab(1)), ("Reminders", lambda: self.open_tab(2)),
                                ("Mute / stop", lambda: self.run_command("mute")), ("Usage", lambda: self.open_tab(5)),
                                ("Memory", lambda: self.open_tab(4)), ("Settings", lambda: self.open_tab(3)), ("Quit", self.quit)]:
            self.menu.addAction(label, callback)
        pixmap = QPixmap(32, 32)
        pixmap.fill(QColor("#253957"))
        self.tray = QSystemTrayIcon(QIcon(pixmap), self)
        self.tray.setToolTip("Isaac — shortcut standby; microphone closed")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda reason: self.show_panel() if reason == QSystemTrayIcon.Trigger else None)
        self.tray.show()
        self.orb = Orb(self)
        if core.store.get("preference", "show_orb", True):
            self.orb.show()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(5000)
        self.native = NativeEvents(self)
        QApplication.instance().installNativeEventFilter(self.native)
        self.hotkey_registered = False
        if os.name == "nt" and os.getenv("QT_QPA_PLATFORM") != "offscreen":
            self.hotkey_registered = bool(ctypes.windll.user32.RegisterHotKey(int(self.winId()), 1, 0x4003, 0x20))
            if not self.hotkey_registered:
                self.log("Ctrl+Alt+Space registration failed or conflicts; use Talk")
            ctypes.windll.wtsapi32.WTSRegisterSessionNotification(int(self.winId()), 0)
        self.refresh_notes()
        self.refresh_memory()
        self.refresh_reminders()

    def page(self, name):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        self.tabs.addTab(widget, name)
        return layout

    def build_commands(self):
        layout = self.page("Commands")
        self.state = QLabel("Shortcut standby • microphone closed • cloud disconnected")
        self.state.setWordWrap(True)
        layout.addWidget(self.state)
        self.transcript = QPlainTextEdit()
        self.transcript.setReadOnly(True)
        layout.addWidget(self.transcript)
        self.command = QLineEdit()
        self.command.setPlaceholderText("open NAME · search for QUERY · Zic take · remind me in 20 minutes to …")
        self.command.returnPressed.connect(self.submit)
        layout.addWidget(self.command)
        row = QHBoxLayout()
        layout.addLayout(row)
        button("Run typed command", self.submit, row)
        button("Talk", self.talk, row)
        button("Emergency stop", lambda: self.run_command("cancel"), row)
        self.choices = QListWidget()
        self.choices.itemDoubleClicked.connect(lambda item: self.run_command(f"select {self.choices.row(item) + 1}"))
        layout.addWidget(self.choices)
        layout.addWidget(QLabel("Double-click a candidate to select it. Choices expire after 30 seconds or a new command."))

    def build_notes(self):
        layout = self.page("Notes")
        row = QHBoxLayout()
        layout.addLayout(row)
        button("New typed note", self.new_note, row)
        button("Start cloud dictation", self.start_dictation, row)
        button("Pause", lambda: self.note_action("paused"), row)
        button("Resume typed", self.resume_note, row)
        button("Save / retry TXT", lambda: self.note_action("save"), row)
        button("Cancel capture", lambda: self.note_action("cancelled"), row)
        self.note_list = QListWidget()
        self.note_list.itemClicked.connect(self.load_note)
        layout.addWidget(self.note_list)
        self.note_state = QLabel("No note selected. Drafts recover after restart; capture never restarts automatically.")
        self.note_state.setWordWrap(True)
        layout.addWidget(self.note_state)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Typed note text; this editor never interprets commands")
        self.editor.textChanged.connect(self.edit_note)
        layout.addWidget(self.editor)
        self.provisional = QLabel()
        self.provisional.setWordWrap(True)
        layout.addWidget(self.provisional)
        row = QHBoxLayout()
        layout.addLayout(row)
        button("Open saved file", self.open_note, row)
        button("Choose recovery folder", self.recover_note, row)

    def build_reminders(self):
        layout = self.page("Reminders")
        label = QLabel("Alerts require Isaac running and Windows awake. Sleep / Quit defer alerts until reopening.\nDismiss acknowledges receipt, not task completion. Closing a card does not dismiss it.")
        label.setWordWrap(True)
        layout.addWidget(label)
        self.reminder_text = QLineEdit()
        self.reminder_text.setPlaceholderText("Reminder text")
        self.due_text = QLineEdit()
        self.due_text.setPlaceholderText("Local due time: YYYY-MM-DD HH:MM")
        self.zone = QLineEdit(self.core.store.get("preference", "timezone", "Africa/Lagos"))
        self.repeat = QComboBox()
        self.repeat.addItems(["none", "daily", "weekly"])
        for widget in (self.reminder_text, self.due_text, self.zone, self.repeat):
            layout.addWidget(widget)
        button("Create reminder", self.create_reminder, layout)
        self.reminder_list = QListWidget()
        layout.addWidget(self.reminder_list)
        row = QHBoxLayout()
        layout.addLayout(row)
        button("Dismiss occurrence", self.dismiss_selected, row)
        button("Snooze 10 minutes", self.snooze_selected, row)
        button("Cancel future schedule", self.cancel_schedule, row)

    def build_settings(self):
        layout = self.page("Settings")
        layout.addWidget(QLabel("Notes → Save location (new notes only; active drafts retain their destination)"))
        self.location = QLabel(str(self.core.notes.directory()))
        self.location.setWordWrap(True)
        layout.addWidget(self.location)
        row = QHBoxLayout()
        layout.addLayout(row)
        button("Edit", self.pick_directory, row)
        button("Open folder", lambda: self.safe(lambda: open_path(self.core.notes.directory())), row)
        button("Restore default", self.restore_directory, row)
        button("Choose approved resource root and index", self.pick_root, layout)
        button("Preview file operation", self.organize, layout)
        self.root_label = QLabel("Approved roots: " + ", ".join(self.core.resolver.roots()))
        self.root_label.setWordWrap(True)
        layout.addWidget(self.root_label)
        self.agent_id = QLineEdit(self.core.store.get("preference", "agent_id", ""))
        self.agent_id.setPlaceholderText("ElevenLabs private agent ID")
        layout.addWidget(self.agent_id)
        button("Save agent ID", lambda: self.core.store.put("preference", "agent_id", self.agent_id.text().strip()), layout)
        button("Store API key in Windows Credential Manager", self.key_dialog, layout)
        self.consent = QCheckBox("Enable cloud voice: audio goes to ElevenLabs; account retention/billing apply")
        self.consent.setChecked(self.core.store.get("preference", "cloud_consent", False))
        self.consent.toggled.connect(lambda value: self.core.store.put("preference", "cloud_consent", value))
        layout.addWidget(self.consent)
        self.show_orb = QCheckBox("Show movable status indicator")
        self.show_orb.setChecked(self.core.store.get("preference", "show_orb", True))
        self.show_orb.toggled.connect(self.toggle_orb)
        layout.addWidget(self.show_orb)
        info = QLabel("Hands-free wake, automatic startup and visual control are not enabled in this build.\nVoice is an experimental integration requiring account and hardware verification.\nUse config/agent_prompt.txt and config/client_tools.json to configure your agent. No key belongs in chat.")
        info.setWordWrap(True)
        layout.addWidget(info)
        layout.addStretch()

    def build_memory(self):
        layout = self.page("Memory")
        layout.addWidget(QLabel("Explicit memory: type remember NAME = VALUE. Credentials are excluded."))
        self.memory_list = QListWidget()
        layout.addWidget(self.memory_list)
        button("Forget selected", self.forget_memory, layout)
        button("Refresh", self.refresh_memory, layout)

    def build_usage(self):
        layout = self.page("Usage")
        self.usage_label = QLabel()
        self.usage_label.setWordWrap(True)
        layout.addWidget(self.usage_label)
        layout.addWidget(QLabel("Local cap: 30 minutes/day combined; session cap: 10 minutes; conversation idle: 60 seconds.\nProvider charges are unknown. Local elapsed time is not a bill or a guarantee of provider usage."))
        button("Refresh", self.refresh_usage, layout)
        layout.addStretch()
        self.refresh_usage()

    def safe(self, callback):
        try:
            return callback()
        except Exception as exc:
            self.log(f"Failed: {exc}")
            self.state.setText(f"Error — {exc}")
            return None

    def log(self, message):
        if not self.locked:
            self.transcript.appendPlainText(str(message))

    def show_panel(self):
        if not self.locked:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def open_tab(self, index):
        self.tabs.setCurrentIndex(index)
        self.show_panel()

    def submit(self):
        text = self.command.text().strip()
        self.command.clear()
        if text:
            self.log("> " + text)
            self.run_command(text)

    def run_command(self, text):
        if self.locked:
            return
        if self.lease.owner == "dictation":
            self.stt.stop()
            self.log("Stopping dictation; wait for final text before another command")
            return
        result = self.core.execute(text)
        self.present_result(result)
        self.refresh_notes()
        self.refresh_memory()
        self.refresh_reminders()
        if self.core.exit_requested:
            self.quit()

    def present_result(self, result):
        self.log(f"{result.status}: {result.message}")
        self.choices.clear()
        for candidate in result.data.get("candidates", []):
            self.choices.addItem(candidate["path"])
        if "text" in result.data:
            self.log(result.data["text"])
        self.state.setText(result.message)

    def new_note(self):
        if self.lease.owner:
            self.log("End the current audio session before creating a note")
            return
        result = self.core.execute("Zic take")
        self.present_result(result)
        self.note_key = self.core.active_note
        self.refresh_notes()
        self.show_note()
        self.open_tab(1)

    def refresh_notes(self):
        self.note_list.clear()
        for note in reversed(self.core.store.all("note")):
            item = QListWidgetItem(f"{note['title']} — {note['state']}")
            item.setData(Qt.UserRole, note["id"])
            self.note_list.addItem(item)
        if hasattr(self, "orb"):
            self.orb.update()

    def load_note(self, item):
        if self.editor_unsaved:
            self.log("Current editor text was not checkpointed; retry saving before switching notes")
            return
        if self.lease.owner == "dictation":
            self.log("Pause dictation before switching notes")
            return
        if self.core.active_note:
            current = self.core.notes.get(self.core.active_note)
            if current["state"] == "taking":
                self.core.notes.transition(current["id"], "paused")
        self.note_key = item.data(Qt.UserRole)
        self.core.active_note = self.note_key if self.core.notes.get(self.note_key)["state"] != "saved" else None
        self.show_note()

    def show_note(self):
        if not self.note_key:
            return
        note = self.core.notes.get(self.note_key)
        self.loading_note = True
        self.editor.setPlainText(note["body"])
        self.editor.setReadOnly(note["state"] == "saved" or self.lease.owner == "dictation")
        self.loading_note = False
        self.provisional.setText("Provisional — review required: " + note["provisional"] if note["provisional"] else "")
        self.note_state.setText(f"{note['state']} • {note['file_path']}")

    def edit_note(self):
        if self.loading_note or not self.note_key:
            return
        note = self.core.notes.get(self.note_key)
        try:
            self.core.notes.edit(self.note_key, self.editor.toPlainText(), note["revision"])
            self.editor_unsaved = False
        except Exception as exc:
            self.editor_unsaved = True
            self.note_state.setText(f"Editor text not yet saved; retained on screen: {exc}")

    def resume_note(self):
        if self.note_key and not self.lease.owner:
            self.safe(lambda: self.core.notes.transition(self.note_key, "taking"))
            self.core.active_note = self.note_key
            self.show_note()

    def note_action(self, action):
        if not self.note_key:
            return
        if self.editor_unsaved:
            self.edit_note()
            if self.editor_unsaved:
                return
        if self.lease.owner == "dictation":
            self.pending_note_action = action
            self.stt.stop()
            self.note_state.setText("Stopping capture; awaiting final commit (bounded)")
            return
        if action == "save":
            path = self.safe(lambda: self.core.notes.save(self.note_key))
            if path:
                self.log(f"Saved to {path}")
                self.core.active_note = None
        else:
            self.safe(lambda: self.core.notes.transition(self.note_key, action))
        self.refresh_notes()
        self.show_note()

    def open_note(self):
        if self.note_key:
            note = self.core.notes.get(self.note_key)
            if note["state"] == "saved":
                self.safe(lambda: open_path(note["file_path"]))

    def recover_note(self):
        if self.note_key and not self.lease.owner:
            selected = QFileDialog.getExistingDirectory(self, "Choose recovered-copy destination")
            if selected:
                self.safe(lambda: self.core.notes.recover_to(self.note_key, selected))
                self.show_note()

    def pick_directory(self):
        selected = QFileDialog.getExistingDirectory(self, "Notes save location", str(self.core.notes.directory()))
        if selected:
            self.safe(lambda: self.core.notes.set_directory(selected))
            self.location.setText(str(self.core.notes.directory()))

    def restore_directory(self):
        self.safe(self.core.notes.restore_default)
        self.location.setText(str(self.core.notes.directory()))

    def pick_root(self):
        selected = QFileDialog.getExistingDirectory(self, "Select an approved resource root")
        if not selected:
            return
        self.core.resolver.add_root(selected)
        self.root_label.setText("Indexing selected roots…")
        # A separate connection belongs to the index worker; Qt keeps responding.
        def work():
            from .storage import Store
            from .resolver import Resolver
            store = Store(self.data_dir / "isaac.sqlite3")
            try:
                self.bus.indexed.emit({"count": len(Resolver(store).index())})
            except Exception as exc:
                self.bus.indexed.emit({"error": str(exc)})
            finally:
                store.close()
        threading.Thread(target=work, daemon=True).start()

    def indexed(self, result):
        self.root_label.setText(f"Index: {result}. Approved roots: " + ", ".join(self.core.resolver.roots()))

    def organize(self):
        from .actions import FileActions
        def prepare():
            self.core.gate.cancel()
            query, ok = QInputDialog.getText(self, "Choose file", "Exact indexed file name")
            if not ok:
                return
            resolved = self.core.resolver.resolve(query)
            if resolved["status"] != "success":
                raise ValueError("Choose a unique exact indexed file; ambiguous mutations are not allowed")
            operation, ok = QInputDialog.getItem(self, "File operation", "Operation", ["copy", "move", "rename", "recycle"], 0, False)
            if not ok:
                return
            destination = None
            if operation != "recycle":
                destination, _ = QFileDialog.getSaveFileName(self, "New destination (no overwrite)", resolved["candidates"][0]["path"])
                if not destination:
                    return
            actions = FileActions(self.core.resolver, self.core.gate)
            preview = actions.preview(resolved["candidates"][0], operation, destination)
            answer = QMessageBox.question(self, "Review file operation", f"{operation}\nFrom: {preview['source']}\nTo: {preview['destination'] or 'Windows Recycle Bin'}\n\nApply this exact operation?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer == QMessageBox.Yes:
                self.log(actions.approve(preview["token"])["message"])
        self.safe(prepare)

    def create_reminder(self):
        def create():
            zone = self.zone.text().strip()
            due = localize(datetime.strptime(self.due_text.text(), "%Y-%m-%d %H:%M"), zone)
            value = self.core.reminders.create(self.reminder_text.text(), due, zone, self.repeat.currentText())
            self.log(f"Reminder saved: {value['text']} — {value['local_time']} ({zone})")
            self.refresh_reminders()
        self.safe(create)

    def refresh_reminders(self):
        self.reminder_list.clear()
        for occurrence in self.core.store.all("occurrence"):
            item = QListWidgetItem(f"{occurrence['state']} • {occurrence['original_due']} • {occurrence['text']}")
            item.setData(Qt.UserRole, ("occurrence", occurrence["id"]))
            self.reminder_list.addItem(item)
        for reminder in self.core.store.all("reminder"):
            item = QListWidgetItem(f"Schedule {reminder['state']} • {reminder['local_time']} • {reminder['text']}")
            item.setData(Qt.UserRole, ("reminder", reminder["id"]))
            self.reminder_list.addItem(item)

    def selected_occurrence(self):
        item = self.reminder_list.currentItem()
        if item and item.data(Qt.UserRole)[0] == "occurrence":
            return item.data(Qt.UserRole)[1]
        raise ValueError("Select an occurrence, not its future schedule")

    def dismiss_selected(self):
        self.safe(lambda: self.dismiss(self.selected_occurrence()))

    def dismiss(self, key):
        self.core.reminders.dismiss(key)
        if key in self.cards:
            self.cards.pop(key).close()
        self.refresh_reminders()

    def snooze_selected(self):
        self.safe(lambda: self.snooze(self.selected_occurrence()))

    def snooze(self, key):
        self.core.reminders.snooze(key)
        if key in self.cards:
            self.cards.pop(key).close()
        self.refresh_reminders()

    def cancel_schedule(self):
        def cancel():
            item = self.reminder_list.currentItem()
            if not item or item.data(Qt.UserRole)[0] != "reminder":
                raise ValueError("Select a schedule")
            value = self.core.store.get("reminder", item.data(Qt.UserRole)[1])
            self.core.reminders.update(value["id"], value["revision"], cancel=True)
            self.refresh_reminders()
        self.safe(cancel)

    def tick(self):
        due = self.safe(self.core.reminders.reconcile) or []
        if self.locked:
            return
        for occurrence in due[:3]:
            key = occurrence["id"]
            if key in self.cards:
                continue
            card = QWidget(None, Qt.Tool | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
            card.setAttribute(Qt.WA_ShowWithoutActivating)
            card.setWindowTitle("Isaac reminder — pending")
            layout = QVBoxLayout(card)
            label = QLabel(f"{occurrence['text']}\nDue: {occurrence['original_due']}\nMissed occurrences grouped: {occurrence['missed_count']}")
            label.setWordWrap(True)
            layout.addWidget(label)
            button("Snooze 10 minutes", lambda checked=False, k=key: self.safe(lambda: self.snooze(k)), layout)
            button("Dismiss", lambda checked=False, k=key: self.safe(lambda: self.dismiss(k)), layout)
            card.resize(340, 160)
            rect = QApplication.primaryScreen().availableGeometry()
            card.move(rect.right() - 356, rect.top() + 150 + len(self.cards) * 170)
            self.cards[key] = card
            card.show()
        self.tray.setToolTip(f"Isaac — {len(due)} pending reminders" if due else "Isaac — shortcut standby")
        self.refresh_reminders()

    def key_dialog(self):
        value, ok = QInputDialog.getText(self, "Secure voice setup", "ElevenLabs API key (stored in Windows Credential Manager)", QLineEdit.Password)
        if ok and value:
            self.safe(lambda: save_credential(value))
        value = ""

    def budget(self):
        from zoneinfo import ZoneInfo
        today = datetime.now(ZoneInfo("Africa/Lagos")).date().isoformat()
        used = sum(u["seconds"] for u in self.core.store.all("usage") if u["day"] == today)
        if used >= 1800:
            raise ValueError("Daily local audio cap reached; typed tools remain available")
        return min(600, 1800 - used)

    def talk(self):
        def start():
            if self.locked or self.core.gate.blocked:
                raise ValueError("Unmute/unlock before starting voice")
            if not self.consent.isChecked():
                raise ValueError("Review and enable cloud audio consent in Settings")
            if self.core.active_note:
                raise ValueError("Pause/save the note before conversation")
            self.voice.start(self.agent_id.text().strip(), self.core.gate.generation, self.budget())
        self.safe(start)

    def stop_audio(self):
        self.voice.stop()
        self.stt.stop()

    def start_dictation(self):
        def start():
            if self.locked or self.core.gate.blocked or not self.consent.isChecked():
                raise ValueError("Unmute and enable cloud audio consent in Settings")
            if self.lease.owner:
                raise ValueError("Wait for the current audio session to close")
            if not self.note_key or self.core.notes.get(self.note_key)["state"] == "saved":
                self.new_note()
            note = self.core.notes.transition(self.note_key, "taking")
            self.core.active_note = self.note_key
            self.stt.start(self.note_key, note["generation"], self.budget())
            self.show_note()
        self.safe(start)

    def voice_event(self, kind, value):
        if kind == "usage":
            self.record_usage(value)
        elif kind == "state":
            self.state.setText(value)
        elif not self.locked:
            self.log(f"{kind}: {value}")

    def record_usage(self, value):
        from zoneinfo import ZoneInfo
        value["day"] = datetime.now(ZoneInfo("Africa/Lagos")).date().isoformat()
        self.core.store.put("usage", uuid.uuid4().hex, value)
        self.refresh_usage()

    def dictation_event(self, kind, event):
        key, generation = event["note_id"], event["generation"]
        note = self.core.notes.get(key)
        if generation != note["generation"]:
            return
        if kind in {"partial", "committed"}:
            text = event["text"]
            phrase = control(text)
            reserved = {"stop": "save", "zic save": "save", "zic stop": "save", "zic pause": "paused", "zic cancel": "cancelled"}
            lifecycle = {"isaac sleep", "isaac lock", "isaac turn off"}
            if kind == "committed" and not self.core.literal and phrase in lifecycle:
                self.core.notes.segment(key, generation, event["segment"], "", False)
                self.pending_lifecycle = phrase
                self.stt.stop()
            elif kind == "committed" and not self.core.literal and phrase == "zic literal":
                self.core.notes.segment(key, generation, event["segment"], "", False)
                self.core.literal = True
            elif kind == "committed" and not self.core.literal and phrase in reserved:
                self.core.notes.segment(key, generation, event["segment"], "", False)
                self.pending_note_action = reserved[phrase]
                self.stt.stop()
            elif not self.core.literal and phrase in {*reserved, *lifecycle, "zic literal"}:
                pass  # hold candidate controls out of provisional storage
            else:
                self.core.notes.segment(key, generation, event["segment"], text, kind == "committed")
                if kind == "committed":
                    self.core.literal = False
            self.show_note()
        elif kind == "closed":
            self.record_usage({"kind": "dictation", "seconds": event["seconds"], "provider_cost": None})
            action = self.pending_note_action or "paused"
            self.pending_note_action = None
            self.note_action(action)
            if self.pending_lifecycle:
                command, self.pending_lifecycle = self.pending_lifecycle, None
                self.run_command(command)
        elif kind in {"error", "state"}:
            self.note_state.setText(event["message"])
            self.log(event["message"])

    def dispatch_tool(self, args, generation):
        request = {"args": args, "generation": generation, "done": threading.Event(), "result": None}
        self.bus.tool.emit(request)
        if not request["done"].wait(15):
            request["expired"] = True
            return {"status": "cancelled", "message": "Local UI did not acknowledge in time"}
        return request["result"]

    def handle_tool(self, request):
        try:
            args = request["args"]
            if request.get("expired"):
                return
            self.core.gate.check(request["generation"])
            if self.core.active_note or self.locked:
                raise ValueError("Desktop tools are unavailable during notes or lock")
            if set(args) != {"text", "request_id"} or not all(isinstance(v, str) for v in args.values()):
                raise ValueError("Invalid local_command arguments")
            text, key = args["text"], args["request_id"]
            if not key or len(key) > 100 or len(text) > 2000:
                raise ValueError("Invalid request bounds")
            if not text.casefold().startswith(("open ", "find ", "read ", "search for ", "go to ", "remind me ")):
                raise ValueError("This command is not exposed to the voice tool bridge")
            prior = self.core.store.get("tool_result", key)
            if prior:
                if prior["text"] != text:
                    raise ValueError("Request ID reused with changed arguments")
                request["result"] = prior["result"]
                return
            uncertain = {"status": "failed", "message": "Prior action outcome uncertain; reconcile locally before retrying"}
            self.core.store.put("tool_result", key, {"text": text, "result": uncertain})
            result = self.core.execute(text, source="live", generation=request["generation"])
            self.core.store.put("tool_result", key, {"text": text, "result": asdict(result)})
            request["result"] = asdict(result)
            self.present_result(result)
        except Exception as exc:
            request["result"] = {"status": "denied", "message": str(exc)}
        finally:
            request["done"].set()

    def refresh_memory(self):
        self.memory_list.clear()
        for value in self.core.store.all("memory"):
            item = QListWidgetItem(f"{value['id']} = {value['value']}")
            item.setData(Qt.UserRole, value["id"])
            self.memory_list.addItem(item)

    def forget_memory(self):
        item = self.memory_list.currentItem()
        if item:
            self.core.store.delete("memory", item.data(Qt.UserRole))
            self.refresh_memory()

    def refresh_usage(self):
        values = self.core.store.all("usage")
        totals = {kind: sum(v["seconds"] for v in values if v["kind"] == kind) / 60 for kind in ("conversation", "dictation")}
        self.usage_label.setText(f"Recorded local session minutes (all time):\nConversation: {totals['conversation']:.2f}\nDictation: {totals['dictation']:.2f}\nProvider-reported cost: unknown\nCrash-interrupted sessions may be undercounted; this is not a billing limit.")

    def toggle_orb(self, checked):
        self.core.store.put("preference", "show_orb", checked)
        if hasattr(self, "orb"):
            self.orb.setVisible(checked)

    def privacy(self, locked):
        self.locked = locked
        if locked:
            self.pre_lock_muted = self.core.gate.blocked
            self.safe(self.core.pause)
            self.core.gate.blocked = True
            self.hide()
            for card in self.cards.values():
                card.hide()
        else:
            self.core.gate.blocked = self.pre_lock_muted
            for card in self.cards.values():
                card.close()
            self.cards.clear()
            self.tick()

    def closeEvent(self, event):
        if self.exiting:
            event.accept()
            return
        if not self.core.store.get("preference", "tray_notice", False):
            QMessageBox.information(self, "Isaac stays in the tray", "Closing this window keeps reminders running. Use tray → Quit to exit Isaac.")
            self.core.store.put("preference", "tray_notice", True)
        self.hide()
        event.ignore()

    def quit(self):
        self.core.gate.cancel()
        self.stop_audio()
        if self.editor_unsaved:
            self.edit_note()
            if self.editor_unsaved:
                self.log("Quit blocked: editor text is not yet checkpointed")
                return
        if self.lease.owner:
            self.log("Closing audio; quit again after closure is confirmed")
            return
        try:
            self.core.pause()
        except Exception as exc:
            self.log(f"Quit blocked: draft checkpoint failed: {exc}")
            return
        self.timer.stop()
        if os.name == "nt" and self.hotkey_registered:
            ctypes.windll.user32.UnregisterHotKey(int(self.winId()), 1)
        self.tray.hide()
        self.orb.hide()
        for card in self.cards.values():
            card.close()
        self.exiting = True
        QApplication.instance().quit()
