import sys
from datetime import datetime, timedelta, timezone

import pytest
from babel.core import UnknownLocaleError
from babel.dates import get_timezone

from mkdocs_git_revision_date_localized_plugin.dates import format_custom, get_date_formats


def test_get_dates():
    # Test with default arguments
    expected_output = {
        "date": "January 1, 1970",
        "datetime": "January 1, 1970 00:00:00",
        "datetime-timezone": "January 1, 1970 00:00:00 UTC",
        "iso_date": "1970-01-01",
        "iso_datetime": "1970-01-01 00:00:00",
        "timeago": '<span class="timeago" datetime="1970-01-01T00:00:00+00:00" locale="en"></span>',
        "custom": "01. January 1970",
    }
    assert get_date_formats(0) == expected_output

    # Test with 4-letter locale
    new_expected_output = expected_output.copy()
    new_expected_output["timeago"] = '<span class="timeago" datetime="1970-01-01T00:00:00+00:00" locale="en_US"></span>'
    assert get_date_formats(0, locale="en_US") == new_expected_output

    # Test with different locale
    expected_output = {
        "date": "1 janvier 1970",
        "datetime": "1 janvier 1970 00:00:00",
        "datetime-timezone": "1 janvier 1970 00:00:00 UTC",
        "iso_date": "1970-01-01",
        "iso_datetime": "1970-01-01 00:00:00",
        "timeago": '<span class="timeago" datetime="1970-01-01T00:00:00+00:00" locale="fr"></span>',
        "custom": "01. janvier 1970",
    }
    assert get_date_formats(0, locale="fr") == expected_output

    # Test with pt_BR locale
    expected_output = {
        "date": "1 de janeiro de 1970",
        "datetime": "1 de janeiro de 1970 00:00:00",
        "datetime-timezone": "1 de janeiro de 1970 00:00:00 UTC",
        "iso_date": "1970-01-01",
        "iso_datetime": "1970-01-01 00:00:00",
        "timeago": '<span class="timeago" datetime="1970-01-01T00:00:00+00:00" locale="pt_BR"></span>',
        "custom": "01. janeiro 1970",
    }
    assert get_date_formats(0, locale="pt_BR") == expected_output
    # mkdocs-static-i18n and themes use hyphens, f.e. 'pt-BR'
    assert get_date_formats(0, locale="pt-BR") == expected_output

    # Test with non-existing locale
    with pytest.raises(UnknownLocaleError):
        get_date_formats(0, locale="abcd")

    # Test with custom arguments
    expected_output = {
        "date": "January 1, 1970",
        "datetime": "January 1, 1970 00:00:00",
        "datetime-timezone": "January 1, 1970 00:00:00 UTC",
        "iso_date": "1970-01-01",
        "iso_datetime": "1970-01-01 00:00:00",
        "timeago": '<span class="timeago" datetime="1970-01-01T00:00:00+00:00" locale="en"></span>',
        "custom": "01. Jan 1970",
    }
    assert get_date_formats(0, locale="en", time_zone="UTC", custom_format="%d. %b %Y") == expected_output

    # Test with non-UTC timezone
    expected_output = {
        "date": "January 1, 1970",
        "datetime": "January 1, 1970 02:00:00",
        "datetime-timezone": "January 1, 1970 02:00:00 CET",
        "iso_date": "1970-01-01",
        "iso_datetime": "1970-01-01 02:00:00",
        "timeago": '<span class="timeago" datetime="1970-01-01T02:00:00+01:00" locale="en"></span>',
        "custom": "01. January 1970",
    }
    loc_dt = datetime(1970, 1, 1, 1, 0, 0, tzinfo=get_timezone("Europe/Berlin"))
    unix_timestamp = loc_dt.replace(tzinfo=timezone.utc).timestamp()
    assert get_date_formats(unix_timestamp, time_zone="Europe/Berlin") == expected_output

    # Test with missing arguments
    with pytest.raises(TypeError):
        get_date_formats()  # noqa

    # Test with invalid timezone
    with pytest.raises(LookupError):
        get_date_formats(0, time_zone="Invalid/Timezone")

    # Test with more recent date
    expected_output = {
        "date": "October 15, 2023",
        "datetime": "October 15, 2023 13:32:04",
        "datetime-timezone": "October 15, 2023 13:32:04 CEST",
        "iso_date": "2023-10-15",
        "iso_datetime": "2023-10-15 13:32:04",
        "timeago": '<span class="timeago" datetime="2023-10-15T13:32:04+02:00" locale="en"></span>',
        "custom": "15. October 2023",
    }
    assert get_date_formats(1697369524, time_zone="Europe/Amsterdam") == expected_output

    assert get_date_formats(1582397529) == {
        "date": "February 22, 2020",
        "datetime": "February 22, 2020 18:52:09",
        "datetime-timezone": "February 22, 2020 18:52:09 UTC",
        "iso_date": "2020-02-22",
        "iso_datetime": "2020-02-22 18:52:09",
        "timeago": '<span class="timeago" datetime="2020-02-22T18:52:09+00:00" locale="en"></span>',
        "custom": "22. February 2020",
    }


@pytest.mark.parametrize(
    "custom_format, expected",
    [
        # Formats made up purely of directives keep working as before
        ("%d. %B %Y", "01. January 1970"),
        ("%Y-%m-%d %H:%M", "1970-01-01 00:00"),
        ("%-d/%-m/%Y", "1/1/1970"),
        # Literal text must survive verbatim, instead of having its letters
        # interpreted as Babel pattern characters.
        # See https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/224
        ("Updated on %d %B %Y", "Updated on 01 January 1970"),
        ("Last edited: %B %Y", "Last edited: January 1970"),
        # A literal single quote is the escape character in Babel patterns
        ("It's %B", "It's January"),
        # '%%' is an escaped percent sign
        ("100%% done on %d", "100% done on 01"),
        # Unknown directives are left alone rather than silently mangled
        ("%Q %d", "%Q 01"),
    ],
)
def test_custom_format_keeps_literal_text(custom_format, expected):
    assert get_date_formats(0, custom_format=custom_format)["custom"] == expected


# Directives whose output does not depend on the locale, so they must match strftime exactly
LOCALE_INDEPENDENT_DIRECTIVES = (
    "%d %-d %e %f %H %-H %I %-I %j %-j %m %-m %M %-M %S %-S %y %Y %z %:z %Z %w %u %U %W %V %G"
)


@pytest.mark.parametrize(
    "time_zone", ["UTC", "Europe/Amsterdam", "America/New_York", "Asia/Kolkata", "Africa/Monrovia"]
)
def test_custom_format_matches_strftime(time_zone):
    """Days from 1970 to 2040 at varying times give the same result as strftime."""
    unsupported = set()
    if sys.version_info < (3, 12):
        unsupported |= {"%:z"}
    if sys.platform == "win32":
        unsupported |= {"%-d", "%-H", "%-I", "%-j", "%-m", "%-M", "%-S", "%e"}
    # Leave out what this platform's strftime cannot do, as there is nothing to compare against
    directives = " ".join(d for d in LOCALE_INDEPENDENT_DIRECTIVES.split() if d not in unsupported)

    # Every 3 days and 1 hour covers every weekday, week number and day of the year
    for unix_timestamp in range(0, 2208988800, 3 * 86400 + 3607):
        date = datetime.fromtimestamp(unix_timestamp, tz=timezone.utc).astimezone(get_timezone(time_zone))
        assert format_custom(date, directives) == date.strftime(directives), date


@pytest.mark.parametrize(
    "unix_timestamp, expected",
    [
        # Sunday 4 January 1970, the first Sunday and before the first Monday of the year
        (3 * 86400, "0 7 01 00 01 1970"),
        # Sunday 11 January 1970
        (10 * 86400, "0 7 02 01 02 1970"),
        # Tuesday 14 November 2023
        (1700000000, "2 2 46 46 46 2023"),
        # Friday 1 January 2021, which belongs to ISO week 53 of 2020
        (1609459200, "5 5 00 00 53 2020"),
    ],
)
def test_custom_format_weekday_and_week_numbers(unix_timestamp, expected):
    assert get_date_formats(unix_timestamp, custom_format="%w %u %U %W %V %G")["custom"] == expected


def test_custom_format_space_padded_day():
    assert get_date_formats(0, custom_format="[%e]")["custom"] == "[ 1]"


def test_custom_format_time_zone():
    result = get_date_formats(1700000000, time_zone="Europe/Amsterdam", custom_format="%H:%M %Z %z %:z")["custom"]
    assert result == "23:13 CET +0100 +01:00"


@pytest.mark.parametrize(
    "locale, expected",
    [
        ("en", "Nov 14, 2023, 11:13:20 PM|11/14/23|11:13:20 PM"),
        ("nl", "14 nov 2023, 23:13:20|14-11-2023|23:13:20"),
    ],
)
def test_custom_format_locale_date_and_time(locale, expected):
    """%c, %x and %X use the locale's own date and time formats."""
    result = get_date_formats(1700000000, locale=locale, time_zone="Europe/Amsterdam", custom_format="%c|%x|%X")
    # Newer CLDR data puts a narrow no-break space before AM/PM
    assert result["custom"].replace("\u202f", " ") == expected


def test_custom_format_literal_text_is_not_translated():
    """Literal text is passed through as-is, whatever the locale."""
    assert get_date_formats(0, locale="fr", custom_format="Mise a jour %d %B")["custom"] == "Mise a jour 01 janvier"


@pytest.mark.parametrize(
    "custom_format, expected",
    [
        ("%d%d", "0101"),
        ("%Y%y", "197070"),
        ("%j%-j", "0011"),
        ("%:z%:z", "+00:00+00:00"),
        ("%B%A", "JanuaryThursday"),
    ],
)
def test_custom_format_adjacent_directives(custom_format, expected):
    """Directives without a separator between them are formatted independently."""
    assert get_date_formats(0, custom_format=custom_format)["custom"] == expected


def test_custom_format_utc_offset_with_seconds():
    """Historical offsets can include seconds, such as Monrovia's -00:44:30 until 1972."""
    date = datetime(1970, 1, 1, tzinfo=timezone(-timedelta(minutes=44, seconds=30)))
    assert format_custom(date, "%z %:z") == "-004430 -00:44:30"
