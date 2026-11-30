"""Runnable GUI, local CLI and dependency diagnostics."""
import argparse
import importlib.util
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from .controller import Controller
from .storage import Store
from .windows import known_folder


def diagnostics():
    from zoneinfo import ZoneInfo
    report = {"python": sys.version, "platform": sys.platform, "timezone": str(ZoneInfo("Africa/Lagos")),
              "modules": {name: importlib.util.find_spec(name) is not None for name in
                          ("PySide6", "elevenlabs", "pyaudio", "keyring", "playwright", "vosk", "pypdf", "docx")},
              "live_voice_verified": False, "audio_hardware_verified": False,
              "windows_power_verified": False}
    if os.name == "nt":
        report["known_folders"] = {name: str(known_folder(name)) for name in ("Documents", "LocalAppData")}
    print(json.dumps(report, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Isaac local Windows assistant")
    parser.add_argument("--diagnostics", action="store_true")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--notes-dir", type=Path, help="Explicit development/test note destination")
    parser.add_argument("--cli", action="store_true")
    parser.add_argument("--show", action="store_true", help="Show panel at startup")
    parser.add_argument("--command", help="Execute a single typed local command")
    parser.add_argument("--smoke-test", action="store_true", help="Temporary-data GUI check; requires explicit data and note directories")
    args = parser.parse_args(argv)
    if args.smoke_test and (not args.data_dir or not args.notes_dir):
        parser.error("--smoke-test requires --data-dir and --notes-dir")
    if args.diagnostics:
        return diagnostics()
    data_dir = args.data_dir or known_folder("LocalAppData") / "Isaac"
    data_dir.mkdir(parents=True, exist_ok=True)
    from PySide6.QtCore import QLockFile
    lock = QLockFile(str(data_dir / "isaac.lock"))
    if not lock.tryLock(0):
        print("Isaac is already running for this data directory.", file=sys.stderr)
        return 2
    store = Store(data_dir / "isaac.sqlite3")
    try:
        core = Controller(store, args.notes_dir)
        if args.command:
            result = core.execute(args.command)
            print(json.dumps(asdict(result), indent=2, ensure_ascii=False))
            return 0 if result.status == "success" else 1
        if args.cli:
            print("Isaac local typed console. No microphone or cloud. Type :quit to exit.")
            while True:
                try:
                    text = input("> ")
                except EOFError:
                    break
                if text == ":quit":
                    core.pause()
                    break
                print(json.dumps(asdict(core.execute(text)), ensure_ascii=False))
                if core.exit_requested:
                    break
            return 0
        from PySide6.QtWidgets import QApplication
        from .ui import Window
        app = QApplication(sys.argv[:1])
        app.setQuitOnLastWindowClosed(False)
        window = Window(core, data_dir)
        if args.show or args.smoke_test:
            window.show()
        if args.smoke_test:
            from PySide6.QtCore import QTimer
            def smoke():
                window.new_note()
                window.editor.setPlainText("Packaged smoke fixture — no audio")
                window.note_action("save")
                report = {"visible": window.isVisible(), "note_saved": core.notes.get(window.note_key)["state"] == "saved",
                          "audio_owner": window.lease.owner, "hotkey_registered": window.hotkey_registered}
                (data_dir / "smoke-result.json").write_text(json.dumps(report), encoding="utf-8")
                window.quit()
            QTimer.singleShot(300, smoke)
        return app.exec()
    finally:
        store.close()
        lock.unlock()
