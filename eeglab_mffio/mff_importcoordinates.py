"""Port of mff_importcoordinates.m: read MFF coordinates.xml sensor positions."""

from __future__ import annotations

import math
import os
from typing import Any

from eegprep.functions.sigprocfunc.convertlocs import convertlocs
import numpy as np

from eeglab_mffio._xml import (
    child_element,
    child_elements,
    child_text,
    find_mff_file,
    parse_mff_xml,
)


def _cart2all(ch):
    """Follow private/convertlocs.m including its last sph2cart operation."""
    # EEGPrep's degree wrapping and np.radians round differently at the
    # fiducials and vertex. The resulting tiny XYZ values survive XML export.
    x, y, z = ch["X"], ch["Y"], ch["Z"]
    ch["sph_theta"] = math.atan2(y, x) / math.pi * 180
    ch["sph_phi"] = math.atan2(z, math.hypot(x, y)) / math.pi * 180
    ch["sph_radius"] = math.sqrt(x * x + y * y + z * z)
    ch.update(convertlocs(ch, "sph2all"))
    theta = ch["sph_theta"] / 180 * math.pi
    phi = ch["sph_phi"] / 180 * math.pi
    horizontal = ch["sph_radius"] * math.cos(phi)
    ch["X"] = horizontal * math.cos(theta)
    ch["Y"] = horizontal * math.sin(theta)
    ch["Z"] = ch["sph_radius"] * math.sin(phi)


def mff_importcoordinates(
    mff_file: str | os.PathLike[str],
) -> tuple[list[dict[str, Any]], list[str], bool]:
    """Read ``coordinates.xml`` and return ``(chanlocs, reference_list, r_val)``."""
    xml_path = find_mff_file(mff_file, "coordinates.xml")
    if xml_path is None:
        return [], [], False

    root = parse_mff_xml(xml_path)
    if root is None:
        return [], [], False

    layout_elem = child_element(root, "sensorLayout")
    if layout_elem is None:
        return [], [], False

    sensors_elem = child_element(layout_elem, "sensors")
    chanlocs: list[dict[str, Any]] = []
    ref_indices: list[int] = []
    reference: list[str] = []

    if sensors_elem is not None:
        for idx, sensor_elem in enumerate(child_elements(sensors_elem, "sensor")):
            description = child_text(sensor_elem, "name")
            num_txt = child_text(sensor_elem, "number").strip()
            number = int(num_txt) if num_txt else (idx + 1)
            label = f"E{number}"

            # Java Sensor stores x, y, z as 32-bit float; MATLAB promotes getX() to float64.
            x_val = float(np.float32(child_text(sensor_elem, "x").strip() or "0"))
            y_val = float(np.float32(child_text(sensor_elem, "y").strip() or "0"))
            z_val = float(np.float32(child_text(sensor_elem, "z").strip() or "0"))

            id_txt = child_text(sensor_elem, "identifier").strip()
            identifier = float(int(id_txt)) if id_txt else 0.0

            type_txt = child_text(sensor_elem, "type").strip()
            sensor_type = int(type_txt) if type_txt else 0
            if sensor_type == 0:
                ch_type = "EEG"
            elif sensor_type == 1:
                ch_type = "EEG"
                ref_indices.append(idx)
                reference.append(label)
            elif sensor_type == 2:
                ch_type = "FID"
            else:
                ch_type = ""

            chanlocs.append(
                {
                    "labels": label,
                    "description": description,
                    "X": x_val,
                    "Y": y_val,
                    "Z": z_val,
                    "identifier": identifier,
                    "type": ch_type,
                }
            )

    if ref_indices:
        ref_concat = "".join(chanlocs[i]["labels"] for i in ref_indices)
        for ch in chanlocs:
            ch["ref"] = ref_concat if ch["type"].upper() == "EEG" else ""

    for ch in chanlocs:
        _cart2all(ch)

    return chanlocs, reference, True
