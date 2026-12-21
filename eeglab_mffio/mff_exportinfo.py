"""Port of mff_exportinfo.m: write MFF info.xml from EEGPrep dataset."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

from eeglab_mffio._xml import serialize_java_xml
from eeglab_mffio.mff_encodetime import mff_encodetime


def _as_text(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, str):
        return val
    if isinstance(val, np.ndarray):
        if val.size == 0:
            return ""
        if val.size == 1:
            item = val.reshape(-1)[0]
            return str(item) if not (isinstance(item, np.ndarray) and item.size == 0) else ""
    return str(val)


def mff_exportinfo(eeg: dict[str, Any], mff_file: str | os.PathLike[str]) -> dict[str, Any]:
    """Write ``info.xml`` with MFF version 3 and encoded recordingTime."""
    etc = eeg.get("etc") if isinstance(eeg.get("etc"), dict) else {}
    if "recordingtime" not in etc:
        raise ValueError("Unknow record time")

    rec_time = float(np.asarray(etc["recordingtime"]).reshape(-1)[0])
    tz = _as_text(etc.get("timezone", ""))
    beg_time = mff_encodetime(rec_time, tz)

    xml_bytes = serialize_java_xml(
        "fileInfo",
        "http://www.egi.com/info_mff",
        [
            ("mffVersion", None, "3"),
            ("recordTime", None, beg_time),
        ],
    )
    (Path(mff_file) / "info.xml").write_bytes(xml_bytes)
    return eeg
