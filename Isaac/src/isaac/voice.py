"""Optional real SDK conversation adapter. No connections are opened at import/startup."""
import os
import threading
import time

PREFIX = "Konnichiwa Wagwan!"


def explain_error(exc):
    """Expose only HTTP status and allowlisted provider codes, never raw headers/body."""
    status = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    detail = body.get("detail", {}) if isinstance(body, dict) else {}
    code = detail.get("status") if isinstance(detail, dict) else None
    reasons = {
        "missing_permissions": "The API key lacks permission for this operation. Agent conversation authorization requires ElevenAgents Write access (convai_write).",
        "invalid_api_key": "The API key was rejected. Store the full newly created API key in Settings.",
        "quota_exceeded": "The ElevenLabs account or key has reached its usage limit.",
        "agent_not_found": "This agent ID is not accessible in the API key's workspace. Check the ID and account.",
        "insufficient_permissions": "The API key cannot access this agent. Check its Agents permissions and workspace.",
    }
    if code in reasons:
        return f"ElevenLabs HTTP {status} ({code}): {reasons[code]}"
    hints = {400: "Check the agent configuration and publish status.",
             401: "Check the API key and its permissions.",
             403: "Check key permissions and access to the agent's workspace.",
             404: "Check the agent ID and that the key belongs to the same workspace.",
             422: "Check the agent ID and configuration.",
             429: "The service is limiting requests or account usage; check account limits."}
    if isinstance(status, int):
        return f"ElevenLabs HTTP {status}: {hints.get(status, 'Provider request failed; retry later or inspect the account dashboard.')}"
    return f"Voice session failed ({type(exc).__name__}); check configuration and connectivity"


def credential():
    import keyring
    return keyring.get_password("Isaac", "elevenlabs") or os.getenv("ELEVENLABS_API_KEY")


def save_credential(value):
    import keyring
    # Refuse plaintext fallback backends.
    if os.name != "nt" or type(keyring.get_keyring()).__module__ != "keyring.backends.Windows":
        raise RuntimeError("Windows Credential Manager backend is unavailable")
    keyring.set_password("Isaac", "elevenlabs", value)


class ConversationAdapter:
    def __init__(self, lease, emit, dispatch):
        self.lease, self.emit, self.dispatch = lease, emit, dispatch
        self.session = None
        self.thread = None
        self.stop_requested = threading.Event()

    def start(self, agent_id, generation, budget_seconds=600):
        if self.thread and self.thread.is_alive():
            raise RuntimeError("Previous session is still closing")
        if not agent_id or not credential():
            raise ValueError("Configure an ElevenLabs agent ID and a key in Settings")
        self.lease.acquire("conversation")
        self.stop_requested.clear()
        self.thread = threading.Thread(target=self._run, args=(agent_id, generation, budget_seconds), daemon=True)
        self.thread.start()

    def _run(self, agent_id, generation, budget_seconds):
        start = time.monotonic()
        last_activity = [start]
        started = False
        try:
            from elevenlabs.client import ElevenLabs
            from elevenlabs.conversational_ai.conversation import Conversation, ClientTools
            from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface
            tools = ClientTools()

            def command(args):
                last_activity[0] = time.monotonic()
                if self.stop_requested.is_set():
                    return {"status": "cancelled", "message": "Session ended"}
                # Only the constrained local command parser, not arbitrary code, is exposed.
                return self.dispatch(args, generation)

            tools.register("local_command", command)

            def response(text):
                last_activity[0] = time.monotonic()
                if not text.startswith(PREFIX) or text.count(PREFIX) != 1:
                    self.emit("warning", "Agent response violates greeting policy; fix the agent prompt")
                self.emit("assistant", text)

            def transcript(text):
                last_activity[0] = time.monotonic()
                self.emit("transcript", text)

            self.session = Conversation(ElevenLabs(api_key=credential()), agent_id, requires_auth=True,
                                        audio_interface=DefaultAudioInterface(), client_tools=tools,
                                        callback_agent_response=response, callback_user_transcript=transcript,
                                        callback_disconnect=lambda detail: self.stop_requested.set(),
                                        callback_end_session=lambda: self.stop_requested.set())
            if self.stop_requested.is_set():
                return
            self.session.start_session()
            started = True
            self.emit("state", "Conversation starting — audio is sent to ElevenLabs")
            while not self.stop_requested.wait(.1):
                if time.monotonic() - start >= budget_seconds or time.monotonic() - last_activity[0] >= 60:
                    self.stop_requested.set()
            self.session.end_session()
            self.session.wait_for_session_end()
        except Exception as exc:
            # Do not expose provider exception strings that could include credentials/URLs.
            self.emit("error", explain_error(exc))
        finally:
            closed = True
            if self.session:
                try:
                    self.session.end_session()
                    if started:
                        self.session.wait_for_session_end()
                except Exception:
                    closed = False
            if not closed:
                self.emit("error", "Voice closure could not be confirmed; audio ownership retained. Restart only after resolving the session.")
                return
            self.session = None
            self.lease.release("conversation")
            self.emit("usage", {"kind": "conversation", "seconds": time.monotonic() - start,
                                "provider_cost": None, "measurement": "local session elapsed; not provider billing"})
            self.emit("state", "Session worker stopped; shortcut standby")

    def stop(self):
        self.stop_requested.set()
        if self.session:
            # SDK end_session can join workers; keep it off Qt's event loop.
            threading.Thread(target=self.session.end_session, daemon=True).start()
