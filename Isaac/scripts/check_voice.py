"""Check saved agent authorization only. Never opens audio or prints secrets/signed URLs."""
import json
import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from isaac.voice import credential, explain_error
from isaac.windows import known_folder
from elevenlabs.client import ElevenLabs

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-id", help="Explicit non-secret agent ID to check")
    args = parser.parse_args()
    database = known_folder("LocalAppData") / "Isaac" / "isaac.sqlite3"
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute("SELECT value FROM records WHERE kind='preference' AND id='agent_id'").fetchone()
    agent_id = args.agent_id or (json.loads(row[0]) if row else "")
    key = credential()
    print(json.dumps({"agent_id": agent_id, "key_present": bool(key)}))
    if not agent_id or not key:
        print("Save an agent ID and API key in Settings first.")
        return 1
    try:
        ElevenLabs(api_key=key).conversational_ai.conversations.get_signed_url(
            agent_id=agent_id, request_options={"timeout_in_seconds": 15, "max_retries": 0})
        print("Agent authorization succeeded. No microphone or conversation session was started.")
        return 0
    except Exception as exc:
        print(explain_error(exc))
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
