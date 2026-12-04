from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from babel.dates import format_date, format_datetime, format_time, get_timezone


def _babel(pattern: str) -> Callable[[datetime, str], str]:
    """Format a single field with a Babel pattern, so it follows the locale."""
    return lambda d, locale: format_datetime(d, format=pattern, locale=locale)


def _utc_offset_with_colons(d: datetime, locale: str) -> str:
    """Format the UTC offset as +HH:MM, or +HH:MM:SS when it has seconds."""
    offset = d.strftime("%z")  # +HHMM, +HHMMSS or +HHMMSS.ffffff
    return ":".join(filter(None, [offset[:3], offset[3:5], offset[5:7]])) + offset[7:]


# Each strftime directive and how to format it. Locale-dependent directives use Babel,
# the others are computed directly so they match strftime on every platform.
# Directives are matched longest-first, so '%-d' wins over '%d'.
DIRECTIVES: dict[str, Callable[[datetime, str], str]] = {
    "%a": _babel("EEE"),  # Weekday abbreviated
    "%A": _babel("EEEE"),  # Weekday full
    "%b": _babel("MMM"),  # Month abbreviated
    "%B": _babel("MMMM"),  # Month full
    "%p": _babel("a"),  # AM/PM
    "%c": lambda d, locale: format_datetime(d, format="medium", locale=locale),  # Locale's date and time
    "%x": lambda d, locale: format_date(d, format="short", locale=locale),  # Locale's date
    "%X": lambda d, locale: format_time(d, format="medium", locale=locale),  # Locale's time
    "%d": lambda d, locale: f"{d.day:02d}",  # Day of month zero-padded
    "%-d": lambda d, locale: str(d.day),  # Day of month
    "%e": lambda d, locale: f"{d.day:2d}",  # Day of month space-padded
    "%f": lambda d, locale: f"{d.microsecond:06d}",  # Microsecond
    "%H": lambda d, locale: f"{d.hour:02d}",  # Hour 24h zero-padded
    "%-H": lambda d, locale: str(d.hour),  # Hour 24h
    "%I": lambda d, locale: f"{(d.hour - 1) % 12 + 1:02d}",  # Hour 12h zero-padded
    "%-I": lambda d, locale: str((d.hour - 1) % 12 + 1),  # Hour 12h
    "%j": lambda d, locale: f"{d.timetuple().tm_yday:03d}",  # Day of year zero-padded
    "%-j": lambda d, locale: str(d.timetuple().tm_yday),  # Day of year
    "%m": lambda d, locale: f"{d.month:02d}",  # Month zero-padded
    "%-m": lambda d, locale: str(d.month),  # Month
    "%M": lambda d, locale: f"{d.minute:02d}",  # Minute zero-padded
    "%-M": lambda d, locale: str(d.minute),  # Minute
    "%S": lambda d, locale: f"{d.second:02d}",  # Second zero-padded
    "%-S": lambda d, locale: str(d.second),  # Second
    "%y": lambda d, locale: f"{d.year % 100:02d}",  # Year without century
    "%Y": lambda d, locale: f"{d.year:04d}",  # Year with century
    "%w": lambda d, locale: str(d.isoweekday() % 7),  # Weekday, Sunday is 0
    "%u": lambda d, locale: str(d.isoweekday()),  # ISO weekday, Monday is 1
    "%U": lambda d, locale: d.strftime("%U"),  # Week of year, weeks start on Sunday
    "%W": lambda d, locale: d.strftime("%W"),  # Week of year, weeks start on Monday
    "%V": lambda d, locale: f"{d.isocalendar().week:02d}",  # ISO week
    "%G": lambda d, locale: f"{d.isocalendar().year:04d}",  # ISO year
    "%z": lambda d, locale: d.strftime("%z"),  # UTC offset +HHMM
    "%:z": _utc_offset_with_colons,  # UTC offset +HH:MM
    "%Z": lambda d, locale: d.tzname() or "",  # Timezone name
}


def get_date_formats(
    unix_timestamp: float, locale: str = "en", time_zone: str = "UTC", custom_format: str = "%d. %B %Y"
) -> dict[str, Any]:
    """
    Calculate different date formats / types.

    Args:
        unix_timestamp (float): A timestamp in seconds since 1970. Assumes UTC.
        locale (str): Locale code of language to use. Defaults to 'en'.
        time_zone (str): Timezone database name (https://en.wikipedia.org/wiki/List_of_tz_database_time_zones).
        custom_format (str): strftime format specifier for the 'custom' type

    Returns:
        dict: Different date formats.
    """
    assert time_zone is not None
    assert locale is not None

    # Normalize locale for Babel: convert hyphens to underscores (e.g., pt-BR -> pt_BR)
    # This is needed for compatibility with mkdocs-static-i18n and other plugins
    # that may use hyphenated locale codes, while Babel expects underscores
    if locale:
        locale = str(locale).replace("-", "_")

    utc_revision_date = datetime.fromtimestamp(int(unix_timestamp), tz=timezone.utc)
    loc_revision_date = utc_revision_date.replace(tzinfo=get_timezone("UTC")).astimezone(get_timezone(time_zone))

    return {
        "date": format_date(loc_revision_date, format="long", locale=locale),
        "datetime": " ".join(
            [
                format_date(loc_revision_date, format="long", locale=locale),
                loc_revision_date.strftime("%H:%M:%S"),
            ]
        ),
        "datetime-timezone": " ".join(
            [
                format_date(loc_revision_date, format="long", locale=locale),
                loc_revision_date.strftime("%H:%M:%S %Z"),
            ]
        ),
        "iso_date": loc_revision_date.strftime("%Y-%m-%d"),
        "iso_datetime": loc_revision_date.strftime("%Y-%m-%d %H:%M:%S"),
        "timeago": f'<span class="timeago" datetime="{loc_revision_date.isoformat()}" locale="{locale}"></span>',
        "custom": format_custom(loc_revision_date, custom_format, locale),
    }


def format_custom(date: datetime, fmt: str, locale: str = "en") -> str:
    """
    Format a date with a strftime format string, translating names using the locale.

    Each directive is formatted on its own and any other text is kept as-is.

    Args:
        date (datetime): date to format
        fmt (str): strftime format string
        locale (str): locale for the directives that depend on it

    Returns:
        str: the formatted date
    """
    result = []
    i = 0
    while i < len(fmt):
        # '%%' is an escaped percent sign
        if fmt[i : i + 2] == "%%":
            result.append("%")
            i += 2
            continue

        # Match the longest directive first, so '%-d' is not read as '%' + '-d'
        for length in (3, 2):
            directive = fmt[i : i + length]
            if fmt[i] == "%" and directive in DIRECTIVES:
                result.append(DIRECTIVES[directive](date, locale))
                i += length
                break
        else:
            # Literal text, or an unknown directive which is kept as-is
            result.append(fmt[i])
            i += 1

    return "".join(result)
