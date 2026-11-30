# Isaac — setup and build handoff

This pack contains the PRD, proposed Python dependencies, sample configuration and two design images. **It does not contain runnable Isaac application code.** Dependency installation alone will not create the assistant.

## What you need

| Item | Purpose |
|---|---|
| Windows x64 laptop | Local app execution; validate on the actual ThinkPad T470 |
| Python 3.11 x64 | Proposed baseline; native dependency verification required |
| Visual Studio Code + Python extension | Editing and debugging; neither is C programming |
| ElevenLabs account, agent ID and API key | Hosted conversational voice; account usage is separate from ChatGPT Plus |
| A selected supported ElevenLabs voice/LLM | Configure in the agent dashboard; no model training required |
| Microphone and speaker/headphones | Audio; headphones simplify echo testing |
| Chrome | Requested normal-browser navigation; app discovers its installed path |
| Playwright Chromium | Separate controlled browser; downloaded after Python packages |
| Small Vosk English model, optional | Local hands-free wake detection; shortcut mode works without this model |
| Selected resource folders | Owner chooses which folders Isaac can index/use |

No GPU, custom-trained LLM, Node.js server or public webhook server is required for this baseline. A future vision provider or custom LLM may add separate accounts and dependencies.

## Files in this pack

- ISAAC_PRD.md — complete first-release scope, architecture, behaviour, evaluation and release checks.
- requirements.txt — pip dependency ranges; this is not a tested exact lockfile.
- .env.example — configuration names to implement; blank credentials.
- resource_map.example.json — proposed configuration format, with templates disabled until resolved.
- SYSTEM_MAP.png — components and where they run.
- INDICATOR_PREVIEW.png — proposed desktop indicator size, placement and states.

## Prepare the development environment

In VS Code, open the extracted folder. Use a PowerShell terminal:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m playwright install chromium
```

Select `.venv\Scripts\python.exe` as the VS Code interpreter. These commands avoid requiring PowerShell activation-script changes. If `py -3.11` is unavailable, install Python 3.11 x64 and restart the terminal first. Playwright downloads browser binaries separately and consumes additional disk space/data.

The ElevenLabs audio extra installs PyAudio; it may need platform-specific dependencies. Prefer supported Windows wheels for the selected interpreter rather than installing random binary packages from unofficial sources. Vosk's published installation guide mentions older Python versions; smoke-test its native library/model on the target PC. If it fails, keep shortcut mode and defer the optional wake feature until compatibility is resolved.

## Agent and credentials

Create a private/authenticated agent in ElevenLabs, choose its voice and supported LLM, and set its display name to Isaac. Implement/register the exact Python client tool schemas in the PRD and the corresponding tools on that agent; enable tool responses. Keep raw shell execution absent.

Use the application setup UI/Windows Credential Manager via `keyring` for the API key once implemented. During development only, copy `.env.example` to `.env` and fill ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID locally. Never commit `.env`, keys, browser profiles, audio recordings or private memory databases. The key should have only the permissions the app needs. Do not paste it into a chat.

Set the agent's response style to concise English that understands Nigerian English. Every spoken answer must begin “Konnichiwa Wagwan!” once, implemented through the single response presentation strategy in the PRD. Voice cloning is not required. Do not create/publish live agent changes just to read these files; deployment is a later implementation step.

## Resource and image mapping

The JSON file is a proposed format for the future application, not something ElevenLabs imports directly. Keep its sample resources disabled until setup discovers and validates them. `${KNOWN_FOLDER:Desktop}` and `${KNOWN_FOLDER:Videos}` are placeholders the app must resolve using Windows Known Folders, including redirected folders. They are not shell variables or hardcoded paths.

Use folder pickers to select actual roots, and app discovery/pickers for Chrome and VS Code. Add aliases only to confirmed real targets. `house.com` is an example navigation target from the conversation, not an endorsed or verified site. The runtime requirements include OpenCV for scoped template matching; its presence does not provide general scene understanding.

No training images are needed for file names or Chrome launch. For a specific unlabeled control, optionally capture a tightly cropped reference image with its app, DPI and theme. Store it in the local app's assets folder and validate the match before use. Prefer accessibility identifiers or browser locators. General screen understanding requires an additional vision integration; it is not automatically supplied by voice.

## Startup and battery setup

Development default: start manually, tray standby, shortcut activation. After packaging and local testing, offer “Start with Windows” and hands-free mode as independent settings. Neither starts a paid cloud conversation at login. A per-user startup entry must point to a stable installed executable, not a temporary VS Code terminal or this starter folder.

The indicator defaults to 52 device-independent pixels below the upper-right title-bar region. It is draggable, keyboard accessible, optional, and distinct from the tray icon. Mute closes the mic; Quit closes the app. Lock/sleep terminates sessions and invalidates pending approvals. Record actual CPU/RAM and battery impact before enabling always-running wake mode.

## Build and verification checklist

1. Implement the modules and tool contracts in ISAAC_PRD.md. Start with fixture folders and simulated agent events, not arbitrary personal files.
2. Smoke-test microphone capture/output, client-tool callbacks, interruption and response boundaries on Windows.
3. Validate exact names, duplicates, no-match, stale memory and episode/decimal ambiguities. Keep fuzzy matches behind a selection step.
4. Run the labeled evaluation set; generate real confusion-matrix counts and report denominators. Never copy invented accuracy numbers into documentation.
5. Verify Chrome normal mode separately from the visible dedicated Playwright profile.
6. Test cloud disconnection, failed tool calls, cancellation, idempotency and partial task completion.
7. Verify every spoken reply has the catchphrase once; test the assistant's own playback and background mentions of Isaac for false activation.
8. Test tray/startup/quit, sleep/resume/lock, multi-monitor placement, DPI changes, battery saver and budget limits.
9. Resolve and lock dependencies on the actual Windows/Python version. Keep pytest/pytest-qt in development requirements and PyInstaller in separate packaging requirements. Test a packaged build on a clean user account.
10. Review provider usage/rates and privacy settings; turn on startup only when the owner chooses it.

## Initial diagnostics after installation

```powershell
.\.venv\Scripts\python.exe -c "from elevenlabs.conversational_ai.conversation import Conversation, ClientTools; from PySide6.QtWidgets import QApplication; print('SDK and Qt imports OK')"
.\.venv\Scripts\python.exe -c "import pyaudio, vosk, win32api, pywinauto; print('Native imports OK')"
```

Import checks are not end-to-end tests. They do not establish working audio hardware, authenticated voice, supported UI controls or correct file actions. No `python app.py` command is provided because the app has not been built yet.

## Version 1.1: reminders and “Zic take” notes

The PRD now includes these features as part of the complete first release. This starter pack still contains specifications/configuration and design images; it does not install or run the assistant.

| Say / do | Expected behaviour after implementation |
|---|---|
| “Isaac, remind me tomorrow at 9 a.m. to submit my report” | Save with an exact date and Africa/Lagos time read-back |
| Reminder becomes due | Display its text with Snooze / Dismiss; optional cached “Konnichiwa Wagwan! It’s time.” |
| “Zic take” | Begin one draft and show Taking notes; dictate immediately after the phrase |
| “Zic pause” / “Zic resume” | Pause/resume the same draft |
| Standalone “Stop” / “Zic save” / “Zic stop” | End dictation and save; preserve uncertain final text for review |
| “Zic cancel” | Stop with a recoverable draft; use Discard to remove it deliberately |
| “Zic literal” then a reserved phrase | Keep that next utterance as note text |

In shortcut standby the microphone is closed: press Ctrl+Alt+Space first, or click Take note. Direct hands-free “Zic take” requires the local detector enabled and calibrated. No extra spoken “Isaac” is needed for this dedicated trigger in hands-free mode.

Use SQLite in the per-user app-data directory for notes, draft segments, schedules and occurrence history. `tzdata` supplies Windows timezone data; SQLite, datetime and zoneinfo come with Python. Use the existing Qt event loop for reminder checks; do not add a second background scheduler service. Existing conversation/dictation limits remain editable in the app. Map JSON settings and environment defaults to one validated configuration layer; saved owner preferences take precedence over development defaults.

Reminder delivery works offline while Isaac runs and Windows is awake. Sleep/shutdown/Quit defer it until the app next resumes/starts; startup is still opt-in. A reminder never runs its text as a command. Cache the fixed alert phrase during voice setup or use the visual/chime fallback. On lock hide private content; during dictation defer reminder speech.

Voice notes require a distinct realtime speech-to-text adapter in the existing ElevenLabs SDK. Verify the selected `scribe_v2_realtime` model is available to the account. A tested `scribe_v3_live` option can be exposed later without silently changing cost or compatibility. Suspend/close the agent conversation before dictation; a single audio router owns the microphone. Track STT and agent minutes separately, within the combined daily budget. Explain cloud transmission/provider retention before enabling cloud dictation. Do not enable extra transcription editing/keyterm features by default.

Keep notes as dictated. Normal desktop commands inside a note are text; only whole-utterance reserved note controls and the explicit lifecycle controls below affect capture. Autosave stable segments and checkpoint provisional text. Silence auto-pauses after 30 seconds; lock, disconnect or the ten-minute cap leaves a recoverable draft. Do not automatically restart recording after a crash. No raw audio recording is retained by default. Notes are independent of the 30-day activity-log policy. Optional offline Vosk dictation needs separate accuracy testing; typed notes always work offline.

Add the reminder clock/restart tests and voice-note event/recovery scenarios in ISAAC_PRD.md to the verification checklist. Check zoneinfo explicitly:

```powershell
.\.venv\Scripts\python.exe -c "from zoneinfo import ZoneInfo; print(ZoneInfo('Africa/Lagos'))"
```

Test on the T470 before claiming wake accuracy, word accuracy, battery performance or notification reliability. No live agent, keys, audio cache or test results are supplied in this update.


## Version 1.2: stop, laptop controls and reminder acknowledgement

| Say | Planned result |
|---|---|
| “Stop” during notes | End dictation and save the note after a successful write |
| “Isaac sleep” | Checkpoint/pause the note and put Windows to sleep |
| “Isaac lock” | Checkpoint/pause capture and lock the Windows screen |
| “Isaac turn off” | Save recoverable state and exit the entire Isaac app; laptop stays on |
| “Dismiss” during one active reminder response window | Stop that alert and acknowledge its occurrence |
| “Dismiss the 10:30 reminder” / “The reminder for 10:30, dismiss” | Select the pending occurrence by time; clarify ambiguous dates/AM/PM/multiple matches |

Sleep and screen lock are distinct; verify Windows sleep support and sign-in-on-resume on the actual laptop. A failed checkpoint must be visible before voluntary sleep/quit can lose unsaved text. No extra runtime dependency is added by this specification.

Controls require live audio access (active session, enabled hands-free listening, or shortcut). Match whole standalone commands; “stop at the shop” stays note text. “Zic literal” makes the next utterance text, including Stop or a lifecycle phrase. In note mode, normal commands and bare Dismiss stay text; explicit standalone lifecycle commands are reserved exceptions. Test these controls with the owner's voice, provider transcripts, background audio and assistant echo, using buttons/hotkeys as fallbacks.

Hands-free reminder response uses the existing audio router and a visible 15-second local recognition window. In shortcut standby, mute, lock or dictation, never turn on a microphone just because a reminder is due. Use the reminder buttons or explicitly activate voice after pausing/saving a note. After the response window, use “Isaac, dismiss the 10:30 reminder” or a shortcut. Persist acknowledgement before claiming dismissal. Silence, clip completion and closing the card do not acknowledge it; Stop during a reminder silences only. Do not repeatedly speak unacknowledged alerts by default. Dismiss does not mean the real-world task is complete and does not cancel future recurring occurrences.

An app that has exited cannot hear a wake phrase or run reminders until reopened. A sleeping laptop cannot deliver this app's on-time alerts or hear voice commands; wake it normally. Pending reminders return on resume/reopen and note capture remains paused. Lock keeps the scheduler alive but defers private content/audio until unlock. Test save failures, stale callbacks and all three transitions separately; the planning update does not implement or test Windows control.


## Version 1.3: notes folder and editable save location

Isaac will create **Documents/Isaac voice** automatically when first needed, using the real Windows Documents location. Reuse an existing folder safely. Finalized notes are automatically written as UTF-8 `.txt` files with date/time and a note-ID suffix; no manual export step is required. Autosaved and interrupted drafts remain recoverable in the internal database and Notes screen. Raw audio is not saved by this choice.

**Settings → Notes → Save location → Edit** opens the native Windows folder picker. Select or create a folder, validate it, and persist the selection across restarts. Use the exact selected path. Cancel keeps the existing location. Include Open folder and Restore default controls. A location change applies to new notes; existing notes stay in their recorded locations and an active draft keeps its destination. Do not move or delete earlier files automatically.

If writing fails, retain the draft and show Retry / Choose folder, with “Draft retained; file save failed.” Never announce a successful file save, silently change the destination, overwrite external edits or discard the note. Track pending writes by note ID/revision, and verify final files after atomic writes to prevent duplicate retries. See NOTE-10 through NOTE-13 for exact contracts and the final acceptance checks. These are specifications; no folder has been created on the owner's laptop.
