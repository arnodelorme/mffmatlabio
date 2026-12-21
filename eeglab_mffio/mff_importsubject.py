"""Port of mff_importsubject.m: read MFF subject.xml patient fields."""

from __future__ import annotations

import os
from typing import Any

import numpy as np

from eeglab_mffio._xml import (
    child_element,
    child_elements,
    child_text,
    find_mff_file,
    parse_mff_xml,
)


def mff_importsubject(mff_file: str | os.PathLike[str]) -> dict[str, Any] | np.ndarray:
    """Read ``subject.xml`` and return ``{'fields': [...]}`` or empty 0x0 float64 array."""
    empty = np.empty((0, 0), dtype=np.float64)
    xml_path = find_mff_file(mff_file, "subject.xml")
    if xml_path is None:
        return empty

    try:
        root = parse_mff_xml(xml_path)
    except Exception:
        return empty
    if root is None:
        return empty

    fields_elem = child_element(root, "fields")
    fields_list: list[dict[str, str]] = []
    if fields_elem is not None:
        for fld_elem in child_elements(fields_elem, "field"):
            name = child_text(fld_elem, "name")
            data_elem = child_element(fld_elem, "data")
            if data_elem is not None:
                data = data_elem.text or ""
                datatype = data_elem.attrib.get("dataType") or data_elem.attrib.get("datatype") or ""
            else:
                data = ""
                datatype = ""
            fields_list.append(
                {
                    "name": name,
                    "data": data,
                    "datatype": datatype,
                }
            )

    return {"fields": fields_list if fields_list else empty}
