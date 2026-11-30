"""Open a temporary-data native GUI briefly, capture its own window, then close."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from isaac.controller import Controller
from isaac.storage import Store
from isaac.ui import Window

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    store = Store(root / 'isaac.sqlite3')
    core = Controller(store, root / 'notes', opener=lambda path: 'launch mocked', power=lambda op: 'power mocked')
    window = Window(core, root)
    window.show()
    window.new_note()
    window.editor.setPlainText('Native Qt smoke check. This is typed fixture text; no microphone or cloud session was opened.')
    window.note_action('save')
    def finish():
        output = Path(__file__).resolve().parents[1] / 'verification'
        output.mkdir(exist_ok=True)
        window.grab().save(str(output / 'native-ui.png'))
        report = {'window_visible': window.isVisible(), 'hotkey_registered': window.hotkey_registered,
                  'note_saved': core.notes.get(window.note_key)['state'] == 'saved',
                  'audio_owner': window.lease.owner, 'power_actions': 'mocked', 'personal_files': 'not accessed'}
        (output / 'native-smoke.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report))
        window.quit()
    QTimer.singleShot(1500, finish)
    app.exec()
    store.close()
