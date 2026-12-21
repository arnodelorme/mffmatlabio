"""Port of mff_encodetime.m: encode MATLAB serial day number to EGI MFF timestamp."""

from __future__ import annotations

from datetime import date
import math

from eeglab_mffio.mff_decodetime import mff_decodetime

# Reproduce MATLAB 5.1 microsecond-in-days constant digit for digit (issue #74).
_MICRO_SEC = 0.000000000011525116860866546630859375000
_YEAR_2000_ORDINAL = date(2000, 1, 1).toordinal()


def _matlab_round(val: float) -> float:
    """Round half away from zero in IEEE-754 float64, matching MATLAB round()."""
    if abs(val) >= 4503599627370496.0:  # 2**52: already an integer in float64
        return val
    return float(math.floor(val + 0.5)) if val >= 0.0 else float(math.ceil(val - 0.5))


def _days_to_ymd(day_int: int) -> tuple[int, int, int]:
    if day_int >= 367:
        dt = date.fromordinal(day_int - 366)
        return dt.year, dt.month, dt.day
    if day_int >= 1:
        dt = date.fromordinal(_YEAR_2000_ORDINAL + (day_int - 1))
        return 0, dt.month, dt.day
    raise ValueError(f"Unsupported MATLAB serial day number: {day_int}")


def _datestr_ms(time_val: float) -> str:
    """Format a MATLAB datenum as 'yyyy-mm-ddTHH:MM:SS.FFF' (datevecmx rounding)."""
    val = float(time_val)
    if not math.isfinite(val):
        raise ValueError(f"Non-finite serial date number: {time_val}")
    day_int = int(math.floor(val))
    frac = val - day_int
    total_ms = int(_matlab_round(86400000.0 * frac))
    if total_ms >= 86400000:
        day_int += total_ms // 86400000
        total_ms %= 86400000
    year, month, day = _days_to_ymd(day_int)
    hour, rem = divmod(total_ms, 3600000)
    minute, rem = divmod(rem, 60000)
    second, millis = divmod(rem, 1000)
    return f"{year % 10000:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:{second:02d}.{millis:03d}"


def mff_encodetime(time_val: float, time_zone: str) -> str:
    """Encode a MATLAB datenum float64 and timezone suffix into an EGI MFF timestamp."""
    if not isinstance(time_val, (int, float)) or isinstance(time_val, bool):
        raise TypeError(f"time_val must be numeric, got {type(time_val).__name__}")
    val = float(time_val)
    tz = "" if time_zone is None else str(time_zone)

    tmp = _datestr_ms(val)
    remain = val - mff_decodetime(tmp + "000")
    if remain < 0.0:
        tmp = _datestr_ms(val - _MICRO_SEC * 1000.0)
        remain = val - mff_decodetime(tmp + "000")
        if remain < 0.0:
            raise ValueError("Negative microseconds")

    us_ten = int(_matlab_round(remain / _MICRO_SEC / 10.0) * 10.0)
    out = f"{tmp}{us_ten:03d}{tz}"
    if out[0] == "0":
        out = "2" + out[1:]
    return out
