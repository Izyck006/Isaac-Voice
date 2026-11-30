"""Deterministic fake SDK sessions. These are not live ElevenLabs tests."""
import time

import pytest

from isaac.policy import AudioLease
from isaac.voice import ConversationAdapter


def test_api_errors_are_actionable_without_disclosing_response_secrets():
    from elevenlabs.core.api_error import ApiError
    from isaac.voice import explain_error
    error = ApiError(status_code=401, headers={"secret": "sensitive"}, body={"detail": {
        "status": "missing_permissions", "message": "sensitive signed URL or API key"}})
    result = explain_error(error)
    assert "HTTP 401" in result and "missing_permissions" in result
    assert "sensitive" not in result
    unknown = ApiError(status_code=404, body={"detail": {"status": "secret-key-value"}})
    assert "secret-key-value" not in explain_error(unknown)
    assert "agent ID" in explain_error(unknown)


def test_secure_setup_uses_windows_backend_without_writing_real_secret(monkeypatch):
    import keyring
    from keyring.backends.Windows import WinVaultKeyring
    from isaac.voice import save_credential
    saved = []
    monkeypatch.setattr(keyring, "get_keyring", lambda: WinVaultKeyring())
    monkeypatch.setattr(keyring, "set_password", lambda *args: saved.append(args))
    save_credential("fixture-only")
    assert saved == [("Isaac", "elevenlabs", "fixture-only")]
    monkeypatch.setattr(keyring, "get_keyring", lambda: object())
    with pytest.raises(RuntimeError):
        save_credential("fixture-only")


def test_missing_credentials_does_not_claim_microphone(monkeypatch):
    monkeypatch.setattr("isaac.voice.credential", lambda: None)
    lease = AudioLease()
    adapter = ConversationAdapter(lease, lambda *args: None, lambda *args: {})
    with pytest.raises(ValueError):
        adapter.start("agent-fixture", 0)
    assert lease.owner is None


def test_fake_sdk_session_closes_and_reports_real_local_duration(monkeypatch):
    import elevenlabs.client
    import elevenlabs.conversational_ai.conversation as sdk
    import elevenlabs.conversational_ai.default_audio_interface as audio
    events = []
    calls = []
    monkeypatch.setattr("isaac.voice.credential", lambda: "fixture-key-not-a-real-key")
    monkeypatch.setattr(elevenlabs.client, "ElevenLabs", lambda **args: object())
    monkeypatch.setattr(audio, "DefaultAudioInterface", lambda: object())
    class FakeConversation:
        def __init__(self, *args, **kwargs):
            self.callbacks = kwargs
        def start_session(self):
            calls.append("start")
            self.callbacks["callback_agent_response"]("Konnichiwa Wagwan! Fixture reply")
        def end_session(self):
            calls.append("end")
        def wait_for_session_end(self):
            calls.append("joined")
    monkeypatch.setattr(sdk, "Conversation", FakeConversation)
    lease = AudioLease()
    adapter = ConversationAdapter(lease, lambda *event: events.append(event), lambda *args: {})
    adapter.start("fixture-agent", 1, budget_seconds=.01)
    adapter.thread.join(5)
    assert not adapter.thread.is_alive()
    assert lease.owner is None
    assert calls[0] == "start" and "end" in calls and "joined" in calls
    assert [event for event in events if event[0] == "usage"][0][1]["seconds"] > 0
    assert not [event for event in events if event[0] == "warning"]


def test_fake_sdk_auth_failure_is_not_success_or_secret_leak(monkeypatch):
    import elevenlabs.client
    import elevenlabs.conversational_ai.conversation as sdk
    import elevenlabs.conversational_ai.default_audio_interface as audio
    events = []
    monkeypatch.setattr("isaac.voice.credential", lambda: "secret-fixture")
    monkeypatch.setattr(elevenlabs.client, "ElevenLabs", lambda **args: object())
    monkeypatch.setattr(audio, "DefaultAudioInterface", lambda: object())
    class BrokenConversation:
        def __init__(self, *args, **kwargs):
            pass
        def start_session(self):
            raise RuntimeError("provider URL with secret-fixture")
        def end_session(self):
            pass
    monkeypatch.setattr(sdk, "Conversation", BrokenConversation)
    lease = AudioLease()
    adapter = ConversationAdapter(lease, lambda *event: events.append(event), lambda *args: {})
    adapter.start("fixture-agent", 1)
    adapter.thread.join(5)
    assert lease.owner is None
    assert any(event[0] == "error" for event in events)
    assert "secret-fixture" not in str(events)


def test_uncertain_close_keeps_audio_lease(monkeypatch):
    import elevenlabs.client
    import elevenlabs.conversational_ai.conversation as sdk
    import elevenlabs.conversational_ai.default_audio_interface as audio
    events = []
    monkeypatch.setattr("isaac.voice.credential", lambda: "fixture-key")
    monkeypatch.setattr(elevenlabs.client, "ElevenLabs", lambda **args: object())
    monkeypatch.setattr(audio, "DefaultAudioInterface", lambda: object())
    class UncertainConversation:
        def __init__(self, *args, **kwargs):
            pass
        def start_session(self):
            pass
        def end_session(self):
            raise RuntimeError("closure uncertain")
    monkeypatch.setattr(sdk, "Conversation", UncertainConversation)
    lease = AudioLease()
    adapter = ConversationAdapter(lease, lambda *event: events.append(event), lambda *args: {})
    adapter.start("fixture-agent", 1, budget_seconds=.01)
    adapter.thread.join(5)
    assert lease.owner == "conversation"
    assert any("closure could not be confirmed" in str(event) for event in events)
    assert not any(event[0] == "state" and "standby" in str(event) for event in events)
