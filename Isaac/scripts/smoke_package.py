"""Run the built executable against fresh temporary data and verify its GUI report."""
import json
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temporary:
    directory = Path(temporary)
    process = subprocess.run([str(root / "dist/Isaac/Isaac.exe"), "--smoke-test", "--data-dir", str(directory / "data"),
                              "--notes-dir", str(directory / "notes")], timeout=60)
    if process.returncode:
        raise SystemExit(f"Packaged process failed: {process.returncode}")
    report = json.loads((directory / "data/smoke-result.json").read_text())
    assert report["visible"] and report["note_saved"] and report["audio_owner"] is None
    report["clean_account_tested"] = False
    (root / "verification/package-smoke.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
