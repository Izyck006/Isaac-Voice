"""Persistent schedules and occurrences; delivery does not acknowledge receipt."""
import re
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc


def utcnow():
    return datetime.now(UTC)


def localize(naive, zone):
    tz = ZoneInfo(zone)
    alternatives = {naive.replace(tzinfo=tz, fold=fold).astimezone(UTC)
                    for fold in (0, 1)
                    if naive.replace(tzinfo=tz, fold=fold).astimezone(UTC).astimezone(tz).replace(tzinfo=None) == naive}
    if len(alternatives) != 1:
        raise ValueError("Ambiguous or nonexistent local time; choose a concrete UTC offset")
    return alternatives.pop()


def parse_request(text, now, zone="Africa/Lagos"):
    value = re.sub(r"^isaac[, ]+", "", text.strip(), flags=re.I)
    relative = re.fullmatch(r"remind me in (\d+) (minutes?|hours?) to (.+)", value, re.I)
    if relative:
        number, unit, body = relative.groups()
        seconds = int(number) * (60 if unit.lower().startswith("minute") else 3600)
        if not 0 < seconds <= 366 * 86400:
            raise ValueError("Choose a delay from one minute to one year")
        return body, now + timedelta(seconds=seconds)
    value = value.replace("a.m.", "am").replace("p.m.", "pm")
    pattern = r"tomorrow at (\d{1,2})(?::(\d{2}))?\s*(am|pm)"
    front = re.fullmatch(r"remind me " + pattern + r" to (.+)", value, re.I)
    back = re.fullmatch(r"remind me to (.+) " + pattern, value, re.I)
    if front:
        hour, minute, meridian, body = front.groups()
    elif back:
        body, hour, minute, meridian = back.groups()
    else:
        raise ValueError("Specify 'in 20 minutes to …' or 'tomorrow at 9 am to …', or use the exact-date form")
    if not 1 <= int(hour) <= 12 or not 0 <= int(minute or 0) < 60:
        raise ValueError("Invalid reminder time")
    day = now.astimezone(ZoneInfo(zone)).date() + timedelta(days=1)
    naive = datetime.combine(day, datetime.min.time()).replace(
        hour=int(hour) % 12 + (12 if meridian.lower() == "pm" else 0), minute=int(minute or 0))
    return body, localize(naive, zone)


class Reminders:
    def __init__(self, store, clock=utcnow):
        self.store, self.clock = store, clock

    def create(self, text, due, zone="Africa/Lagos", recurrence="none", request_id=None, original=""):
        ZoneInfo(zone)
        if due.tzinfo is None or due <= self.clock():
            raise ValueError("A future, timezone-aware due time is required")
        if recurrence not in {"none", "daily", "weekly"} or not text.strip():
            raise ValueError("Invalid recurrence or empty reminder")
        key = request_id or uuid.uuid4().hex
        existing = self.store.get("reminder", key)
        if existing:
            if existing["text"] != text or existing["initial_due"] != due.astimezone(UTC).isoformat():
                raise ValueError("Request ID was already used with different arguments")
            return existing
        reminder = {"id": key, "text": text, "due": due.astimezone(UTC).isoformat(),
                    "initial_due": due.astimezone(UTC).isoformat(), "zone": zone,
                    "local_time": due.astimezone(ZoneInfo(zone)).isoformat(), "recurrence": recurrence,
                    "original": original, "revision": 1, "state": "scheduled"}
        self.store.put("reminder", key, reminder)
        return reminder

    def reconcile(self):
        now = self.clock()
        for reminder in self.store.all("reminder"):
            if reminder["state"] != "scheduled":
                continue
            due = datetime.fromisoformat(reminder["due"])
            if due > now:
                continue
            occurrence_id = reminder["id"] + ":" + due.isoformat()
            if not self.store.get("occurrence", occurrence_id):
                occurrence = {"id": occurrence_id, "reminder_id": reminder["id"], "text": reminder["text"],
                              "original_due": due.isoformat(), "alert_at": due.isoformat(), "zone": reminder["zone"],
                              "state": "pending", "acknowledged_at": None, "method": None, "presented_at": None,
                              "audio": "not_attempted", "missed_count": 1}
                self.store.put("occurrence", occurrence_id, occurrence)
            if reminder["recurrence"] == "none":
                reminder["state"] = "completed"
            else:
                days = 1 if reminder["recurrence"] == "daily" else 7
                local = due.astimezone(ZoneInfo(reminder["zone"])).replace(tzinfo=None)
                count = 0
                try:
                    while due <= now:
                        local += timedelta(days=days)
                        due = localize(local, reminder["zone"])
                        count += 1
                    reminder["due"] = due.isoformat()
                    occurrence = self.store.get("occurrence", occurrence_id)
                    occurrence["missed_count"] = count
                    self.store.put("occurrence", occurrence_id, occurrence)
                except ValueError:
                    reminder["state"] = "needs_time_selection"
            # If a crash occurs between occurrence and schedule writes, identity deduplicates on restart.
            self.store.put("reminder", reminder["id"], reminder)
        return [o for o in self.store.all("occurrence") if o["state"] == "pending"
                and datetime.fromisoformat(o["alert_at"]) <= now]

    def occurrence(self, key):
        value = self.store.get("occurrence", key)
        if value is None:
            raise ValueError("Unknown occurrence")
        return value

    def dismiss(self, key, method="button"):
        value = self.occurrence(key)
        if value["state"] == "pending":
            value.update(state="dismissed", acknowledged_at=self.clock().isoformat(), method=method)
            self.store.put("occurrence", key, value)
        return value

    def snooze(self, key, minutes=10):
        value = self.occurrence(key)
        if value["state"] != "pending" or not 1 <= minutes <= 10080:
            raise ValueError("Select a pending reminder and a snooze of 1–10080 minutes")
        value["alert_at"] = (self.clock() + timedelta(minutes=minutes)).isoformat()
        self.store.put("occurrence", key, value)
        return value

    def update(self, key, expected_revision, *, text=None, due=None, cancel=False):
        value = self.store.get("reminder", key)
        if not value or value["revision"] != expected_revision:
            raise ValueError("Reminder changed; reload before editing")
        if due is not None:
            if due.tzinfo is None or due <= self.clock():
                raise ValueError("Choose a future aware time")
            value["due"] = due.astimezone(UTC).isoformat()
            value["local_time"] = due.astimezone(ZoneInfo(value["zone"])).isoformat()
            value["state"] = "scheduled"
        if text is not None:
            if not text.strip():
                raise ValueError("Reminder text cannot be empty")
            value["text"] = text
        if cancel:
            value["state"] = "cancelled"
        value["revision"] += 1
        self.store.put("reminder", key, value)
        return value

    def by_time(self, hour, minute):
        return [o for o in self.reconcile()
                if (datetime.fromisoformat(o["original_due"]).astimezone(ZoneInfo(o["zone"])).hour % 12,
                    datetime.fromisoformat(o["original_due"]).astimezone(ZoneInfo(o["zone"])).minute) == (hour % 12, minute)]
