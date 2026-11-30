# Build with .venv-build\Scripts\python.exe -m PyInstaller Isaac.spec
from PyInstaller.utils.hooks import collect_data_files
import os
import sys
from pathlib import Path

# Build tools may inherit unrelated native-library directories (e.g. Poppler).
# Qt needs Windows ICU, not a same-named ICU from another application.
os.environ['PATH'] = os.pathsep.join([
    str(Path(sys.base_prefix) / 'DLLs'), sys.base_prefix,
    str(Path(os.environ['SystemRoot']) / 'System32'), os.environ['SystemRoot'],
])

a = Analysis(['run.py'], pathex=['src'],
             binaries=[], datas=[('config/agent_prompt.txt', 'config'), ('config/client_tools.json', 'config')] + collect_data_files('tzdata'),
             hiddenimports=['keyring.backends.Windows', 'elevenlabs', 'pyaudio', 'send2trash', 'pypdf', 'docx'],
             hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=['pytest'], noarchive=False)
# Also remove contaminated entries when reusing an earlier analysis cache.
a.binaries = [entry for entry in a.binaries if 'codex-runtimes' not in entry[1].lower()]
for name in ('libssl-3-x64.dll', 'libcrypto-3-x64.dll'):
    source = Path(sys.base_prefix) / 'DLLs' / name
    if source.exists():
        a.binaries = [entry for entry in a.binaries if entry[0].lower() != name]
        a.binaries.append((name, str(source), 'BINARY'))
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Isaac', debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=os.environ.get('ISAAC_BUILD_CONSOLE') == '1')
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='Isaac')
