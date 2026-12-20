"""Regression test for issue #59: GCAL gain calibration applied to EEG.data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import defusedxml.ElementTree as ET
import numpy as np
from numpy.testing import assert_allclose, assert_array_equal
import pytest

from tests.conftest import require_mff_file

REPO_ROOT = Path(__file__).resolve().parent.parent
GCAL_REL_FILE = "MFF_Files/Unprocessed Continuous/32 channels/NIA_333ms_HCGSN32_test01.mff"
GCAL_REF_PATH = REPO_ROOT / "tests" / "data" / "gcal_reference.json"


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def read_gcal_from_info_xml(mff_folder: Path, index: int = 1) -> np.ndarray:
    """Parse GCAL channel calibration factors from ``info<index>.xml`` using defusedxml."""
    candidates = [
        mff_folder / f"info{index}.xml",
        mff_folder / f"Info{index}.xml",
    ]
    xml_path = next((p for p in candidates if p.is_file()), None)
    if xml_path is None:
        raise FileNotFoundError(f"Neither info{index}.xml nor Info{index}.xml found in {mff_folder}")

    tree = ET.parse(str(xml_path))
    root = tree.getroot()
    for elem in root.iter():
        if _local_tag(elem.tag) != "calibration":
            continue
        cal_type = None
        channels_elem = None
        for child in elem:
            ctag = _local_tag(child.tag)
            if ctag == "type" and child.text:
                cal_type = child.text.strip()
            elif ctag == "channels":
                channels_elem = child
        if cal_type and cal_type.upper() == "GCAL" and channels_elem is not None:
            values: list[float] = []
            for ch in channels_elem:
                if _local_tag(ch.tag) == "ch" and ch.text and ch.text.strip():
                    values.append(float(ch.text.strip()))
            return np.asarray(values, dtype=np.float64)

    raise ValueError(f"No GCAL calibration block found in {xml_path}")


def test_gcal_calibration_applied_and_preserved_on_roundtrip(
    backend: Any,
    data_root: Path | None,
    tmp_path: Path,
) -> None:
    mff_path = require_mff_file(data_root, GCAL_REL_FILE)
    if not GCAL_REF_PATH.is_file():
        pytest.skip(f"GCAL reference file not generated yet: {GCAL_REF_PATH}")

    ref = json.loads(GCAL_REF_PATH.read_text("utf-8"))
    gcal_stored = np.asarray(ref["gcal"], dtype=np.float64)
    raw_first20 = np.asarray(ref["raw_first_20"], dtype=np.float32)
    cal_first20 = np.asarray(ref["calibrated_first_20"], dtype=np.float32)
    n_samples = int(ref["n_samples_stored"])

    # 1. GCAL factors parsed directly from info1.xml in Python equal stored factors.
    gcal_xml = read_gcal_from_info_xml(mff_path, index=1)
    assert_allclose(gcal_xml, gcal_stored, rtol=1e-8, atol=0.0)

    # 2. Imported first 20 samples match stored calibrated float32 values exactly.
    eeg = backend.mff_import(mff_path)
    assert tuple(eeg["data"].shape) == tuple(ref["data_size"])
    assert float(eeg["srate"]) == pytest.approx(float(ref["srate"]))

    data_slice = np.asarray(eeg["data"][:, :n_samples], dtype=np.float32)
    assert_array_equal(data_slice, cal_first20)

    # 3. Calibrated data equals raw * gcal within float32 precision and differs from raw (pre-5.1 bug).
    expected_scaled = (raw_first20.astype(np.float64) * gcal_stored[:, None]).astype(np.float32)
    assert_allclose(data_slice, expected_scaled, rtol=1e-6)
    assert not np.allclose(data_slice, raw_first20, rtol=1e-6)

    # 4. Exporting and reimporting does not apply GCAL a second time.
    exported_mff = tmp_path / "gcal_roundtrip.mff"
    backend.mff_export(eeg, exported_mff)
    eeg2 = backend.mff_import(exported_mff)
    assert_array_equal(
        np.asarray(eeg2["data"], dtype=np.float32),
        np.asarray(eeg["data"], dtype=np.float32),
    )
