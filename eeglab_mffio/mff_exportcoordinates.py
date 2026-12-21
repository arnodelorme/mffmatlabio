"""Port of mff_exportcoordinates.m: write MFF coordinates.xml."""

from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
from typing import Any

from eegprep.functions.adminfunc.eeg_checkchanlocs import eeg_checkchanlocs
import numpy as np

from eeglab_mffio._xml import serialize_java_xml
from eeglab_mffio.mff_encodetime import _matlab_round, mff_encodetime
from eeglab_mffio.mff_exportsubject import _as_str, _as_struct_list
from eeglab_mffio.mff_import import _is_scalar_num, _rotate_nosedir_to_plus_x


def _format_java_float(val: float) -> str:
    """Format a 32-bit float identically to Java ``Float.toString((float) val)``."""
    f32 = np.float32(val)
    if np.isnan(f32):
        return "NaN"
    if f32 == 0.0:
        # Preserve -0.0 vs 0.0 sign bit as Java Float.toString does.
        return "-0.0" if np.copysign(1.0, f32) < 0 else "0.0"
    text = str(f32).replace("e", "E")
    # Java uses E-4 for |x| < 1e-3, while Python/NumPy switches at < 1e-4!
    # Check 1e-4 <= |f32| < 1e-3:
    abs_f = abs(float(f32))
    if 1e-4 <= abs_f < 1e-3 and "E" not in text:
        # Format in scientific notation with minimal round-trip digits for float32.
        sign = "-" if float(f32) < 0 else ""
        # Shift by 10^4 (exact power of 10 in decimal) and strip trailing zeros.
        digits = text.lstrip("-").split(".")[1]  # starts with '000...'
        nz = digits.lstrip("0")
        exp = -(len(digits) - len(nz) + 1)
        mant = nz[0] + "." + (nz[1:] if len(nz) > 1 else "0")
        return f"{sign}{mant}E{exp}"
    if "." not in text and "E" not in text:
        text += ".0"
    return text


def mff_exportcoordinates(eeg: dict[str, Any], mff_file: str | os.PathLike[str]) -> None:
    """Write ``coordinates.xml`` matching ``mff_exportcoordinates.m``."""
    eeg_work = deepcopy(eeg)
    chanlocs_in = _as_struct_list(eeg_work.get("chanlocs"))

    # Rotate back (-Y -> +X, 90 degrees, matching pop_chanedit(..., 'nosedir', '-Y'))
    if len(chanlocs_in) == np.asarray(eeg_work["data"]).shape[0] and chanlocs_in:
        if not isinstance(eeg_work.get("chaninfo"), dict):
            eeg_work["chaninfo"] = {}
        eeg_work["chaninfo"]["nosedir"] = "-Y"
        eeg_work = _rotate_nosedir_to_plus_x(eeg_work)

    # Remove PNS channels
    chanlocs_no_pns = [
        ch
        for ch in _as_struct_list(eeg_work.get("chanlocs"))
        if _as_str(ch.get("type", "")).lower() != "pns"
    ]
    if not chanlocs_no_pns or not _is_scalar_num(chanlocs_no_pns[0].get("X")):
        return

    chaninfo_work = eeg_work.get("chaninfo") if isinstance(eeg_work.get("chaninfo"), dict) else {}
    _, _, merged_chans = eeg_checkchanlocs(chanlocs_no_pns, {**chaninfo_work, "nosedir": "+X"})

    radii = [
        float(ch["sph_radius"])
        for ch in chanlocs_no_pns
        if _is_scalar_num(ch.get("sph_radius"))
    ]
    # Issue #76: MATLAB 5.1 scales by mean([]) when all spherical radii are empty.
    avg_radius = float(np.mean(radii)) if radii else np.nan
    if abs(avg_radius - 10.0) < 2.0:
        avg_radius = 10.0

    ref_label = _as_str(eeg_work.get("ref", ""))
    sensor_nodes: list[Any] = []
    for i_sensor, ch in enumerate(merged_chans, start=1):
        desc = _as_str(ch.get("description", ""))
        name = desc if desc != "" else _as_str(ch.get("labels", ""))

        ch_type = _as_str(ch.get("type", ""))
        if ch_type == "EEG":
            s_type = 0
        elif ch_type == "FID":
            s_type = 2
        else:
            s_type = 0
        if _as_str(ch.get("labels", "")).lower() == ref_label.lower() and ref_label != "":
            s_type = 1

        s_children: list[Any] = [
            ("name", None, name),
            ("number", None, str(i_sensor)),
            ("type", None, str(s_type)),
        ]
        # Java writes all three default values when setX, setY and setZ are skipped.
        positioned = _is_scalar_num(ch.get("X"))
        for axis in "XYZ":
            value = float(ch[axis]) * 10.0 / avg_radius if positioned else 0.0
            s_children.append((axis.lower(), None, _format_java_float(value)))
        if _is_scalar_num(ch.get("identifier")):
            id_int = int(_matlab_round(float(ch["identifier"])))
            if id_int != 0:
                s_children.append(("identifier", None, str(id_int)))

        sensor_nodes.append(("sensor", None, s_children))

    etc = eeg_work.get("etc") if isinstance(eeg_work.get("etc"), dict) else {}
    # Reproduce mff_exportcoordinates.m line 110 (reversed mff_encodetime arguments inside try/catch).
    try:
        acq_time = mff_encodetime(etc.get("timezone"), etc.get("recordingtime"))  # type: ignore[arg-type]
    except Exception:
        acq_time = "2006-01-01T00:00:00.000000-08:00"

    root_children: list[Any] = [
        (
            "sensorLayout",
            None,
            [
                ("name", None, "Exported from EEGLAB"),
                ("sensors", None, sensor_nodes),
            ],
        ),
        ("acqTime", None, acq_time),
        ("acqMethod", None, "Exported from EEGLAB"),
        ("defaultSubject", None, "false"),
    ]
    xml_bytes = serialize_java_xml("coordinates", "http://www.egi.com/coordinates_mff", root_children)
    (Path(mff_file) / "coordinates.xml").write_bytes(xml_bytes)
