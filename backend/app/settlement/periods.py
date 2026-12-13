from datetime import date, datetime, timedelta, timezone


def date_range(today, period):
    monday = today - timedelta(days=today.weekday())
    return {
        "yesterday": (today - timedelta(days=1), today),
        "today": (today, today + timedelta(days=1)),
        "week": (monday, today + timedelta(days=1)),
        "last_week": (monday - timedelta(days=7), monday),
        "month": (today.replace(day=1), today + timedelta(days=1)),
        "all": (date.min, date.max),
    }[period]


def local_date(iso, zone):
    recorded = datetime.fromisoformat(iso)
    return (recorded if recorded.tzinfo else recorded.replace(tzinfo=timezone.utc)).astimezone(zone).date()


def event_date(event, events_by_id, zone):
    while event.get("replaces") in events_by_id:
        event = events_by_id[event["replaces"]]
    return local_date(event["created_at"], zone)
