"""Port of mff_exportsubject.m: write MFF subject.xml from EEG.etc.subject."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

from eeglab_mffio._xml import serialize_java_xml


def _is_empty_val(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, (dict, list, tuple, str)):
        return len(val) == 0
    if isinstance(val, np.ndarray):
        return val.size == 0
    return False


def _as_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, str):
        return val
    if isinstance(val, np.ndarray):
        if val.size == 0:
            return ""
        if val.size == 1:
            return _as_str(val.reshape(-1)[0])
    return str(val)


def _as_struct_list(val: Any) -> list[dict[str, Any]]:
    if val is None:
        return []
    if isinstance(val, dict):
        return [val]
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(val, np.ndarray):
        if val.size == 0:
            return []
        return [x for x in val.reshape(-1, order="F") if isinstance(x, dict)]
    return []


def mff_exportsubject(eeg: dict[str, Any], mff_file: str | os.PathLike[str]) -> None:
    """Write ``subject.xml`` when ``EEG['etc']['subject']`` is present and non-empty."""
    etc = eeg.get("etc") if isinstance(eeg.get("etc"), dict) else {}
    subject = etc.get("subject")
    if _is_empty_val(subject) or not isinstance(subject, dict):
        return

    fields_raw = subject.get("fields")
    fields = _as_struct_list(fields_raw)
    field_nodes: list[Any] = []
    for fld in fields:
        name = _as_str(fld.get("name", ""))
        data = _as_str(fld.get("data", ""))
        dtype = _as_str(fld.get("datatype", ""))
        attrs = {"dataType": dtype} if dtype != "" else {"dataType": ""}
        field_nodes.append(
            (
                "field",
                None,
                [
                    ("name", None, name),
                    ("data", attrs, data),
                ],
            )
        )

    children: list[Any] = [("fields", None, field_nodes)]
    xml_bytes = serialize_java_xml("patient", "http://www.egi.com/subject_mff", children)
    (Path(mff_file) / "subject.xml").write_bytes(xml_bytes)
