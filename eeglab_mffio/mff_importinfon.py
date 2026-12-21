"""Port of mff_importinfon.m: read MFF info1.xml / info2.xml metadata and GCAL calibration."""

from __future__ import annotations

import os
from typing import Any

import numpy as np

from eeglab_mffio._xml import (
    child_element,
    child_elements,
    child_text,
    find_mff_file,
    local_name,
    parse_mff_xml,
)

_FILE_DATA_TYPE_VALUES: dict[str, float] = {
    "EEG": 0.0,
    "Spectral": 1.0,
    "SourceData": 2.0,
    "PNSData": 3.0,
    "JTF": 4.0,
    "TValues": 5.0,
}


def mff_importinfon(mff_file: str | os.PathLike[str], index: int) -> dict[str, Any]:
    """Read ``info<index>.xml`` (without modifying disk) and return ``info_n`` dict."""
    xml_path = find_mff_file(mff_file, f"Info{index}.xml", f"info{index}.xml")
    if xml_path is None:
        return {}

    root = parse_mff_xml(xml_path, repair_infon=True)
    if root is None:
        return {}

    info_n: dict[str, Any] = {}
    file_type_val = -1.0
    type_info: dict[str, Any] = {}

    gen_elem = child_element(root, "generalInformation")
    fdt_elem = child_element(gen_elem, "fileDataType") if gen_elem is not None else None
    if fdt_elem is not None and len(fdt_elem) > 0:
        kind_elem = fdt_elem[0]
        kind_name = local_name(kind_elem.tag)
        file_type_val = _FILE_DATA_TYPE_VALUES.get(kind_name, -1.0)

        montage = child_text(kind_elem, "montageName")
        if montage:
            type_info["montageName"] = montage
        sensor_layout = child_text(kind_elem, "sensorLayoutName")
        if sensor_layout:
            type_info["sensorLayoutName"] = sensor_layout
        # 5.1 tests tmp.referenceScheme (not getReferenceScheme) inside
        # a try block. Java leaves this field absent even for a named reference.
        if kind_name == "PNSData":
            type_info["pnsSetName"] = child_text(kind_elem, "pnsSetName")

    info_n["infoNFileType"] = {"value": file_type_val}
    if type_info:
        info_n["infoNFileTypeInformation"] = type_info

    calibs_elem = child_element(root, "calibrations")
    if calibs_elem is not None:
        for cal_elem in child_elements(calibs_elem, "calibration"):
            cal_type = child_text(cal_elem, "type").strip()
            if cal_type.upper() == "GCAL":
                chans_elem = child_element(cal_elem, "channels")
                if chans_elem is not None:
                    values: list[float] = []
                    for ch_elem in child_elements(chans_elem, "ch"):
                        if ch_elem.attrib.get("n", None) == "":
                            continue
                        if ch_elem.text and ch_elem.text.strip():
                            values.append(float(ch_elem.text.strip()))
                    info_n["calibration"] = np.asarray(values, dtype=np.float64)

    return info_n
