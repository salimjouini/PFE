from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

STORE_ZONE = ZoneInfo("America/Toronto")

def validate_pickup_slot(value: datetime, now: datetime | None = None) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Pickup time needs a timezone.")
    now = now or datetime.now(timezone.utc)
    local = value.astimezone(STORE_ZONE)
    today = now.astimezone(STORE_ZONE).date()
    if local.date() not in (today, today + timedelta(days=1)):
        raise ValueError("Choose Today or Tomorrow for pickup.")
    if value <= now:
        raise ValueError("Choose a pickup window that has not started.")
    if not (8 <= local.hour <= 20 and local.minute == local.second == local.microsecond == 0):
        raise ValueError("Choose an hourly pickup window from 8 AM to 9 PM.")
    return value
