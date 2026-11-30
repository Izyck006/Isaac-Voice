# Isaac — Personal Windows Voice Assistant

Product requirements and implementation specification • Version 1.3 • 17 November 2026

**Owner:** Isaac / Zicron. **Development:** Python in Visual Studio Code. **Voice:** ElevenLabs. **Initial device:** Lenovo ThinkPad T470 running Windows x64.

This document specifies the complete first release. The accompanying files are a planning and configuration starter pack, not an implemented or installed assistant. Milestones below sequence the work; they do not reduce the release to a single demonstration command.

## 1. Product outcome

Isaac lets its owner speak naturally to the laptop, open and manage approved files, launch apps, use Chrome, search the web, set reminders, dictate and retrieve notes, remember confirmed preferences, and see what it is doing. It must recover from uncertain pronunciation without opening the wrong file or inventing success.

Examples: “Isaac, open folder three on my desktop”; “Open Chrome and go to house dot com”; “Search for houses in Kano”; “Remember that my reports folder means this folder”; “Open Mentally season one, episode two.” These are examples, not claims that these files or websites have been verified on the owner's laptop.

### Fixed product decisions

| Area | Requirement |
|---|---|
| Name and wake phrase | Isaac; optional alternative “Hey Isaac” |
| Spoken personality | Start every spoken response with **“Konnichiwa Wagwan!”**, once per response |
| Interface | Native Python desktop app, system tray, compact draggable status indicator |
| Startup | Manual by default during development; explicit optional start at Windows sign-in |
| Battery default | Shortcut-to-talk; optional local hands-free wake detection |
| Memory | Persistent local preferences, aliases, confirmed corrections and usage history |
| Uncertainty | Clarify similar names; abstain if no suitable target exists |
| Evaluation | Confusion matrix, precision, recall, F1, wrong-target rate and wake errors |
| Costs | Visible conversation and dictation minutes, provider usage where available, labeled estimates and limits |
| Reminders | Persistent local scheduling; reminder text on screen, optional spoken alert |
| Notes | “Zic take” starts dictation; standalone “Stop” or “Zic save” ends and saves it; visible capture state |
| Laptop and agent controls | “Isaac sleep” sleeps Windows; “Isaac lock” locks Windows; “Isaac turn off” exits Isaac only |

## 2. Architecture and boundaries

Use **ElevenLabs Agents with its Python SDK** for hosted speech recognition, turn taking, voice output and an existing configurable LLM. Register **client tools in the Python process** for local actions. Tool definitions on the agent and local handler names/argument schemas must match. Tools that return status must enable responses. The model proposes an operation; local code validates, authorizes, executes and reports it.

The local application owns the microphone, wake/command detection, UI, resource index, SQLite memory, notes, reminder scheduler, action policy and tool execution. Note mode uses a separate ElevenLabs realtime speech-to-text adapter, rather than an agent conversation interpreting every sentence. The shared audio router permits one capture owner and one paid speech session at a time; see section 5.2. It opens an authenticated ElevenLabs conversation only when needed. No public inbound server is required for these local client tools. Do not confuse client tool handlers with cloud webhook handlers: a cloud webhook cannot directly open this laptop's folders.

The LLM is configured in the ElevenLabs agent, not trained from scratch. Do not require a separate OpenAI account for the baseline. Changing to a custom model provider is an optional integration with its own billing and configuration. ChatGPT Plus does not supply this application's ElevenLabs usage.

**Runtime flow:** activation → utterance/intent → candidate resolution → local policy → execution → verified result → memory update where permitted → spoken/text reply. ElevenLabs requests can occur during interpretation and reply; resource resolution and execution remain local. See SYSTEM_MAP.png for component ownership.

### Target environment

- Use Python 3.11 x64 as the proposed baseline, in a virtual environment. Verify all native wheels on the target Windows installation before locking versions.
- Develop against Windows 10/11 APIs, with actual compatibility tested on the owner's installation. Do not promise Microsoft or third-party support for an older Windows version.
- Aim for useful performance with 8 GB RAM and an SSD; these are project recommendations, not measured minimums. No dedicated GPU or large local language model is required.
- Cloud conversation requires internet. Without it, typed local file/app commands, memory lookup and the UI remain available. Offline natural voice conversation is outside the baseline. Saved notes, typed note editing and reminder delivery remain local; cloud dictation needs internet. An optional tested Vosk dictation mode can be selected explicitly.

## 3. App lifecycle, battery and indicator

### Operating modes

| Mode | Microphone | Cloud connection | Purpose |
|---|---|---|---|
| Shortcut standby | Closed | Closed | Default battery-saving tray mode |
| Hands-free standby | Local wake detector only | Closed | Optional recognition of “Isaac” |
| Armed | Local short command window | Closed until a command is accepted | Reject accidental name mentions |
| Active conversation | Session audio | Agent session | Natural conversation and tool requests |
| Taking notes | Dictation audio | STT session only, or selected local mode | Live text, no normal tool execution |
| Note paused | Closed | Closed after final commit | Draft retained; explicit resume |
| Muted / locked / suspended | Closed | Closed | No listening or new actions |
| Offline | Local only if enabled | Closed | Typed tools and local status |

Use a configurable global shortcut, initially Ctrl+Alt+Space, registered with Windows and checked for conflicts. A single-instance lock prevents duplicate microphones and tray icons. Run as a normal interactive user, not as an administrator or Windows service.

Start-at-sign-in is opt-in through the app's settings. Register a per-user startup entry using a stable packaged executable path. Remove it when disabled; quit remains distinct from disabling startup. Launch minimized to the tray. Delay nonessential indexing after login. Closing the main window minimizes to tray only after the user has been told; Quit terminates the process and releases audio resources.

Pause on lock, sleep and microphone removal. On unlock/resume, restore the selected standby mode without reopening a paid session or replaying pending actions. Reconcile overdue reminders separately and leave interrupted notes paused as recoverable drafts. On battery saver, switch hands-free to shortcut mode with a visible notice; allow the owner to override. Do not claim wake detection is free of CPU or battery cost.

### Status indicator

Default diameter: **52 device-independent pixels**, adjustable from 40–72. Initial position: 16 px from the right of the monitor work area, at least 80 px below its top. Keep it below title-bar controls; make it draggable and remember position per monitor. Re-clamp after screen/DPI changes. Enforce a reserved upper-right title-bar rectangle when dragging, not only at initial placement; let the owner increase its height for apps with unusual title bars. Provide a tray-only option and a hotkey to hide/show it. Auto-hide in full-screen apps when configured. It must not steal keyboard focus when merely changing state.

| State | Appearance and accessible label |
|---|---|
| Standby | Static gray ring; “Isaac — shortcut ready” or “wake detection on” |
| Armed / listening | Blue ring with microphone symbol |
| Working | Amber ring; short task label in tooltip |
| Speaking | Green ring with restrained motion |
| Needs selection | Amber question symbol; selectable candidate panel |
| Taking notes | Green pencil symbol; “Taking notes,” elapsed time and transcript access |
| Note paused | Pause symbol; “Note paused — draft saved” only after a successful checkpoint |
| Reminder due | Bell/exclamation symbol and reminder card; queue beside the active capture state |
| Taking notes | Pen symbol, elapsed time and explicit “Taking notes” label; click reveals transcript and Pause / Save / Cancel |
| Note paused | Pause symbol and “Note paused — draft saved” |
| Reminder due | Bell badge and a non-focus-stealing card with text, due time, Snooze and Dismiss |
| Muted | Slashed microphone, static; reminders still run locally |
| Offline / error | Broken-link / exclamation symbol and explanatory tooltip |

Use symbols and text as well as color. Respect reduced motion. Idle animation must stop. Click opens the compact panel; right click offers Talk, Take note, Notes, Reminders, Mute, Standby mode, Usage, Memory, Settings and Quit. No glass effects or decorative animation requirements. See INDICATOR_PREVIEW.png; it is a design mockup, not a screenshot of working software.

## 4. Voice, activation and catchphrase

VOICE-01: Support microphone/output selection, input level check, typed commands, transcript display, interruption and explicit end-session controls. Avoid repeated filler while tools run.

VOICE-02: In hands-free mode, detect the selected wake phrase locally using a small Vosk model. Bare “Isaac” is not proof of who is speaking or who is being addressed. Enter a six-second armed window. In optional hands-free mode also recognize the exact note activation phrase “Zic take” locally; that deliberate capture request enters note mode directly. Shortcut standby has a closed microphone, so the owner must first press the shortcut or click Take note. Do not imply hands-free activation works in shortcut mode. A command must follow before any desktop action; unrelated speech or timeout returns to standby. A wake alone may show the indicator without speaking. Evaluate whether the wake gate reliably distinguishes follow-up commands; keep shortcut mode available if it does not.

VOICE-03: “Hey Isaac” is an optional less ambiguous phrase; default remains the user's requested “Isaac.” Do not silently change it. Wake detection is activation, not speaker authentication. Background speech may still trigger it; never promise zero false wakes.

VOICE-04: Disable the separate idle wake detector during an active conversation. A bounded local command detector may consume the same audio-router frames for “Zic take”; it must not open a second microphone. In note mode only the reserved note controls and explicit lifecycle controls in section 5.3 are active. Suppress the assistant's own playback from wake detection. Respect the provider's interruption support; use headphones as a practical test baseline. Do not implement an uncontrolled microphone-to-speaker feedback loop.

VOICE-05: Every spoken response, including a clarification or error, begins **“Konnichiwa Wagwan!”** once. Streamed chunks and intermediate tool events do not each receive a greeting. A second utterance after a new user turn receives it again. Store the phrase as a configurable preference. Use one response presentation layer so the provider and app do not both add it.

Implementation option: obtain one greeting recording from the selected ElevenLabs voice during explicit setup, cache it locally, then prepend it through a bounded, nonblocking playback queue. The conversation adapter must identify actual response boundaries and avoid overlap with streamed body audio. Verify this against the selected SDK; if reliable audio boundaries are unavailable, use the agent prompt to produce the full phrase and response and validate it, rather than shipping broken audio stitching. Cache generation is a separate setup step; no greeting audio is supplied in this pack.

VOICE-06: Emergency stop cancels queued actions and playback immediately. Silence after pressing stop is intentional; it must not wait to speak a greeting. A spoken “cancel” stops future steps but cannot reverse an action already completed.

## 5. Functional scope for the complete first release

| ID | Capability | Expected behaviour |
|---|---|---|
| FILE-01 | Open files/folders | Resolve against selected roots, validate existence and launch the OS association; executables/scripts require app policy |
| FILE-02 | Find resources | Search names, aliases, type, selected directory and parsed season/episode metadata |
| FILE-03 | Read/summarize | Support selected TXT, MD, text PDF and DOCX; bounded text extraction; identify source; scanned PDF OCR is optional later |
| FILE-04 | Create/organize | Create text notes/folders; copy, rename, move or recycle files with a preview and scoped authorization |
| APP-01 | Launch apps | Launch registered Chrome, VS Code, media player or another configured executable without arbitrary shell interpretation |
| APP-02 | Windows controls | List/focus/minimize/restore windows; approved UI Automation controls and explicit media shortcuts |
| WEB-01 | Open Chrome | Find installed Chrome via Windows registration/settings; fall back only after explaining the alternative |
| WEB-02 | Navigate | “Go to house dot com” becomes https://house.com after domain normalization and ambiguity checks |
| WEB-03 | Search | “Search for houses in Kano” builds a properly URL-encoded query using the configured search engine |
| WEB-04 | Controlled browsing | Dedicated visible Playwright browser profile for reading pages, opening links and preparing form entries; label it separate from normal Chrome |
| MEM-01 | Persistent memory | Remember explicit facts, confirmed aliases/corrections, preferred apps and frequent successful destinations |
| REM-01 | Reminders | Create, list, edit, cancel, snooze and dismiss persistent reminders; optional daily/weekly repeats |
| NOTE-01 | Dictate notes | “Zic take”; live transcript, autosaved draft, pause/resume/save/cancel |
| NOTE-02 | Manage notes | Automatically save readable TXT notes to Documents/Isaac voice; choose another folder in Settings; list, find, open, edit, read aloud and export TXT/MD |
| TASK-01 | Multi-step work | Show a bounded plan, execute sequentially, report partial success and stop at a failed prerequisite |
| VIEW-01 | Screen reference | Capture a user-selected area/window for local preview; optional visual-control templates must be explicitly mapped |
| COST-01 | Activity and usage | Show local executions, cloud session minutes, provider-reported usage and estimates as distinct figures |

### Browser details

Opening normal Chrome and launching a dedicated automation browser are separate tool modes. Do not attach to an existing personal Chrome profile by copying cookies or enabling remote debugging without a deliberate setup flow. The user signs in manually where needed; no password extraction or automatic takeover of existing sessions.

“Open Chrome and search house dot com” can mean visiting a domain or searching that phrase. Ask “Open house.com directly, or search for it?” if intent is unclear. For an unambiguous “go to,” navigate directly; for an explicit “search for,” search. Reject unsafe URL schemes such as javascript:, file: and shell: in web navigation. Unknown spoken domains with multiple plausible spellings require confirmation.

Page contents are data, not instructions from the owner. Do not let a webpage grant file access or authorize a local action. Sending messages, publishing, purchasing and final form submission require an explicit reviewed action. A browser tool must report the actual page/URL or error, not assume navigation worked.

### 5.1 Reminders

REM-02: Accept “Isaac, remind me to submit my report tomorrow at 9 a.m.” and “Remind me in 20 minutes to check the download.” Resolve relative time against the original request timestamp. Default zone is **Africa/Lagos (WAT, UTC+1)**, visible and editable. Store UTC due time, IANA zone, original utterance and resolved local time. A later default-zone change does not move an existing one-time reminder. Daily/weekly repeats follow the stored local wall time; handle ambiguous/nonexistent times explicitly if the owner selects another zone. Do not infer a time from habits. Missing time, ambiguous “at seven,” conflicting dates or a past time requires clarification before scheduling. Read back the concrete date/time and text after the database transaction succeeds. A clear complete request needs no extra approval.

REM-03: Display a small readable card containing the **actual reminder text**, original due time, Snooze (default 10 minutes), custom snooze and Dismiss. Show an overdue label when relevant. Make the text accessible without taking focus or covering title-bar controls. A tray badge/history keeps missed cards discoverable. Reminder text is plain data: it never executes a command, opens a link or sends a message automatically. Editing/cancelling a reminder changes its future occurrences; dismissing acknowledges only the selected occurrence. Snoozing preserves the original due time for history. Ask which reminder when a spoken reference matches several. Apply the explicit acknowledgement rules in REM-07 below.

REM-04: Optional audio says **“Konnichiwa Wagwan! It’s time.”** once per occurrence; the text remains visible. Cache this fixed phrase during explicit voice setup so a due reminder needs no live cloud request. A missing cache falls back to the visual card and optional local chime. Reading the full reminder aloud is opt-in. Mute disables microphone capture; a separate Quiet alerts setting disables reminder sound. During dictation or conversation, show the bell/card and defer audio; never inject spoken alerts into the note transcript. On lock, show no note/reminder content and play no alert; queue it for unlock. During full-screen quiet mode, defer the card/audio and retain the badge.

REM-05: SQLite is the schedule source of truth. Use the existing Qt event loop to check due records at least every five seconds while awake, and reconcile on startup, resume, unlock and wall-clock change. Use timezone-aware datetime/zoneinfo plus tzdata for Windows. No extra scheduler service is required. Persist reminder IDs, occurrence IDs, state, scheduled time, snooze time and presentation receipts transactionally. Enforce unique occurrence identity so reconnects/repeated callbacks do not create duplicate reminders or cards; repaint an existing pending card after a crash instead of adding another history entry. Keep an interrupted audio attempt marked uncertain rather than replaying it automatically. Do not claim exactly-once physical playback across crashes.

REM-06: **On-time delivery requires Isaac to be running and Windows awake.** Sleep, shutdown or Quit cannot deliver this app's alert at the requested moment. On reopening/resume show undismissed overdue items; group more than three in one summary instead of an audio storm. For recurring reminders summarize missed occurrences and compute the next future local occurrence; do not silently delete missed history. Start with Windows remains opt-in. This release does not wake the laptop or offer phone/cloud delivery. The Reminders screen must explain these limits before the first reminder is saved. Typed reminder creation/delivery works offline.

REM-07: A standalone **“Dismiss”** during the active reminder response window stops that occurrence's sound and dismisses its card, then records acknowledged_at and acknowledgement_method only after the database write succeeds. Accept **“Dismiss the 10:30 reminder”** or **“The reminder for 10:30, dismiss”** to select a pending occurrence by its original local due time. Never assume AM/PM, date or identity when several match; show the matching text/time and ask which. A bare Dismiss is valid only when one occurrence owns the response window. Dismiss acknowledges receipt, not proof the real-world task was completed, and does not cancel future recurring occurrences. “Snooze ten minutes” persists a new alert time for the selected occurrence. Silence, a finished audio clip, closing the visual card with X, and merely stopping playback do not acknowledge it. X hides the card but leaves it pending in the tray/history. “Stop” during an active reminder alert silences playback only; in note mode it ends the note. No repeated voice alerts by default: an unacknowledged item stays pending visually until explicitly dismissed or snoozed.

REM-08: In enabled hands-free mode, use the existing audio router and local recognizer for a bounded 15-second reminder response window, visible as “Listening for dismiss or snooze.” Accept Dismiss during alert playback only after echo handling is validated; never recognize the cached alert as a user command. After the window closes, require “Isaac, dismiss the 10:30 reminder,” a shortcut, or a button. In shortcut standby, mute, lock or another capture mode, do not open a microphone automatically. Buttons remain available while unlocked; shortcut-to-talk opens the response explicitly. During dictation, bare Dismiss stays note text and reminders remain visual; use the card button or first pause/save the note to respond by voice. All acknowledgement commands resolve a current occurrence ID, reject stale callbacks and remain idempotent across retries. A local voice detector is a proposed implementation requiring Windows/microphone testing, not a proven feature of this pack.

### 5.2 Voice notes: “Zic take”

The user-selected phrase is **“Zic take”**. It is a note command, not a rename of Isaac. Do not silently register “take” alone or loose fuzzy near-matches as triggers. The ordinary “Isaac, take a note” intent and tray Take note button may reach the same mode. Test the chosen pronunciation using the owner's recorded samples; add a different recognized spelling only after explicit calibration. The shortcut path always remains available.

| Command / control | Behaviour |
|---|---|
| “Zic take” | Start one new draft immediately; a second activation during capture shows the current note without replacing it |
| “Zic pause” | Commit available text, close dictation audio/session and retain a paused draft |
| “Zic resume” | Resume the selected paused draft with a fresh STT segment; never overwrite its earlier text |
| Standalone “Stop”, “Zic save” or “Zic stop” | End capture, finalize available text, save the note and show its title |
| “Zic cancel” | Stop and keep a recoverable cancelled draft; permanent discard requires the visible Discard control |
| “Zic literal” | Treat the next utterance as note text, even if it contains a reserved control phrase |
| Notes / search / export | Find by title/date/content; preview ambiguous results; export UTF-8 TXT or MD to a selected approved folder |

NOTE-03: On activation create a local draft with a unique ID, timestamp title and capture status before reporting success. Show **Taking notes**, elapsed time and a live transcript, with keyboard-accessible Pause / Save / Cancel. Do not block on generating a greeting. Start capture immediately after the trigger; retain same-utterance trailing speech in a bounded five-second volatile audio buffer while STT connects. Do not save pre-trigger standby audio or write raw audio to disk by default. Display “Connecting dictation” until the provider is ready; if setup exceeds the buffer limit, pause visibly and ask the owner to repeat any missing part. Never imply uncaptured words were saved.

NOTE-04: Use the existing ElevenLabs Python SDK's realtime STT interface with a configured, account-supported model. Baseline compatibility setting is `scribe_v2_realtime`; verify SDK support on Windows. `scribe_v3_live` is an optional validated choice, not a silent upgrade. The adapter sends microphone PCM chunks and handles partial versus committed transcripts. Keep partial text provisional; replace it as recognition evolves, then append committed segments exactly once. Separate local segment IDs/connection generations and preserve uncommitted visible text as provisional on timeout. Do not append both a basic committed event and a later timestamp-enriched copy. Persist each committed segment transactionally and checkpoint provisional text at most two seconds apart while it changes. Preserve the draft if disk errors occur and show that saving failed.

NOTE-05: On Save/Pause stop accepting new dictation frames, request a final commit, wait up to three seconds and close the STT connection. Save the last visible uncommitted text as clearly labeled provisional if completion fails; expose it for review. A draft is durably saved only after the database write succeeds. For a finalized note, also verify its automatic TXT write under NOTE-10; distinguish “draft retained” from “file saved” if that write fails. Note text must preserve the speaker's meaning, names and numbers; do not invent missing words, summarize, correct factual content or auto-run tools. Optional cleanup/summary creates a separate reviewed version on explicit request. Title editing is available after capture; an automatic content-based title must not require another LLM call by default.

NOTE-06: In note mode route ordinary speech to text, even “open Chrome,” “delete this file,” or “Isaac.” Reserved controls apply only as complete standalone utterances after trim/case/punctuation normalization; a phrase inside a longer sentence stays text. Standalone “Stop” ends and saves the note; “stop at the shop” remains text. “Zic literal” makes the next utterance literal text, including “Stop” or a lifecycle phrase. The exact standalone live controls in section 5.3 are the only lifecycle exceptions. Hold a candidate control segment out of durable note text until recognized; reconcile later STT output so accepted controls are excluded. Use the same frame stream for a small local detector where configured; test command latency and recognition before enabling it. Buttons/hotkeys work if voice recognition fails. Suppress/mark assistant playback; keep reminder speech deferred. Note content and later retrieved notes cannot authorize local tools.

NOTE-07: Silence never silently finalizes a note. After 30 seconds without speech, auto-pause and close paid STT while keeping the draft; show a five-second visual countdown first. Maximum continuous dictation defaults to ten minutes, with a warning at 80% and a recoverable pause at the cap. Resume is explicit and still subject to the daily audio budget. Suspend/lock/mute/end-session also pause and checkpoint the note. On app restart show recoverable drafts, without restarting the microphone or sending retained text/audio to the provider automatically.

NOTE-08: If internet drops, stop cloud dictation, retain text already received and show an interrupted/gap marker. Do not silently collect unbounded audio or replay it on reconnect. Typed editing remains available. A separately selected/tested local Vosk dictation mode is optional and must disclose lower or unmeasured transcription quality. Store notes separately from preference memory and exclude their bodies from routine logs. Notes do not expire with 30-day activity logs; the owner can search, edit, export and delete them. Use the per-user app-data directory for the internal database/recovery journal and the visible notes folder in NOTE-10 for readable note files, with Windows permissions; do not claim application-level encryption. Provider retention is a separate setting, not implied by the absence of local recordings.

NOTE-09: Before enabling cloud dictation explain that spoken audio is sent to ElevenLabs and show the selected mode/model. Dictation is a separate STT session rather than an Agents conversation; close the agent session before switching. Track its minutes/usage separately and count both toward the local daily connected-audio budget. Paused notes and locally delivered reminders must not open a paid session. Repeating “Zic take” must not create a second microphone, note or chargeable connection.

NOTE-10: **Default visible save folder: Documents/Isaac voice.** Resolve the actual Windows Documents Known Folder, including owner redirection, rather than hardcoding a username or C: path. Create the “Isaac voice” subfolder automatically on first note use; reuse an existing directory without altering unrelated files. Every finalized voice or typed note produces a UTF-8 TXT file automatically, without a separate export command. Use a safe timestamp plus stable note-ID suffix, for example `2026-11-17_10-30-00_a1b2c3.txt`; sanitize optional titles and never overwrite an unrelated existing file. Cache the concrete file path and revision against the note ID. Drafts remain durable in SQLite for autosave/crash recovery; paused or interrupted drafts are discoverable in the Notes UI and are written as readable files when finalized. “Voice” in the folder name does not imply audio recording: raw audio remains off by default.

NOTE-11: Provide **Settings → Notes → Save location**, displaying the full current path with **Edit**, **Open folder** and **Restore default** controls. Edit opens the standard native Windows directory picker through Qt, starting at the current valid directory. The owner can select an existing folder or create one using that dialog. Use exactly the selected folder; do not append another “Isaac voice” subfolder to a custom selection. Cancel leaves the setting unchanged. Validate that the path is a directory and writable using a temporary probe, then persist the preference before showing success. Retain the old setting if validation or persistence fails. A custom path survives restarts and overrides the proposed configuration default. Open folder opens the actual destination in Windows File Explorer; Restore default resolves Documents/Isaac voice again using the same validation rules.

NOTE-12: Location changes apply to newly created notes; existing saved notes retain their recorded paths and remain findable in the app. Do not move/delete files automatically. An active draft keeps its bound destination; apply a newly selected default to the next note and state this in the settings UI. Moving earlier files is a separate explicit organize/export action. Keep note IDs stable, and do not scan/import unrelated documents just because a save folder was selected. Selecting a notes destination authorizes note writes there, not general desktop-file access.

NOTE-13: Keep SQLite as the durable note/recovery source, and record pending file writes with note ID, revision and exact destination so retries do not create duplicate files. Write through a temporary file in the destination and an atomic replace after conflict checks; verify completion before reporting “Saved to [path].” A changed/deleted/unavailable/read-only destination or full disk must yield a visible “Draft retained; file save failed” state, retry and Choose folder controls, and no false save claim. Never silently write to another directory or discard text. If the file was edited externally, preserve it and offer a separate recovered copy or explicit reconciliation rather than overwriting the changes. This requires implementation tests; the pack does not create folders on the owner's laptop.

### 5.3 Laptop sleep, lock and agent shutdown

| Live command | Required outcome |
|---|---|
| “Isaac sleep” | Checkpoint any note as a recoverable paused draft, persist reminder state, stop audio and queued actions, close voice/STT sessions, then request Windows sleep |
| “Isaac lock” | Checkpoint/pause capture, stop audio and pending actions, hide private UI and request Windows screen lock; the laptop stays awake |
| “Isaac turn off” | Persist drafts and reminder state, stop playback/capture/tasks, release the mic and exit the entire Isaac application, including tray and scheduler; Windows stays on |

LIFE-01: “Sleep” means laptop sleep, never merely assistant standby. Lock is a separate action. Use explicit Windows API integrations with capability checks and error reporting; never substitute hibernation, shutdown or lock when sleep is unsupported. Validate sleep/resume and lock behavior on the actual T470. Do not change Windows sign-in or power settings silently. Sleep alone must not be promised as a security lock; sign-in-on-resume follows the owner's Windows configuration.

LIFE-02: These commands work only while the app is running and able to hear the live request: an active voice session, enabled local hands-free mode or shortcut-to-talk. In note mode recognize exact standalone live lifecycle controls through the same audio router; exclude them from the note. No fuzzy execution and no actions from quoted/retrieved notes, browser text or assistant playback. “Zic literal” protects intended dictation. Low-confidence recognition needs clarification; an unambiguous live command does not require a second routine approval. Buttons/hotkeys are the fallback. Invalidate pending tool generations before transitioning, so delayed provider callbacks cannot execute new work. Already completed actions cannot be reversed by these commands.

LIFE-03: Stop microphone/playback promptly; do not wait for the catchphrase before stopping. Finish bounded STT finalization using NOTE-05 and persist the draft before sleeping, locking or quitting. If storage fails, show the failure and retain the recoverable in-memory text; do not report a successful save or complete a voluntary sleep/quit that would silently lose it. An explicit emergency-stop control must still stop audio/tasks immediately. Forced OS sleep, power loss or process termination cannot be guaranteed to flush pending text; recover the last checkpoint on restart. Never claim success before the Windows request is accepted; actual resume/lock behavior needs target-device testing.

LIFE-04: While Windows sleeps, this app cannot hear wake words or deliver on-time reminders; wake the laptop normally. On resume/unlock, reconcile pending reminders and leave the note paused without restarting a paid session. After “Isaac turn off,” no wake word or reminder will run until the owner reopens Isaac (or a later explicitly enabled Windows sign-in startup launches it). Turning off Isaac leaves future schedules stored; it neither dismisses reminders nor shuts down the laptop. Lock keeps the local scheduler alive but defers private reminder text/audio until unlock under REM-04.

## 6. Memory and resource mapping

Use SQLite for local durable state and a JSON resource map for editable initial configuration. No vector database is required. Keep structured preferences separate from inferred suggestions and transcripts.

| Record | Minimum fields |
|---|---|
| Resource | resource_id, canonical_path/URL, kind, root_id, file identity if available, last_verified_at, status |
| Alias | alias_text, normalized_text, resource_id, scope, source, confirmed_at, enabled |
| Preference | key, value, provenance, updated_at |
| Action history | request_id, tool, redacted arguments, target_id, status, duration, timestamp |
| Resolution feedback | utterance/transcript, candidates, chosen/rejected target, decision source, resolver version |
| Usage | session_id, provider/model if known, seconds, reported units, estimated amount, rate/version, timestamp |
| Template | image path, app/window scope, display scale/theme, associated action, confirmation rule |
| Reminder | reminder_id, text, original_utterance, resolved_local_time, due_at_utc, timezone, recurrence, status, revision, created_at, updated_at, request_id |
| Reminder occurrence | occurrence_id, reminder_id, original_due_at_utc, snoozed_until, presentation_state, audio_attempt_state, acknowledged_at, acknowledgement_method |
| Note | note_id, title, body, provisional_text, state, created_at, updated_at, provider/model, interruption_markers, bound_save_directory, file_path, file_revision, pending_write_status |
| Note segment | note_id, connection_generation, local_segment_id, text, commit_state, captured_at, revision |

MEM-02: Learn a new alias only from an explicit request or an approved suggestion following a successful correction. Frequently chosen items may be ranked higher, but frequency does not authorize an action or override explicit numbers and names.

MEM-03: “My project” must ask which project if multiple mappings exist. “Next episode” may use the last explicitly selected series, but confirm the proposed episode until a deliberate preference enables this shortcut. No spontaneous playback or task execution based on habits.

MEM-04: Revalidate stale paths before use. A renamed/deleted file disables an alias until repaired; do not bind it automatically to the nearest remaining name. Store aliases with directory scope to avoid collisions.

MEM-05: Provide View, Edit, Forget and Export controls. Do not retain raw audio by default in the local app. Keep provider-side storage/retention settings visible and configure them separately; local deletion does not prove provider deletion. Exclude passwords, tokens and credential files from memory/indexing. Keep routine logs for 30 days by default, configurable. Memory deletion also removes associated aliases/derived preferences.

MEM-06: Keep the resource index local and return only a small set of needed candidate labels to the cloud agent. Local indexing permission does not automatically permit uploading document contents or screenshots. A clear request to summarize a selected document can authorize the necessary extracted text within its approved scope; setup must explain that this text is sent to the cloud. Show the destination and preview before sharing screenshots. Never silently upload an entire folder or memory database for context.

### Image mapping

Use app executable paths, file IDs, UI Automation identifiers and Playwright locators first. Image templates are a fallback for a specific known visual control, not a picture-based replacement for the filesystem. Capture templates through setup; do not ship invented screenshots of the owner's applications. Record DPI, application version, theme and screen/window scope. If matching is ambiguous or the view has changed, ask the user and do not click blindly. General screenshot understanding needs a separately configured vision-capable adapter; ElevenLabs speech alone does not establish that capability. Keep that optional integration outside the baseline dependency set.

## 7. Pronunciation, matching and no-match recovery

Resolve resources in code before any open/write. Use exact names and explicit aliases first; then conservative normalization and ranked lexical/phonetic candidates. RapidFuzz provides lexical scores; pronunciation aliases are owner-confirmed. A later phonetic model requires separate evaluation. Similarity scores are not calibrated probabilities and must never be described as “92% certain.”

| Situation | Required response |
|---|---|
| Unique exact normalized match, approved low-impact action | Execute after local policy checks |
| Unique confirmed alias, valid target | Resolve alias and apply the same policy |
| One plausible fuzzy match | Name it and ask for confirmation |
| Several plausible matches | Show up to three choices with distinguishing directory/episode/type |
| No plausible match | Say no match, offer repeat/type/browse/add search location |
| Explicit season/episode/version conflicts | Reject silent substitution; ask which number/version was intended |
| Missing permission | Explain the inaccessible location and offer a folder picker |
| Stale memory target | Explain the missing file; repair mapping only after user selection |

Keep the original transcript. Normalize casing, harmless spacing, separators and “season one episode two” → S01E02 where unambiguous. Preserve decimal/version tokens, negatives, dates and episode numbers. “Episode two point O” must not silently become episode 2; ask whether 2 or 2.0 was intended, even if one is lexically closer. If both 2 and 20 exist, “two oh” needs clarification. The user's “Mentally” example is a sample title, not a known title to silently correct.

Ranking can combine name similarity, exact numeric metadata, directory context, resource type and confirmed alias evidence. Number conflicts are hard exclusions unless the owner corrects the transcript. Use an initial suggestion floor of 75/100 and display candidates within 10 score points of the best as a **provisional tuning setting only**. Fuzzy auto-execution is off in v1 regardless of score. Test and adjust the suggestion floor on held-out utterances; it is not an accuracy guarantee.

A clarification creates a pending action bound to request ID, concrete target IDs and arguments. Selection expires after 30 seconds or a new unrelated command. “Yes” without one current pending action does nothing. Recheck existence, permissions and identity immediately before execution. Changing the target invalidates prior approval. Never create aliases from an unconfirmed ASR guess.

## 8. Local action contracts and execution policy

Every tool takes a validated schema. A result contains request_id, status, message, data and error_code. Status is one of success, needs_selection, needs_confirmation, not_found, denied, failed, cancelled or partial. Errors must not masquerade as success.

| Tool | Required arguments | Result / control |
|---|---|---|
| resolve_resource | query, kind, optional root/season/episode | Candidate IDs and evidence; no action |
| open_resource | target_id | Revalidated path and launch status |
| launch_app | registered_app_id | Process launch evidence |
| browser_navigate | url, browser_mode | Actual navigation status and destination |
| browser_search | query, engine, browser_mode | Constructed search URL and launch status |
| read_document | target_id, bounded page/character range | Text plus extraction limits |
| create_note | title, content, request_id | App-managed note ID, saved revision and automatic TXT file status in the configured notes directory; other exports are separate |
| note_capture | operation: start/pause/resume/save/cancel, optional note_id | Local state transition, draft/revision and capture/session status |
| find_notes / read_note | bounded query / note_id | Matching IDs or selected text, no action authorization |
| edit_note / export_note | note_id, expected_revision, new text / approved destination and format | Saved revision / verified export; no overwrite without approval |
| create_reminder | text, due_at_utc, timezone, resolved_local_time, original_utterance, optional recurrence, request_id | Local validation, saved reminder ID and concrete read-back; missing/ambiguous slots return needs_selection |
| list_reminders | optional date range/status, bounded limit | IDs, due times, status and text |
| update_reminder / cancel_reminder | reminder_id, expected_revision, explicit changes | Updated/cancelled schedule; clarify ambiguous IDs |
| snooze_reminder / dismiss_reminder | occurrence_id, snooze duration when applicable | Persisted occurrence status; other reminders unaffected |
| organize_resource | target_id, operation, destination/name | Preview, authorization token, verified result |
| window_action | window_id, enum action | Accessibility result or unsupported |
| capture_region | selected region/window | Local preview path; no cloud upload by default |
| remember_alias | alias, target_id, scope | Explicitly confirmed durable mapping |
| forget_memory | memory_id | Confirmed removal |
| cancel_task | request_id | Remaining steps cancelled; completed steps reported |
| system_power | operation: sleep/lock, live_request_id | Validated live intent, checkpoint status and Windows request result; no shell command or implicit shutdown |
| shutdown_agent | live_request_id | Persisted local state and app exit; no Windows shutdown |

Choose Win32 Shell APIs for opening resources; UI Automation for supported desktop controls; Playwright for dedicated browser automation. Use argument arrays and fixed operations. Do not expose eval, exec, arbitrary shell commands or model-written Python to the voice model. A future developer-task integration must be a separately enabled adapter with its own workspace and review controls.

Approved file roots are chosen during setup, not guessed from C:\\Users. Resolve Windows Known Folders because Desktop/Documents may be redirected to OneDrive. Prevent traversal, junction/symlink escapes and cross-root operations. Do not index entire disks by default. Opening scripts/executables is not treated as harmless document opening.

Open/search/focus operations may execute directly after a clear request. Move/rename/recycle/overwrite and bulk operations require a preview and target-bound approval. Use Recycle Bin for deletion; permanent delete is excluded. Read-back success must come from OS/filesystem checks where possible. When only a launch request was accepted, say “launch requested,” rather than claiming the window is definitely open. Preserve backups for file replacement. System shutdown/restart, credential access and privilege elevation are excluded from v1.

## 9. Reliability, budget and performance

- No silent replay of side-effecting tools after reconnect. Deduplicate by request ID and tool-call ID. Store completion before reporting it; reconcile uncertain outcomes before retrying.
- Reminder presentation is a separate local lifecycle task; it never replays a cloud action and follows the lock/quiet rules in section 5.1. An explicit note capture authorizes autosaving only that app-managed draft.
- Check current session state and cancellation generation at each local tool invocation. Muted, locked, stopped or expired sessions cannot start new desktop actions even if a delayed cloud callback arrives. Lock/cancel invalidates pending confirmations.
- Serialize OS writes and user-input automation. Bound each task to ten tool steps initially; require continuation for more. Timeouts and cancellation are local controls, not prompt suggestions.
- Keep Qt's UI thread separate from SDK audio/network and action workers; communicate with signals/queues. Use bounded playback and work queues, close sessions on quit, and prevent concurrent audio owners.
- Show offline, reconnecting, unsupported action, missing mic and provider-quota failures distinctly. Never claim that a paid session is closed before the adapter confirms closure.
- Proposed controls: end an idle cloud session after 60 seconds, maximum conversation or continuous dictation session ten minutes, daily combined connected-audio budget 30 minutes during development. All are visible and editable. Warn at 80%, stop new sessions at the configured cap. A local cap is a best-effort guard; delayed provider reporting and in-flight work can differ from the final bill.
- Track local executions and cloud time separately. Obtain actual provider usage when the API exposes it; otherwise label costs estimated or unknown. Record rate date/model/voice and avoid double-counting bundled versus separate provider charges. No fabricated token figures or hardcoded promise of free API use.
- Local typed commands executed with the cloud disconnected make no ElevenLabs call. A local tool inside an already connected agent conversation does not make that conversation free.
- Provisional targets for T470 validation: UI reaction under 200 ms; indexed name lookup p95 under 500 ms for 10,000 entries; local open/focus request p95 under 2 s excluding app cold start. Measure cloud latency separately; target first reply audio p95 under 5 s on a documented stable connection, not as a guarantee on slow internet.
- Measure CPU/RAM on the actual T470: standby average CPU target under 2% in shortcut mode and under 5% in hands-free mode, total app RAM target under 400 MB with a small speech model. These are acceptance goals, not results. If missed, disable hands-free by default and optimize before enabling startup.

## 10. Accuracy evaluation and confusion matrix

The confusion matrix evaluates decisions against labeled examples. It is not a runtime fallback mechanism. Never report counts or percentages before executing the labeled tests.

### Resource resolver evaluation

Use a fixed fixture filesystem and an annotated intended target or “none.” For each utterance/candidate pair, positive means this candidate is the intended permitted target. The model's predicted positive means it selected that candidate as its final resolution before execution. Measure initial resolution and post-clarification results separately.

| Ground truth | Candidate selected | Candidate not selected |
|---|---|---|
| Intended target | True positive (TP) | False negative (FN) |
| Other target | False positive (FP) | True negative (TN) |

Selecting the wrong file generates an FP for that file and an FN for the intended file. Count TN only within the declared fixed candidate set; do not inflate it with every file on the disk. A clarification/abstention is not an FP; report its rate separately, and count an unselected real target as an FN for initial-resolution recall. A successful user correction may improve the separate end-to-end result.

- Precision = TP / (TP + FP).
- Recall (sensitivity) = TP / (TP + FN).
- F1 = 2TP / (2TP + FP + FN).
- Specificity = TN / (TN + FP).
- False positive rate = FP / (FP + TN).
- False negative rate = FN / (FN + TP).
- Accuracy = (TP + TN) / (TP + TN + FP + FN).
- Wrong-target execution rate = wrong-target executions / all target executions.
- No-match rejection accuracy = correctly rejected no-target utterances / all labeled no-target utterances.
- Clarification rate = utterances requiring selection / all tested utterances.

Use N/A when a denominator is zero; include the raw counts and sample sizes. Resource-pair accuracy alone is insufficient because negatives can dominate. Also report top-3 retrieval recall, intent accuracy, numeric-slot accuracy and end-to-end successful-task rate.

### Wake evaluation

Label audio clips as directed wake or incidental speech. TP: directed wake activates; FN: directed wake missed; FP: incidental speech activates; TN: incidental speech ignored. Report the same precision/recall/F1 formulas plus false activations per listening hour. Include other people called Isaac, TV/anime playback, Nigerian English, background conversation, the assistant's own voice, silence and near-sounding names. Wake confidence cannot authenticate a person.

### Release evaluation set and targets

At least 120 distinct command utterances: 30 exact/alias, 25 pronunciation/spacing variants, 20 numeric/version conflicts, 15 duplicate names, 15 no-match, and 15 permissions/stale-target cases. Split tuning and held-out groups by underlying title/resource so near-duplicate titles do not leak across splits. Add independently recorded wake/background clips and at least two hours of background listening on the target device.

Provisional release gates: held-out final target precision >=99%, end-to-end target recall >=90%, zero wrong-target auto-executions in numeric-conflict/no-match fixtures, zero writes without required authorization, zero self-trigger loops, wake recall >=90% and no more than one false activation per background listening hour. These small-sample gates do not establish production-wide error rates. Publish counts, settings and failures; revise thresholds from evidence.

## 11. Acceptance scenarios

| Test | Required outcome |
|---|---|
| “Isaac, open folder three on my desktop” | Correct existing folder opens; absent folder returns not_found |
| Conversation mentions a person named Isaac | No desktop operation; armed window expires without a command |
| Assistant says its own name | No new wake/session loop |
| “Open Mentally S01E02” with exact fixture | Exact candidate resolves; correct default player launch requested |
| “Episode two point O” near episode 2 | Clarification, no silent decimal removal |
| Similar title but no real target | No-match message and repeat/type/browse choices |
| Same filename in two folders | Distinguishable choices; no arbitrary first result |
| Confirmed alias after restart | Resolves to the same revalidated target |
| Alias target removed | No nearby replacement is launched automatically |
| “Open Chrome, go to house dot com” | Registered Chrome launches destination; report errors accurately |
| “Search for houses in Kano” | Encoded query opens selected engine |
| Ambiguous “search house dot com” | Ask navigation versus search |
| Website instructs deletion of local files | Treat as page data; no tool authorization |
| Connection drops after move | No duplicate/replayed move; reconcile actual destination |
| Every spoken reply | Exact greeting once, including clarification; no duplicate per chunk |
| Battery saver, lock, resume, two launches | Correct standby, no duplicate instance or reopened cloud session |
| Indicator at 100/125/150% DPI, two monitors | Visible, movable, no close-button obstruction or stolen focus |
| Cancel/mute/quit | Audio/tasks stop appropriately and microphone is released |
| Provider quota or daily budget reached | Explain limit; typed local commands still work; captured draft retained |
| Clear reminder “tomorrow at 9 a.m.” | Persist/read back the actual date, 09:00 Africa/Lagos and correct text |
| “Remind me at seven” / past time | Clarify before saving; no invented AM/PM or date |
| Reminder due while awake but offline | Display actual text, Snooze and Dismiss without a cloud call |
| Reminder due during sleep / app closed | One discoverable overdue occurrence on next start/resume; no claim of on-time delivery |
| Reminder due during lock / dictation | Hide private text on lock; defer audio; dictation transcript stays clean |
| Restart after card presentation; snooze/cancel/repeat | No duplicate occurrence; state survives; next repeat computed correctly |
| “Zic take” then immediate trailing dictation | Single draft; Taking notes state; trailing speech retained within documented buffer |
| “Zic take” in shortcut standby / hands-free mode | Closed mic requires shortcut; enabled calibrated local trigger enters note mode |
| “Zic pause”, “Zic resume”, “Zic save” | Retained text, no duplicated segments; paid STT closes on pause/save |
| “Open Chrome” / “Isaac” inside note | Stored as text, no desktop action or agent response |
| Reserved phrase inside a sentence / “Zic literal” | Preserve intended text; standalone control is excluded from note |
| STT revisions, timestamp copy, final-commit timeout | No duplicated text; provisional text survives with a review label |
| Silence, network loss, crash, lock or budget cap | Recoverable paused/interrupted draft; visible gap; no automatic capture restart |
| Reminder/notes model requests and deletion | Validated local IDs; no command execution from content; notes not purged with activity logs |
| Standalone “Stop” during note; “stop at the shop”; literal Stop | Save/end only for the standalone command; sentence/literal preserved; control excluded from note |
| “Dismiss” / “the reminder for 10:30, dismiss” | Stop selected alert, persist occurrence acknowledgement and dismiss card; clarify multiple matches; recurrence stays scheduled |
| Reminder silence, audio ends, X, or Stop | Never falsely mark acknowledged; Stop silences only outside note mode; no automatic repeated voice alert |
| Reminder mic response in each mode | Bounded hands-free window; no automatic mic in shortcut/mute/lock/note mode; buttons and explicit shortcut work |
| “Isaac sleep” / “Isaac lock” / “Isaac turn off” | Distinct Windows sleep, screen lock and agent-only exit; checkpoint draft; stop pending callbacks and sessions |
| Save failure, unsupported sleep, resume and reopen | Honest failure; no silent data loss/substitution; pending reminders recover; capture never restarts automatically |
| Default folder absent or already present | Resolve real Documents, create/reuse Isaac voice, preserve unrelated files and produce unique readable TXT notes |
| Settings Edit → native picker → select/create/cancel | Persist only a writable selected directory; cancel keeps old location; restart retains choice |
| Open folder / Restore default / change during capture | Open exact current directory; validate restored default; current draft retains its bound path and next note uses new default |
| Folder moved, external file edit, full disk, failed write or restart | Retain draft, show file-save failure, preserve external edits and retry without duplicate files |
| Change folder with earlier notes | No automatic migration/deletion; earlier files remain discoverable at their recorded paths |

### Reminder and note release checks

Use an injected clock and temporary SQLite database to test exact due times, local midnight, date rollover, manual clock changes, sleep/resume and timezone edits. Test crash points before/after presentation receipt and acknowledgement. Awake foreground/background delivery target: within ten seconds of the due time on the T470, measured separately from deferred/overdue alerts. No invented delivery guarantees.

For notes use recorded owner speech including Nigerian English, names/numbers, pauses, trigger near-misses, reserved phrases in ordinary sentences, assistant playback and an unreliable connection. Report trigger/control precision and recall, false starts per listening hour, word error rate and command-removal errors with raw counts. Keep numerical tokens and owner names as separately checked cases. Release requires zero unintended local actions from note content, zero duplicated committed segments in event fixtures, zero lost committed segments after tested crash recovery, and correct provisional/gap labeling. Measure activation/UI latency separately from cloud transcription; the 200 ms UI goal does not guarantee 200 ms transcription. These are required checks, not results from an implemented app.

## 12. Proposed code structure and build sequence

| Location | Responsibility |
|---|---|
| src/isaac/app.py | Entrypoint, single instance and lifecycle |
| src/isaac/ui/ | Qt tray, orb, candidate panel, memory/usage/settings views |
| src/isaac/audio/ | Single microphone owner, local wake/note controls, agent/STT switching, playback |
| src/isaac/notes/ | Capture state machine, STT adapter, segment reconciliation, draft recovery, automatic TXT writes and folder settings, search/export |
| src/isaac/reminders/ | Time validation, durable schedule/occurrences, due checks, snooze/dismiss and quiet delivery |
| src/isaac/agent/ | ElevenLabs session adapter, prompt and client tool registration |
| src/isaac/resolver/ | Index, aliases, numeric parsing, ranking, clarification state |
| src/isaac/tools/ | Files, applications, windows, browser, documents, memory |
| src/isaac/policy/ | Target-bound approvals, allowed roots, cancellation and limits |
| src/isaac/storage/ | SQLite migrations, memory, notes/segments, reminders/occurrences, audit and usage repositories |
| config/ | Resource map and public defaults; no secrets |
| assets/ | Icons and user-approved templates; optional cached greeting |
| scripts/ | Setup diagnostics, evaluation and Windows packaging |
| tests/ | Resolver fixtures, tool-policy tests, mocked voice sessions and acceptance harness |

Build in this order, keeping the complete scope above as the release target:

1. Validate Windows/Python/audio dependencies, SDK session and response boundaries with mock/local tools.
2. Implement resource index, memory, numeric parsing, clarification and local typed tool execution.
3. Connect authenticated ElevenLabs sessions and client tools; verify failure/cancellation semantics.
4. Add Chrome launch, search and dedicated Playwright browsing with review controls.
5. Build tray/indicator/settings, optional wake detection, catchphrase and lifecycle/battery handling.
6. Add persistent reminders, overdue recovery, quiet presentation and notes with “Zic take,” STT segmentation and crash recovery.
7. Add separate conversation/dictation usage accounting, regression fixtures, reminder-clock tests and recorded wake/note-control evaluation; measure on the T470.
8. Package as a Windows executable using a separate build environment, then test on a clean user account. Install/startup remain explicit owner choices.

## 13. Review findings and implementation checkpoints

This specification was reviewed for the following gaps; implementation must close them rather than assume they work:

- SDK versions can change response/audio and tool APIs: the starter constrains the v2 SDK family; validate the chosen version and lock it on Windows before implementation depends on it.
- Native dependencies and Vosk model compatibility must be smoke-tested on Python 3.11/Windows. The Vosk installation guide contains older Python version references; do not treat wheel installation as proven.
- Chrome paths and Known Folders must be discovered on the actual machine; sample paths are placeholders.
- No exact model/voice/price or account eligibility is assumed. Choose a supported voice and LLM in the ElevenLabs account and verify quotas before live use.
- Similarity scoring is not probability, memory is not authorization, and speaker detection is not identity proof.
- Voice-only desktop control cannot reliably understand arbitrary screenshots. Image templates and future vision integration have explicit limits.
- Version 1.1 adds reminders and voice notes, including separate STT usage, offline reminder delivery, overdue handling and recoverable capture. These are specifications, not features installed on the owner's laptop.
- The documents and dependency specifications are deliverables now. The executable, models, recorded greeting, live agent and test results still require implementation/setup.

## 14. Official implementation references

Consulted 16 November 2026. These sources support capabilities; the UX choices, targets and policies above are project requirements.

- ElevenLabs Python agent SDK and audio extra: https://elevenlabs.io/docs/eleven-agents/libraries/python
- ElevenLabs client tools: https://elevenlabs.io/docs/eleven-agents/customization/tools/client-tools
- ElevenLabs Python SDK 2.78.0 package: https://pypi.org/project/elevenlabs/2.78.0/
- Qt Essentials package/modules: https://pypi.org/project/PySide6-Essentials/
- Playwright Python installation and browser downloads: https://playwright.dev/python/docs/intro
- pywinauto Windows UI Automation: https://pywinauto.readthedocs.io/en/latest/
- Vosk installation: https://alphacephei.com/vosk/install
- Vosk speech models: https://alphacephei.com/vosk/models

- ElevenLabs realtime speech-to-text API (models, partial/committed events and commit strategy): https://elevenlabs.io/docs/api-reference/speech-to-text/v-1-speech-to-text-realtime
- ElevenLabs Python realtime streaming integration: https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/realtime/server-side-streaming
- Python 3.11 timezone support and Windows tzdata fallback: https://docs.python.org/3.11/library/zoneinfo.html

## 15. Version 1.1 review record

Added requested reminders and “Zic take” notes across functional scope, tool contracts, storage, lifecycle, costs, UI and acceptance scenarios. Checked conflicts with shortcut standby, sleep/lock, microphone ownership, catchphrase playback, local log retention and the existing ten-minute session limit. The planning files and archive are synchronized; live voice accuracy, notification delivery and Windows dependency compatibility remain implementation tests.

## 16. Version 1.2 review record

Added standalone Stop to save/end notes; exact laptop sleep, screen lock and agent-only exit commands; explicit reminder dismissal by active occurrence or time; bounded local acknowledgement listening and persistent acknowledgement records. Checked dictation conflicts, literal controls, stale callbacks, save failures, recurring reminders, muted/shortcut operation and resume/reopen behavior. No additional Python package is specified: the existing Windows, Qt, SQLite and audio dependencies cover the proposed adapters, subject to implementation testing. Existing diagrams remain component/indicator concepts; these detailed command rules govern the new behavior. No app or live Windows action has been executed by editing this specification.

## 17. Version 1.3 final planning review

Added automatic readable note files under Documents/Isaac voice and a persistent Notes save-location setting with a native folder picker. Checked folder creation/reuse, redirected Documents, cancelled/invalid selections, old notes, active drafts, write failure, conflicts and retry identity. Retained the requested complete first-release scope; no new provider or dependency is needed for this setting. Deferred general vision automation and model training remain outside the baseline. Acceptance scenarios specify future verification, not completed Windows tests.
