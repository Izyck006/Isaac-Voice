"""Realtime STT worker with bounded startup buffering and explicit finalization."""
import asyncio
import base64
import queue
import threading
import time

from .voice import credential


class DictationAdapter:
    def __init__(self, lease, emit):
        self.lease, self.emit = lease, emit
        self.stop_requested = threading.Event()
        self.thread = None

    def start(self, note_id, generation, budget_seconds=600):
        if not credential():
            raise ValueError("Configure the ElevenLabs key before cloud dictation")
        self.lease.acquire("dictation")
        self.stop_requested.clear()
        self.thread = threading.Thread(target=lambda: asyncio.run(self._run(note_id, generation, budget_seconds)), daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_requested.set()

    async def _run(self, note_id, generation, budget):
        start = time.monotonic()
        audio = stream = connection = None
        frames = queue.Queue(maxsize=50)  # five seconds, 100 ms PCM frames
        partial = [""]
        segment = [0]
        activity = [start]
        final_commit = asyncio.Event()
        loop = asyncio.get_running_loop()

        def emit(kind, data):
            self.emit(kind, {"note_id": note_id, "generation": generation, **data})

        def partial_event(event):
            partial[0] = event.get("text", "")
            activity[0] = time.monotonic()
            emit("partial", {"segment": str(segment[0]), "text": partial[0]})

        def committed(event):
            text = event.get("text", "")
            if text:
                emit("committed", {"segment": str(segment[0]), "text": text})
                segment[0] += 1
            partial[0] = ""
            activity[0] = time.monotonic()
            final_commit.set()

        try:
            import pyaudio
            from elevenlabs import ElevenLabs, AudioFormat, CommitStrategy, RealtimeEvents
            audio = pyaudio.PyAudio()

            def capture(data, count, timing, status):
                if self.stop_requested.is_set():
                    return (None, pyaudio.paComplete)
                try:
                    frames.put_nowait(data)
                except queue.Full:
                    self.stop_requested.set()
                    emit("error", {"message": "Dictation buffer overflow; capture paused. Some speech was not captured."})
                return (None, pyaudio.paContinue)

            stream = audio.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True,
                                frames_per_buffer=1600, stream_callback=capture)
            emit("state", {"message": "Connecting dictation — audio goes to ElevenLabs"})
            connection = await asyncio.wait_for(ElevenLabs(api_key=credential()).speech_to_text.realtime.connect({
                "model_id": "scribe_v2_realtime", "audio_format": AudioFormat.PCM_16000, "sample_rate": 16000,
                "commit_strategy": CommitStrategy.VAD, "include_timestamps": False,
            }), timeout=5)
            connection.on(RealtimeEvents.PARTIAL_TRANSCRIPT, partial_event)
            connection.on(RealtimeEvents.COMMITTED_TRANSCRIPT, committed)
            # Timestamp copies are intentionally not subscribed; they are not new segments.
            connection.on(RealtimeEvents.ERROR, lambda event: self.stop_requested.set())
            connection.on(RealtimeEvents.CLOSE, lambda: self.stop_requested.set())
            emit("state", {"message": "Taking notes — cloud dictation"})
            while not self.stop_requested.is_set():
                if time.monotonic() - start >= budget or time.monotonic() - activity[0] >= 30:
                    break
                if time.monotonic() - activity[0] >= 25:
                    emit("state", {"message": "Silence: pausing in five seconds"})
                try:
                    frame = frames.get_nowait()
                    await asyncio.wait_for(connection.send({"audio_base_64": base64.b64encode(frame).decode()}), 3)
                except queue.Empty:
                    await asyncio.sleep(.02)
            stream.stop_stream()
            final_commit.clear()
            await asyncio.wait_for(connection.commit(), 3)
            try:
                await asyncio.wait_for(final_commit.wait(), 3)
            except TimeoutError:
                emit("state", {"message": "Final commit timed out; provisional text retained for review"})
        except Exception as exc:
            emit("error", {"message": f"Dictation interrupted ({type(exc).__name__}); draft retained, possible capture gap"})
        finally:
            if stream:
                stream.close()
            if audio:
                audio.terminate()
            if connection:
                try:
                    await asyncio.wait_for(connection.close(), 3)
                except Exception:
                    emit("error", {"message": "STT close could not be confirmed; do not start another session"})
                    # Hold lease on uncertain provider closure.
                    return
            self.lease.release("dictation")
            emit("closed", {"seconds": time.monotonic() - start, "provisional": partial[0]})
