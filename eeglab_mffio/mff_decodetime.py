"""Port of mff_decodetime.m: decode EGI MFF timestamp to MATLAB serial day number."""

from __future__ import annotations

from datetime import date

# Reproduce MATLAB 5.1 microsecond-in-days constant digit for digit (issue #74).
_MICRO_SEC = 0.0000000000115251168608665466308593750000000
_UNIX_EPOCH_DATENUM = 719529
_MS_PER_DAY = 86400000.0
_YEAR_2000_ORDINAL = date(2000, 1, 1).toordinal()


def _matlab_day_number(year: int, month: int, day: int) -> int:
    """Return MATLAB integer datenum where 0000-01-01 is 1 (year 0000 is leap)."""
    if year >= 1:
        return date(year, month, day).toordinal() + 366
    if year == 0:
        return date(2000, month, day).toordinal() - _YEAR_2000_ORDINAL + 1
    raise ValueError(f"Unsupported year in MFF timestamp: {year}")


def mff_decodetime(time_val: str, full_res_flag: int | bool = 0) -> float:
    """Decode an EGI MFF ISO-8601 timestamp string into a MATLAB datenum float64."""
    text = str(time_val)
    if not full_res_flag:
        text = "0" + text[1:]

    year = int(text[0:4])
    month = int(text[5:7])
    day = int(text[8:10])
    hour = int(text[11:13])
    minute = int(text[14:16])
    second = int(text[17:19])
    millis = int(text[20:23])
    micros = float(text[23:26])

    day_int = _matlab_day_number(year, month, day)
    ms_in_day = hour * 3600000 + minute * 60000 + second * 1000 + millis
    # Match MATLAB dtstr2dtnummx ICU UDate (ms since 1970-01-01) -> datenum conversion (#74).
    udate_ms = (day_int - _UNIX_EPOCH_DATENUM) * _MS_PER_DAY + ms_in_day
    base_datenum = udate_ms / _MS_PER_DAY + float(_UNIX_EPOCH_DATENUM)
    return float(base_datenum + micros * _MICRO_SEC)
