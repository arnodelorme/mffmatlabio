"""Python port of private/eeg_compare.m for EEGPrep dataset dictionaries.

Matches the exact comparison rules, tolerances, and output lines of
``private/eeg_compare.m`` in ``mffmatlabio`` (MATLAB ``isequal`` semantics:
``NaN != NaN``, numeric class ignored, empty shapes preserved).
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Difference:
    """One difference reported by ``eeg_compare``."""

    message: str
    detail: str = ""

    def __str__(self) -> str:
        return self.message


@dataclass(frozen=True)
class CompareLine:
    """One printed line of ``private/eeg_compare.m`` (difference or OK status)."""

    text: str
    is_difference: bool
    detail: str = ""


def eeg_compare(eeg1: dict[str, Any], eeg2: dict[str, Any]) -> list[Difference]:
    """Compare two EEGPrep dataset dictionaries and return all differences."""
    return [
        Difference(message=line.text, detail=line.detail)
        for line in _compare_all(eeg1, eeg2)
        if line.is_difference
    ]


def eeg_compare_lines(
    eeg1: dict[str, Any],
    eeg2: dict[str, Any],
    *,
    include_ok: bool = True,
) -> list[str]:
    """Return the exact lines printed by ``private/eeg_compare.m``."""
    lines = _compare_all(eeg1, eeg2)
    if include_ok:
        return [line.text for line in lines]
    return [line.text for line in lines if line.is_difference]


def parse_matlab_compare_output(
    txt: str,
    *,
    include_ok: bool = True,
    info_note: str | None = None,
) -> list[str]:
    """Clean ``evalc('eeg_compare(EEG, EEG2);')`` or diary output to canonical lines.

    Strips MATLAB warning blocks (``Warning: ...`` / ``[Warning: ...]``),
    `` ******** (see plot)``, blank lines, and optional ``info`` note lines.
    """
    ok_lines = {
        "All channel coordinates are OK",
        "All channel labels are OK",
        "All events OK (empty)",
        "All other events OK (unless warning above)",
        "All epoch and all epoch fields are OK",
    }
    cleaned: list[str] = []
    in_bracket_warning = False
    for raw_line in txt.splitlines():
        line = raw_line
        if "\x08" in line:
            # MATLAB diary/evalc wraps warnings in [\bWarning: ...]\b
            if "[\x08Warning:" in line:
                in_bracket_warning = True
            if "]\x08" in line:
                in_bracket_warning = False
                continue
            if in_bracket_warning:
                continue
            line = line.replace("\x08", "")
        stripped = line.strip()
        if not stripped:
            continue
        if stripped == "******** (see plot)":
            continue
        if stripped.startswith("Warning:") or stripped.startswith("> In "):
            continue
        if info_note and stripped == info_note.strip():
            continue
        if not include_ok and stripped in ok_lines:
            continue
        cleaned.append(stripped)
    return cleaned


def matlab_isequal(a: Any, b: Any) -> bool:
    """Compare two values with MATLAB ``isequal`` semantics (not ``isequaln``).

    - ``NaN`` is never equal to ``NaN``.
    - Numeric dtypes are ignored (float32, float64, int, bool compare by value).
    - Shapes count, including empty shapes such as ``(0, 0)`` vs ``(1, 0)``.
    - Empty string ``""`` has MATLAB shape ``(0, 0)``, matching ``0x0`` numeric ``[]``.
    - Structs (``dict``) ignore key order and require identical key sets.
    """
    if a is None or b is None:
        return a is None and b is None

    # Dicts (MATLAB 1x1 structs)
    if isinstance(a, dict) or isinstance(b, dict):
        if not (isinstance(a, dict) and isinstance(b, dict)):
            return False
        if set(a.keys()) != set(b.keys()):
            return False
        return all(matlab_isequal(a[k], b[k]) for k in a)

    # Strings (MATLAB char row vectors)
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, str) and _is_numeric_or_array(b):
        return _compare_str_and_array(a, b)
    if isinstance(b, str) and _is_numeric_or_array(a):
        return _compare_str_and_array(b, a)
    if isinstance(a, str) or isinstance(b, str):
        return False

    # Lists / tuples / object arrays (MATLAB struct arrays or cell arrays)
    if _is_sequence_container(a) or _is_sequence_container(b):
        if not (_is_sequence_container(a) and _is_sequence_container(b)):
            return False
        shape_a, items_a = _container_shape_and_items(a)
        shape_b, items_b = _container_shape_and_items(b)
        if shape_a != shape_b:
            return False
        return all(matlab_isequal(x, y) for x, y in zip(items_a, items_b))

    # Numeric scalars and numpy numeric/bool arrays
    if _is_numeric_or_array(a) and _is_numeric_or_array(b):
        arr_a, shape_a = _numeric_array_and_shape(a)
        arr_b, shape_b = _numeric_array_and_shape(b)
        if shape_a != shape_b:
            return False
        if arr_a.size == 0:
            return True
        if _has_nan(arr_a) or _has_nan(arr_b):
            return False
        return bool(np.array_equal(arr_a, arr_b))

    return bool(a == b)


def _is_numeric_scalar(value: Any) -> bool:
    return isinstance(value, (int, float, complex, bool, np.number, np.bool_))


def _is_numeric_or_array(value: Any) -> bool:
    if _is_numeric_scalar(value):
        return True
    if isinstance(value, np.ndarray) and value.dtype != object and value.dtype.kind not in "SU":
        return True
    return False


def _is_sequence_container(value: Any) -> bool:
    if isinstance(value, (list, tuple)):
        return True
    if isinstance(value, np.ndarray) and (value.dtype == object or value.dtype.kind in "SU"):
        return True
    return False


def _container_shape_and_items(value: Any) -> tuple[tuple[int, ...], list[Any]]:
    if isinstance(value, (list, tuple)):
        return ((len(value),), list(value))
    arr = np.asarray(value)
    if arr.ndim == 1:
        return ((arr.shape[0],), list(arr))
    if arr.size == 0:
        return (arr.shape, [])
    if arr.ndim == 2 and (arr.shape[0] == 1 or arr.shape[1] == 1):
        # 1xN or Nx1 vector container: preserve 2D shape when explicit, match 1D only if 1xN?
        # Keep exact 2D shape so (1, 0) != (0, 1) and (1, 3) != (3, 1).
        return (arr.shape, list(arr.reshape(-1, order="F")))
    return (arr.shape, list(arr.reshape(-1, order="F")))


def _numeric_array_and_shape(value: Any) -> tuple[np.ndarray, tuple[int, ...]]:
    if _is_numeric_scalar(value):
        arr = np.asarray(value)
        return (arr.reshape(1, 1), (1, 1))
    arr = np.asarray(value)
    if arr.ndim == 0:
        return (arr.reshape(1, 1), (1, 1))
    if arr.size == 1 and arr.ndim in (1, 2):
        return (arr.reshape(1, 1), (1, 1))
    return (arr, arr.shape)


def _compare_str_and_array(text: str, other: Any) -> bool:
    arr, shape = _numeric_array_and_shape(other)
    if text == "":
        return arr.size == 0 and shape == (0, 0)
    codepoints = np.array([ord(ch) for ch in text], dtype=np.int64)
    if arr.size != len(codepoints):
        return False
    if shape not in {(len(codepoints),), (1, len(codepoints)), (1, 1) if len(codepoints) == 1 else ()}:
        return False
    if _has_nan(arr):
        return False
    return bool(np.array_equal(codepoints, arr.reshape(-1)))


def _has_nan(arr: np.ndarray) -> bool:
    if arr.dtype.kind in "fc":
        return bool(np.isnan(arr).any())
    return False


def _compare_all(eeg1: dict[str, Any], eeg2: dict[str, Any]) -> list[CompareLine]:
    lines: list[CompareLine] = []

    # 1. Top-level fields in dataset 1 order
    for field in eeg1.keys():
        if field not in eeg2:
            lines.append(
                CompareLine(
                    text=f"Field {field} missing in second dataset",
                    is_difference=True,
                )
            )
        else:
            v1 = eeg1[field]
            v2 = eeg2[field]
            if not matlab_isequal(v1, v2):
                lines.append(
                    CompareLine(
                        text=f"Field {field} differs",
                        is_difference=True,
                        detail=_field_diff_detail(field, v1, v2),
                    )
                )

    # 2. xmin and xmax differences
    xmin1, xmin2 = eeg1.get("xmin"), eeg2.get("xmin")
    if not matlab_isequal(xmin1, xmin2):
        diff_xmin = _to_float(xmin1) - _to_float(xmin2)
        lines.append(
            CompareLine(
                text=f"Difference between xmin is {_matlab_fixed(diff_xmin, 6)} sec",
                is_difference=True,
            )
        )

    xmax1, xmax2 = eeg1.get("xmax"), eeg2.get("xmax")
    if not matlab_isequal(xmax1, xmax2):
        diff_xmax = _to_float(xmax1) - _to_float(xmax2)
        lines.append(
            CompareLine(
                text=f"Difference between xmax is {_matlab_fixed(diff_xmax, 6)} sec",
                is_difference=True,
            )
        )

    # 3. Channel locations
    # Note: private/eeg_compare.m passes EEG.chaninfo (first dataset) to BOTH
    # eeg_checkchanlocs calls. Keep that exact behavior for parity.
    chaninfo1 = eeg1.get("chaninfo")
    chanlocs1 = _checkchanlocs_for_compare(eeg1.get("chanlocs"), chaninfo1)
    chanlocs2 = _checkchanlocs_for_compare(eeg2.get("chanlocs"), chaninfo1)
    if len(chanlocs1) == len(chanlocs2):
        differ = 0
        differ_label = 0
        label_examples: list[str] = []
        max_coord_diff = 0.0
        for idx, (c1, c2) in enumerate(zip(chanlocs1, chanlocs2), start=1):
            xyz1 = _xyz_vector(c1)
            xyz2 = _xyz_vector(c2)
            if len(xyz1) != len(xyz2):
                differ += 1
            elif xyz1:
                coord_diff = sum(abs(a - b) for a, b in zip(xyz1, xyz2))
                if not math.isnan(coord_diff):
                    max_coord_diff = max(max_coord_diff, coord_diff)
                if coord_diff > 1e-12:
                    differ += 1
            if not matlab_isequal(c1.get("labels", ""), c2.get("labels", "")):
                differ_label += 1
                if len(label_examples) < 5:
                    label_examples.append(f"ch {idx}: {c1.get('labels')!r} vs {c2.get('labels')!r}")

        if differ:
            lines.append(
                CompareLine(
                    text=f"{differ} channel coordinates differ",
                    is_difference=True,
                    detail=f"max L1 XYZ diff={max_coord_diff:.3e}",
                )
            )
        else:
            lines.append(CompareLine(text="All channel coordinates are OK", is_difference=False))

        if differ_label:
            lines.append(
                CompareLine(
                    text=f"{differ_label} channel label(s) differ",
                    is_difference=True,
                    detail=", ".join(label_examples),
                )
            )
        else:
            lines.append(CompareLine(text="All channel labels are OK", is_difference=False))
    else:
        lines.append(
            CompareLine(
                text="Different numbers of channels",
                is_difference=True,
                detail=f"{len(chanlocs1)} vs {len(chanlocs2)} (including nodatchans)",
            )
        )

    # 4. Events
    ev1 = _as_struct_list(eeg1.get("event"))
    ev2 = _as_struct_list(eeg2.get("event"))
    if len(ev1) != len(ev2):
        lines.append(
            CompareLine(
                text="Different numbers of events",
                is_difference=True,
                detail=f"{len(ev1)} vs {len(ev2)}",
            )
        )
    elif len(ev1) == 0:
        lines.append(CompareLine(text="All events OK (empty)", is_difference=False))
    else:
        fields1 = list(ev1[0].keys())
        fields2 = list(ev2[0].keys())
        if sorted(fields1) != sorted(fields2):
            only1 = sorted(set(fields1) - set(fields2))
            only2 = sorted(set(fields2) - set(fields1))
            lines.append(
                CompareLine(
                    text="Not the same number of event fields",
                    is_difference=True,
                    detail=f"only in 1: {only1}, only in 2: {only2}",
                )
            )

        fields2_set = set(fields2)
        for fld in fields1:
            if fld not in fields2_set:
                continue
            if fld.lower() == "latency":
                diffs = [_to_float(e1.get(fld)) - _to_float(e2.get(fld)) for e1, e2 in zip(ev1, ev2)]
                nonzero = [abs(d) for d in diffs if d != 0]
                if nonzero:
                    pct = len(nonzero) / len(diffs) * 100.0
                    mean_abs = sum(nonzero) / len(nonzero)
                    lines.append(
                        CompareLine(
                            text=(
                                f"Event latency ({_matlab_fixed(pct, 1)} %) are not OK "
                                f"(abs diff of these is {_matlab_fixed(mean_abs, 4)} samples)"
                            ),
                            is_difference=True,
                            detail=f"{len(nonzero)}/{len(diffs)} events differ, max_abs={max(nonzero):.6g}",
                        )
                    )
            else:
                bad_indices = [
                    idx
                    for idx, (e1, e2) in enumerate(zip(ev1, ev2))
                    if not matlab_isequal(e1.get(fld), e2.get(fld))
                ]
                if bad_indices:
                    pct = len(bad_indices) / len(ev1) * 100.0
                    first_idx = bad_indices[0]
                    lines.append(
                        CompareLine(
                            text=f'Event fields "{fld}" are NOT OK ({_matlab_fixed(pct, 1)} % of them)',
                            is_difference=True,
                            detail=(
                                f"first mismatch at event {first_idx + 1}: "
                                f"{ev1[first_idx].get(fld)!r} vs {ev2[first_idx].get(fld)!r}"
                            ),
                        )
                    )

        lines.append(
            CompareLine(
                text="All other events OK (unless warning above)",
                is_difference=False,
            )
        )

    # 5. Epochs
    ep1 = _as_struct_list(eeg1.get("epoch"))
    ep2 = _as_struct_list(eeg2.get("epoch"))
    if len(ep1) == len(ep2):
        if len(ep1) > 0:
            fields1 = list(ep1[0].keys())
            fields2 = list(ep2[0].keys())
            all_fields_ok = True
            if sorted(fields1) != sorted(fields2):
                # Exact wording from private/eeg_compare.m line 103.
                lines.append(
                    CompareLine(
                        text="Not the same number of event fields",
                        is_difference=True,
                        detail=f"epoch fields: {sorted(fields1)} vs {sorted(fields2)}",
                    )
                )
                all_fields_ok = False
            else:
                for fld in fields1:
                    bad_count = sum(
                        1 for x1, x2 in zip(ep1, ep2) if not matlab_isequal(x1.get(fld), x2.get(fld))
                    )
                    if bad_count > 0:
                        pct = bad_count / len(ep1) * 100.0
                        lines.append(
                            CompareLine(
                                text=f'Epoch fields "{fld}" are NOT OK ({_matlab_fixed(pct, 1)} % of them)',
                                is_difference=True,
                                detail=f"{bad_count}/{len(ep1)} epochs differ",
                            )
                        )
                        all_fields_ok = False
            if all_fields_ok:
                lines.append(
                    CompareLine(
                        text="All epoch and all epoch fields are OK",
                        is_difference=False,
                    )
                )
    elif len(ep1) > 0:
        # private/eeg_compare.m line 121: `elseif ~isempty(EEG.epoch)`
        lines.append(
            CompareLine(
                text="Different numbers of epochs",
                is_difference=True,
                detail=f"{len(ep1)} vs {len(ep2)}",
            )
        )

    return lines


def _as_struct_list(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, np.ndarray):
        if value.size == 0:
            return []
        return [item for item in value.reshape(-1, order="F") if isinstance(item, dict)]
    return []


def _checkchanlocs_for_compare(
    chans: Any,
    chaninfo: Any,
) -> list[dict[str, Any]]:
    """Port of ``[~, ~, chanedit] = eeg_checkchanlocs(chans, chaninfo)`` in ``private/``.

    Fuses ``chaninfo['nodatchans']`` at the end of ``chans``, fills empty labels
    with ``E<index>``, and populates missing Cartesian coordinates via
    ``convertlocs(..., 'auto')`` when polar or spherical coordinates exist,
    without rotating nose direction or stripping ``EEG`` prefixes from labels.
    """
    chan_list = [deepcopy(ch) for ch in _as_struct_list(chans)]
    has_datachan = bool(chan_list) and "datachan" in chan_list[0]

    if not has_datachan and isinstance(chaninfo, dict):
        nodat = _as_struct_list(chaninfo.get("nodatchans"))
        for item in nodat:
            copied = deepcopy(item)
            copied["datachan"] = 0
            chan_list.append(copied)

    if not chan_list:
        return []

    num_fields = ("theta", "radius", "X", "Y", "Z", "sph_theta", "sph_phi", "sph_radius", "urchan")
    str_fields = ("labels", "type", "ref")

    for idx, ch in enumerate(chan_list, start=1):
        ch.pop("plotrad", None)
        ch.pop("shrink", None)
        ch.pop("sph_phi_besa", None)
        ch.pop("sph_theta_besa", None)

        for nf in num_fields:
            ch[nf] = _chan_numeric(ch.get(nf))
        for sf in str_fields:
            ch[sf] = _chan_text(ch.get(sf), prefix="E" if sf == "labels" else "")
        if ch["labels"] == "":
            ch["labels"] = f"E{idx}"

    any_missing = any(
        ch["X"] is None or ch["theta"] is None or ch["sph_theta"] is None for ch in chan_list
    )
    any_present = any(
        ch["X"] is not None or ch["theta"] is not None or ch["sph_theta"] is not None for ch in chan_list
    )
    if any_missing and any_present:
        need_xyz = any(
            ch["X"] is None and (ch["theta"] is not None or ch["sph_theta"] is not None)
            for ch in chan_list
        )
        if need_xyz:
            from eegprep.functions.sigprocfunc.convertlocs import convertlocs

            converted: list[dict[str, Any]] = []
            for ch in chan_list:
                try:
                    converted.append(convertlocs(ch, "auto"))
                except Exception:
                    converted.append(ch)
            for ch in converted:
                for nf in ("X", "Y", "Z"):
                    ch[nf] = _chan_numeric(ch.get(nf))
            chan_list = converted

    return chan_list


def _chan_numeric(value: Any) -> float | None:
    if value is None or isinstance(value, (bool, str)):
        return None
    if isinstance(value, (list, tuple, np.ndarray)):
        arr = np.asarray(value)
        if arr.size == 0 or arr.dtype.kind not in "iuf":
            return None
        if arr.size == 1:
            return float(arr.reshape(-1)[0])
        return None
    if isinstance(value, (int, float, np.number)):
        return float(value)
    return None


def _chan_text(value: Any, *, prefix: str = "") -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, np.ndarray):
        if value.size == 0:
            return ""
        if value.size == 1:
            item = value.reshape(-1)[0]
            if isinstance(item, str):
                return item
            value = item
        else:
            return ""
    if isinstance(value, (int, float, np.number)) and not isinstance(value, bool):
        if isinstance(value, (float, np.floating)) and value.is_integer():
            return f"{prefix}{int(value)}"
        return f"{prefix}{value:g}"
    return ""


def _xyz_vector(ch: dict[str, Any]) -> list[float]:
    out: list[float] = []
    for axis in ("X", "Y", "Z"):
        val = ch.get(axis)
        if val is not None:
            out.append(float(val))
    return out


def _to_float(value: Any) -> float:
    if value is None:
        return float("nan")
    if isinstance(value, np.ndarray):
        if value.size == 0:
            return float("nan")
        return float(value.reshape(-1)[0])
    return float(value)


def _matlab_fixed(value: float, decimals: int) -> str:
    """Format a float like MATLAB ``%1.<decimals>f`` (half away from zero)."""
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "-Inf" if value < 0 else "Inf"
    quant = Decimal("1").scaleb(-decimals)
    try:
        rounded = Decimal(f"{value:.15g}").quantize(quant, rounding=ROUND_HALF_UP)
        # Avoid "-0.000000" when rounded value is zero and positive/negative tiny
        if rounded == 0 and not math.copysign(1.0, value) < 0:
            rounded = Decimal(0).quantize(quant)
        return f"{rounded:f}"
    except InvalidOperation:
        return f"{value:.{decimals}f}"


def _field_diff_detail(field: str, v1: Any, v2: Any) -> str:
    if isinstance(v1, dict) and isinstance(v2, dict):
        only1 = sorted(set(v1) - set(v2))
        only2 = sorted(set(v2) - set(v1))
        changed = sorted(k for k in (set(v1) & set(v2)) if not matlab_isequal(v1[k], v2[k]))
        parts = []
        if changed:
            parts.append(f"differing keys: {', '.join(changed)}")
        if only1:
            parts.append(f"only in 1: {', '.join(only1)}")
        if only2:
            parts.append(f"only in 2: {', '.join(only2)}")
        return "; ".join(parts)
    if _is_numeric_or_array(v1) and _is_numeric_or_array(v2):
        a1, s1 = _numeric_array_and_shape(v1)
        a2, s2 = _numeric_array_and_shape(v2)
        if s1 != s2:
            return f"shape {s1} vs {s2}"
        if a1.size > 0:
            with np.errstate(invalid="ignore"):
                max_abs = float(np.nanmax(np.abs(a1.astype(np.float64) - a2.astype(np.float64))))
            return f"max_abs={max_abs:.6g}"
    if isinstance(v1, str) and isinstance(v2, str):
        return f"{v1!r} vs {v2!r}"
    return ""
