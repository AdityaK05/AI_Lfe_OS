from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.errors import AppError


def utcnow() -> datetime:
    """Naive UTC, matching how timestamps are stored."""
    return datetime.now(UTC).replace(tzinfo=None)


def iso_z(value: datetime) -> str:
    if value.tzinfo is not None:
        value = value.astimezone(UTC).replace(tzinfo=None)
    return value.isoformat() + 'Z'


def parse_tz(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise AppError(422, 'tz must be a valid IANA time zone name') from None


def local_date(value: datetime, zone: ZoneInfo) -> date:
    return value.replace(tzinfo=UTC).astimezone(zone).date()


def day_bounds(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """Naive UTC [start, end) of a local calendar day."""

    def to_utc(d: date) -> datetime:
        return datetime.combine(d, time.min, tzinfo=zone).astimezone(UTC).replace(tzinfo=None)

    return to_utc(day), to_utc(day + timedelta(days=1))
