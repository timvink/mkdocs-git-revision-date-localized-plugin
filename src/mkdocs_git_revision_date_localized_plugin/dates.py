from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from babel.dates import format_date, format_datetime, format_time, get_timezone

# Dictionary mapping strftime directives to Babel format patterns.
# Directives are matched longest-first, so '%-d' wins over '%d'.
STRFTIME_TO_BABEL = {
    "%a": "EEE",  # Weekday abbreviated
    "%A": "EEEE",  # Weekday full
    "%b": "MMM",  # Month abbreviated
    "%B": "MMMM",  # Month full
    "%d": "dd",  # Day of month zero-padded
    "%-d": "d",  # Day of month
    "%f": "SSSSSS",  # Microsecond
    "%H": "HH",  # Hour 24h zero-padded
    "%-H": "H",  # Hour 24h
    "%I": "hh",  # Hour 12h zero-padded
    "%-I": "h",  # Hour 12h
    "%j": "DDD",  # Day of year zero-padded
    "%-j": "D",  # Day of year
    "%m": "MM",  # Month zero-padded
    "%-m": "M",  # Month
    "%M": "mm",  # Minute zero-padded
    "%-M": "m",  # Minute
    "%p": "a",  # AM/PM
    "%S": "ss",  # Second zero-padded
    "%-S": "s",  # Second
    "%y": "yy",  # Year without century
    "%Y": "yyyy",  # Year with century
    "%z": "Z",  # UTC offset +HHMM
    "%:z": "xxx",  # UTC offset +HH:MM
}

# Directives Babel has no matching pattern for. They are filled in from the date
# itself and passed to Babel as literal text.
STRFTIME_FILLED: dict[str, Callable[[datetime, str], str]] = {
    "%c": lambda d, locale: format_datetime(d, format="medium", locale=locale),  # Locale's date and time
    "%x": lambda d, locale: format_date(d, format="short", locale=locale),  # Locale's date
    "%X": lambda d, locale: format_time(d, format="medium", locale=locale),  # Locale's time
    "%e": lambda d, locale: f"{d.day:2d}",  # Day of month space-padded
    "%w": lambda d, locale: str(d.isoweekday() % 7),  # Weekday, Sunday is 0
    "%u": lambda d, locale: str(d.isoweekday()),  # ISO weekday, Monday is 1
    "%U": lambda d, locale: d.strftime("%U"),  # Week of year, weeks start on Sunday
    "%W": lambda d, locale: d.strftime("%W"),  # Week of year, weeks start on Monday
    "%V": lambda d, locale: f"{d.isocalendar().week:02d}",  # ISO week
    "%G": lambda d, locale: f"{d.isocalendar().year:04d}",  # ISO year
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
        "custom": format_datetime(
            loc_revision_date, format=strftime_to_babel_format(custom_format, loc_revision_date, locale), locale=locale
        ),
    }


def quote_babel_literal(text: str) -> str:
    """
    Quote a run of literal text so Babel does not read it as a format pattern.

    In CLDR patterns every ASCII letter is reserved, so literal text containing
    letters has to be wrapped in single quotes. A literal single quote is
    escaped by doubling it.

    Args:
        text (str): Literal text to include in a Babel pattern.

    Returns:
        str: The text, safe to concatenate into a Babel pattern.
    """
    if not text:
        return ""

    text = text.replace("'", "''")

    # Only letters are reserved, so leave punctuation and whitespace unquoted
    # to keep the generated pattern readable.
    if any(c.isascii() and c.isalpha() for c in text):
        return f"'{text}'"

    return text


def strftime_to_babel_format(fmt: str, date: datetime, locale: str = "en") -> str:
    """
    Convert strftime format string to Babel format pattern.

    Literal text between directives is quoted, so a format like
    ``"Updated on %d %B"`` keeps the words "Updated on" intact instead of
    having their letters interpreted as Babel pattern characters.

    Args:
        fmt (str): strftime format string
        date (datetime): date to fill in the directives listed in STRFTIME_FILLED
        locale (str): locale for the filled-in directives that depend on it

    Returns:
        str: Babel format pattern
    """
    result = []
    literal: list[str] = []

    def flush_literal() -> None:
        result.append(quote_babel_literal("".join(literal)))
        literal.clear()

    i = 0
    while i < len(fmt):
        if fmt[i] != "%":
            literal.append(fmt[i])
            i += 1
            continue

        # '%%' is an escaped percent sign, which is literal text
        if fmt[i : i + 2] == "%%":
            literal.append("%")
            i += 2
            continue

        # Match the longest directive first, so '%-d' is not read as '%' + '-d'
        for length in (3, 2):
            directive = fmt[i : i + length]
            if directive in STRFTIME_FILLED:
                literal.append(STRFTIME_FILLED[directive](date, locale))
                i += length
                break
            if directive in STRFTIME_TO_BABEL:
                flush_literal()
                result.append(STRFTIME_TO_BABEL[directive])
                i += length
                break
        else:
            # Unknown directive: keep it as literal text rather than letting
            # Babel interpret the character as a pattern of its own.
            literal.append(fmt[i])
            i += 1

    flush_literal()
    return "".join(result)
