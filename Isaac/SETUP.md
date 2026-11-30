# Isaac — running the implementation

ISAAC_PRD.md is unchanged and remains the full release contract. Original handoff files are preserved as SETUP_ORIGINAL.md and requirements-proposed.txt. See IMPLEMENTATION_STATUS.md for requirement coverage and unfinished work. This is a working local stage, not the complete release.

## Launch on this machine

Open PowerShell in `C:\Users\T470\Downloads\Isaac Voice\Isaac`:

```powershell
.\.venv\Scripts\python.exe run.py --show
```

Without `--show`, Isaac starts in the tray with a movable 52-DIP indicator. Closing the panel keeps reminders running after a one-time explanation; tray → Quit exits. The microphone stays closed until configured voice is explicitly started. Ctrl+Alt+Space invokes Talk; shortcut conflicts are reported. Sign-in startup was not enabled.

```powershell
.\.venv\Scripts\python.exe run.py --cli
.\.venv\Scripts\python.exe run.py --diagnostics
```

CLI mode has no reminder event loop; delivery requires the GUI running and Windows awake. Type `:quit` to leave the console. `--data-dir PATH --notes-dir PATH` selects isolated development storage. Default SQLite data uses Windows LocalAppData/Isaac; notes use the real Documents/Isaac voice location, including OneDrive redirection.

## Local features

- Settings → Choose approved resource root indexes selected directories, bounded to 10,000 entries. No personal directory was indexed during development; example roots remain disabled.
- `find report`, `open report.txt`, `read report.txt`: unique exact names may execute; fuzzy/duplicate matches require double-clicking a candidate within 30 seconds. Conflicting numbers abstain. Scripts/executables cannot be opened as documents.
- `go to house dot com`, `search for houses in Kano`, `open Chrome`: registered Chrome is used. Success means launch requested, not verified navigation.
- Notes → New typed note creates a durable draft. The editor is literal text. In the Commands tab, use `Zic take`, `Zic pause`, `Zic resume`, `Zic save`, `Zic cancel`, `Zic literal`. Standalone `Stop` saves an active note; `stop at the shop` remains text.
- Finalization automatically saves UTF-8 TXT. Settings → Notes save location → Edit opens the native picker. Cancel preserves the old setting; active/existing notes keep their destinations. Save/retry uses the same path; Choose recovery folder explicitly writes a recovered copy. A differing existing file is never overwritten.
- `remind me in 20 minutes to check the download` and `remind me tomorrow at 9 am to submit report` work locally. The Reminders form accepts an exact local date/time, IANA zone and daily/weekly recurrence. Snooze/Dismiss persist. Closing a card does not acknowledge it. Overdue repeats are grouped. Alerts are visual; no cached speech was generated.
- `remember reports = monthly reports are in the project folder` saves explicit facts. Memory → Forget deletes them. No automatic learning is enabled.
- Settings → Preview file operation prepares copy/move/rename/recycle for one exact indexed file. Review and approve the concrete target. Overwrites, cross-root moves and bulk directory mutations are refused.
- `Isaac sleep`, `Isaac lock`, `Isaac turn off` have separate adapters. Sleep/lock are mocked in tests and need target-device verification. Voluntary transitions stop when a checkpoint fails or audio closure is still pending.

## Optional voice setup — real adapters, not live-verified

Use Settings to store the API key in Windows Credential Manager, save a private ElevenLabs agent ID and review cloud-audio consent. Never paste keys into chat. The adapter also checks the process environment `ELEVENLABS_API_KEY`; `.env` is not automatically loaded. Most `.env.example` fields and resource_map.example.json remain proposed interfaces. Saved UI settings are currently authoritative.

Configure your agent with `config/agent_prompt.txt` and `config/client_tools.json`, with client-tool responses enabled. This stage exposes a constrained `local_command` bridge, not all individual PRD tool schemas. It rejects arbitrary code, lifecycle requests, selection commands and calls during notes. No remote agent was created or modified.

Talk opens authenticated Agents conversation. Notes → Start cloud dictation uses separate `scribe_v2_realtime` STT. One audio lease prevents simultaneous sessions. The STT worker separates partial/committed text, bounds startup buffering to five seconds, pauses after 30 seconds of silence and caps a session at ten minutes. Finalization is bounded; provisional text stays visible for review. Provider closure failures remain visible.

The agent prompt supplies “Konnichiwa Wagwan!” once per reply; transcript deviations are reported. No fake speech or audio stitching is used. Live greeting compliance, hardware, echo, interruptions, account model availability and provider reconnects are unverified. Default devices are used; device selection and wake recognition are pending. Local elapsed-time budgets can undercount crash-interrupted sessions; cost is unknown, not free.

Installed SDK 2.79.0 signatures were checked against the [official Python Agents documentation](https://elevenlabs.io/docs/eleven-agents/libraries/python) and [realtime STT documentation](https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/realtime/server-side-streaming). These checks establish API shape, not working live audio.

## Dependencies

Python 3.11 remains the PRD's proposed baseline, but this implementation currently requires Python 3.12 or 3.13: 3.11 was absent here, and explicit junction detection uses Python 3.12's Path.is_junction. Python 3.12.14 x64 was tested; 3.13 was not. Python 3.14 is outside the declared project range. A 3.11 compatibility adapter and native-wheel validation remain pending. Dependencies were installed only in project virtual environments.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
```

Use an explicit Python 3.12 interpreter path if the launcher cannot find it. Minimal local install is `pip install .`; voice/browser/documents are optional extras. Send2Trash permits v2 because 2.2.0 was available; recycle on personal files was not tested. The old dependency proposal is retained. Unimplemented Vosk/OpenCV/UI Automation/watchers are not claimed as working dependencies.

The dedicated Playwright adapter uses a separate profile and never adopts normal Chrome cookies. Its UI, reviewed links/forms and Chromium binary acceptance are pending. Library installation alone does not install browser binaries.

## Checks and packaging

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\evaluate.py
.\.venv\Scripts\python.exe scripts\smoke_gui.py
.\scripts\build.ps1
```

Tests use temporary fixtures and mocked power/file-launch adapters. Native GUI smoke briefly opens its own temporary-data window, captures it to verification/, then closes; no audio starts. Resolver evaluation is eight typed utterances/four fixed candidates, not the 120-command release suite or recorded owner-speech evaluation.

Packaging uses a separate `.venv-build`, producing `dist/Isaac/Isaac.exe`. Keep the whole directory together. Build success does not imply signing, installation, startup configuration or clean-account acceptance. Actual results and remaining checks are in IMPLEMENTATION_STATUS.md.

The produced executable passed `python scripts/smoke_package.py` on this account: native window, temporary note save, hotkey registration and clean exit, with no audio. The build isolates DLL lookup to avoid unrelated tool-environment libraries. Playwright is not bundled while its UI is pending. The 41 automated checks pass with two upstream SDK/websockets deprecation warnings; live voice and clean-account acceptance still require separate testing.
