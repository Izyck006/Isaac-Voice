# Isaac implementation status

The unchanged ISAAC_PRD.md v1.3 remains the full release contract. This is an incremental implementation, not release completion. No live credentials, microphone, personal file mutation, sleep or lock were used for verification.

## Build sequence

1. Environment: project Python 3.12.14 venv (3.11 unavailable), Qt 6.12, ElevenLabs 2.79, PyAudio installed. Current package requires Python >=3.12 for explicit junction detection; a 3.11 compatibility adapter/wheel validation is pending, not silently claimed. SDK signatures inspected. Hardware/live response boundaries pending.
2. Local stage: implemented SQLite, approved-root index, conservative resolution, expiring choices, typed command gateway and explicit memory. Fixture tests pass.
3. Voice: real optional authenticated conversation adapter + local tool bridge and separate STT worker. Credentials/agent setup required; live operation untested. No fake voice in production UI.
4. Browser: normal Chrome discovery/navigation/search implemented; dedicated Playwright adapter implemented but not wired to UI yet. Browser binaries/configuration and interaction tests pending.
5. Desktop: native Qt tray, draggable orb, screens, global shortcut and Windows session/power event hooks implemented. Native temporary-data smoke confirmed visible window, hotkey registration, note save and clean exit. Multi-monitor/DPI, real power/privacy integration tests pending. Hands-free/startup pending.
6. Notes/reminders: real persistent drafts/TXT saves/settings, segment deduplication, recurrence, snooze/dismiss and overdue cards implemented. Deterministic event, persistence, failure and offscreen UI tests pass.
7. Usage/evaluation: local separated elapsed session totals and caps implemented; crash/midnight accounting hardening and full recorded evaluation pending.
8. Packaging: Windows executable built in a separate `.venv-build`; `dist/Isaac/Isaac.exe` passed a temporary-data native GUI/note-save/hotkey/clean-exit smoke. Clean-account installation, signing and distribution acceptance remain pending.

## Requirement coverage

| IDs | State and limits |
|---|---|
| FILE-01/02 | Implemented approved roots, exact/alias and fuzzy choices; allowlisted document types; links/identities revalidated. Phonetic ranking, complete numeric language and resource-map import pending. |
| FILE-03 | Local bounded TXT/MD/PDF/DOCX extraction; optional document packages required. Cloud summaries pending. |
| FILE-04 | Automatic notes and preview-approved single-file copy/move/rename/recycle implemented; copy and approval failure cases tested on fixtures. Folder creation, bulk operations, backups/overwrite workflows pending; real recycle untested. |
| APP-01 | Chrome discovery/launch implemented; generic registered-app UI pending. |
| APP-02, VIEW-01 | Pending window/UI Automation/media controls and selected-region preview/templates. |
| WEB-01/02/03 | Implemented HTTP(S) normalization, Chrome and encoded Google search; actual launches untested. |
| WEB-04 | Separate visible Playwright profile adapter; UI/forms/link review pending. |
| MEM-01–06 | Explicit facts, forget, persisted aliases backend; no implicit learning. Edit/export/alias UI, retention and comprehensive sensitive-data filtering pending. |
| VOICE-01 | Typed mode, transcript, optional conversation/STT adapters. Credential setup supplied. Live voice untested; device selection/levels pending. |
| VOICE-02/03/04 | Hands-free/Vosk, wake calibration and echo testing pending. No automatic listening. |
| VOICE-05/06 | Agent prompt greeting strategy and response validation; emergency stop generation invalidation implemented. Spoken compliance unverified. |
| NOTE-01–09 | Typed capture and recovery implemented; optional STT worker, bounded buffer/finalization, literal/control routing. Simulated segment and lifecycle-after-close fixtures pass; real control latency/accuracy, transport failures and audio finalization remain unverified. Saved-note editing/export/search/read-aloud are incomplete. |
| NOTE-10–13 | Known Folder default, automatic UTF-8 TXT, persistent picker setting, fixed draft destination, conflict-safe atomic publication, retries and explicit recovered-copy folder implemented. |
| REM-01–08 | Persistent one-time/daily/weekly schedules, strict time parsing, DST ambiguity rejection, occurrence deduplication, overdue grouping, cards, snooze/dismiss/cancel. Reminder edit UI, cached audio, voice response windows and full-screen quiet pending. |
| LIFE-01–04 | Narrow sleep/lock APIs, draft checkpoints, app-only quit and cancellation generations implemented. Native hooks untested; cloud shutdown/final text edge cases require hardening before release. |
| TASK-01 | Single tool request deduplication and tested bounded sequential runner stopping at failed prerequisite. Reviewed plan UI and full tool integration pending. |
| COST-01 | Local session totals/caps; provider-reported units/cost, persistent in-flight journal, configurable limits pending. |

## Verification

2026-11-17: `python -m pytest -q`: **41 passed**, two upstream ElevenLabs/websockets deprecation warnings. Tests include resolver ambiguity/numbers/stale aliases; excluded files and roots; note finalization/retry/external edit/raced destination; database/write failures; editor retention; reminder clock/restart/snooze/recurrence/DST; cancellation/audio exclusivity; preview approval and partial task completion; offscreen Qt notes/picker/cards/privacy; simulated provider events and stale callbacks. Fake SDK tests cover normal conversation closure, auth failure, uncertain closure retaining the audio lease, and Windows credential backend selection without real credential writes. Full result: verification/pytest-results.txt.

`pip check`: no broken requirements. Compile checks passed. Windows Known Folder diagnostics confirmed redirected Documents. `scripts/smoke_gui.py`: visible native Qt window, hotkey registered, temporary note saved, no audio owner, clean exit. Screenshot/report: verification/native-ui.png and native-smoke.json. The first smoke exposed a close-to-tray Quit bug; fixed, regression-tested and native smoke rerun successfully.

Packaged smoke: `scripts/smoke_package.py` passed using the final executable and temporary directories. Report: verification/package-smoke.json; build log: verification/package-build.log. The initial package failed QtCore import because the inherited tool PATH supplied Poppler's incompatible ICU DLL. Isaac.spec now isolates its DLL search path, removes contaminated cached entries and uses Python's own OpenSSL libraries. The corrected package was rebuilt and tested. Dedicated Playwright is not bundled in this package; its currently unwired adapter remains available in the source environment.

`scripts/evaluate.py`: eight typed fixture utterances, four fixed candidates, initial resolution TP=4 FP=0 FN=1 TN=27; precision 1.0, recall 0.8, F1 0.8889; one clarification. These are measured **smoke-set** results, not release accuracy. No target executions occurred in this evaluation; execution rate is N/A. No recorded wake/note-control accuracy, latency, CPU/RAM or battery results exist.

Simulation is confined to tests: power/file-launch adapters and STT events. Production UI uses local functionality or optional real SDK adapters; it does not fake microphone input, voice playback, cloud success or operating-system outcomes.

Native power/lock, microphone/output, echo, live greeting compliance, credentials/account model eligibility, browser navigation, multi-monitor placement, notification timing, startup and clean-account packaging acceptance remain untested. No credentials were supplied or stored. No personal resources were indexed or mutated, no laptop sleep/lock was triggered, and no paid API call was made.

## Continuation priorities

### Live setup diagnostic follow-up

Correction from the next authorization check: the provider explicitly named **convai_write**, not convai_read, as the missing permission for signed conversation authorization. The saved key matches the Isaac Desktop key shown by the owner. Enable ElevenAgents **Write**, save the API-key changes, then save the agent ID locally. The earlier recommendation for Read was incorrect. No audio session was opened by either diagnostic.

The user's Talk attempt returned an SDK ApiError. A read-only authorization check using only Isaac's saved key and the user-provided agent ID confirmed **HTTP 401, missing_permissions**; no microphone or conversation session was started. The saved agent-ID preference was empty (the UI field had been entered but not persisted). Owner action: grant the key Agents read access for signed conversation authorization, then save the agent ID in Isaac. Source now reports allowlisted HTTP/error codes with actionable messages and never prints raw response bodies, headers, keys or signed URLs. `scripts/check_voice.py` can repeat this authorization-only check. The already-built/running executable still has the old generic error message; this source follow-up has not been repackaged.

1. Harden STT transport failure/finalization and usage journaling (crash/midnight); expand injected SDK failures before opt-in live testing. Provider closure uncertainty must continue holding the audio lease. Validate live transcript-origin controls and greeting compliance; conversation transcript lifecycle routing is not complete (typed and simulated dictation lifecycle paths exist).
2. Complete PRD tool contracts and guarded plan execution; finish app/window controls, controlled browsing with review, note/memory management, selected-region capture and config validation. Keep every pending requirement above in scope.
3. Implement and calibrate optional wake/echo, lifecycle/battery/full-screen quiet and startup; run the 120-utterance held-out evaluation plus recorded owner speech/background tests.
4. Validate package on a clean user account; do not enable startup or claim release completion until the remaining acceptance checks pass.
