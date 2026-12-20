"""Offline unit tests for tests/eeg_compare.py (runs without MATLAB on GitHub)."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tests.eeg_compare import (
    eeg_compare,
    eeg_compare_lines,
    matlab_isequal,
    parse_matlab_compare_output,
)


def _base_eeg() -> dict[str, Any]:
    return {
        "setname": "sample",
        "filename": "",
        "filepath": "",
        "nbchan": 2,
        "pnts": 4,
        "trials": 1,
        "srate": 250.0,
        "xmin": 0.0,
        "xmax": 0.012,
        "times": np.array([0.0, 4.0, 8.0, 12.0], dtype=np.float64),
        "data": np.array([[1.0, 2.0, 3.0, 4.0], [-1.0, -2.0, -3.0, -4.0]], dtype=np.float32),
        "chanlocs": [
            {
                "labels": "E1",
                "X": 1.0,
                "Y": 0.0,
                "Z": 0.0,
                "theta": 0.0,
                "radius": 0.5,
                "sph_theta": 0.0,
                "sph_phi": 0.0,
                "sph_radius": 1.0,
                "type": "EEG",
                "ref": "",
                "urchan": 1,
            },
            {
                "labels": "E2",
                "X": 0.0,
                "Y": 1.0,
                "Z": 0.0,
                "theta": -90.0,
                "radius": 0.5,
                "sph_theta": 90.0,
                "sph_phi": 0.0,
                "sph_radius": 1.0,
                "type": "EEG",
                "ref": "",
                "urchan": 2,
            },
        ],
        "chaninfo": {"nosedir": "+Y", "nodatchans": []},
        "event": [
            {"type": "stim", "latency": 2.0, "duration": 1.0, "code": "stim"},
            {"type": "resp", "latency": 3.0, "duration": 1.0, "code": "resp"},
        ],
        "epoch": [],
        "etc": {"mffversion": 3, "timezone": "-07:00"},
    }


def test_identical_datasets() -> None:
    eeg1 = _base_eeg()
    eeg2 = deepcopy(eeg1)
    # Numeric class difference (float32 vs float64) is ignored by MATLAB isequal.
    eeg2["data"] = eeg2["data"].astype(np.float64)
    assert eeg_compare(eeg1, eeg2) == []
    assert eeg_compare_lines(eeg1, eeg2, include_ok=True) == [
        "All channel coordinates are OK",
        "All channel labels are OK",
        "All other events OK (unless warning above)",
    ]


def test_nan_in_field_is_not_equal() -> None:
    eeg1 = _base_eeg()
    eeg1["data"][0, 1] = np.nan
    eeg2 = deepcopy(eeg1)
    assert not matlab_isequal(np.nan, np.nan)
    diffs = [d.message for d in eeg_compare(eeg1, eeg2)]
    assert diffs == ["Field data differs"]


def test_empty_shapes_count_in_isequal() -> None:
    assert matlab_isequal(np.array([], dtype="U1"), np.array([], dtype=float))
    assert not matlab_isequal(np.empty((1, 0), dtype="U1"), np.empty((0, 0)))
    assert matlab_isequal(np.empty((0, 0)), np.empty((0, 0)))
    assert not matlab_isequal(np.empty((0, 0)), np.empty((1, 0)))
    assert not matlab_isequal(np.empty((0, 1)), np.empty((1, 0)))


def test_xmin_and_xmax_format() -> None:
    eeg1 = _base_eeg()
    eeg2 = deepcopy(eeg1)
    eeg2["xmin"] = -0.000125
    eeg2["xmax"] = 0.0125
    msgs = [d.message for d in eeg_compare(eeg1, eeg2)]
    assert "Field xmin differs" in msgs
    assert "Field xmax differs" in msgs
    assert "Difference between xmin is 0.000125 sec" in msgs
    assert "Difference between xmax is -0.000500 sec" in msgs


def test_channel_coordinate_tolerance_1e12() -> None:
    eeg1 = _base_eeg()
    eeg_within = deepcopy(eeg1)
    eeg_within["chanlocs"][0]["X"] += 1e-13
    # Top-level Field chanlocs differs because X is not bit-identical,
    # while the coordinate threshold (> 1e-12) reports coordinates OK.
    msgs_within = [d.message for d in eeg_compare(eeg1, eeg_within)]
    assert msgs_within == ["Field chanlocs differs"]
    assert "All channel coordinates are OK" in eeg_compare_lines(eeg1, eeg_within)

    eeg_outside = deepcopy(eeg1)
    eeg_outside["chanlocs"][0]["X"] += 1e-11
    msgs_outside = [d.message for d in eeg_compare(eeg1, eeg_outside)]
    assert msgs_outside == [
        "Field chanlocs differs",
        "1 channel coordinates differ",
    ]


def test_channel_label_and_count_differences() -> None:
    eeg1 = _base_eeg()
    eeg2 = deepcopy(eeg1)
    eeg2["chanlocs"][1]["labels"] = "Cz"
    msgs = [d.message for d in eeg_compare(eeg1, eeg2)]
    assert "1 channel label(s) differ" in msgs

    eeg3 = deepcopy(eeg1)
    eeg3["chanlocs"].pop()
    msgs_count = [d.message for d in eeg_compare(eeg1, eeg3)]
    assert "Different numbers of channels" in msgs_count


def test_nodatchans_fused_from_first_chaninfo() -> None:
    eeg1 = _base_eeg()
    fid = {
        "labels": "Cz",
        "X": 0.0,
        "Y": 0.0,
        "Z": 1.0,
        "theta": 0.0,
        "radius": 0.0,
        "sph_theta": 0.0,
        "sph_phi": 90.0,
        "sph_radius": 1.0,
        "type": "FID",
        "ref": "",
        "urchan": 3,
    }
    eeg1["chaninfo"]["nodatchans"] = [fid]
    eeg2 = deepcopy(eeg1)
    # private/eeg_compare.m passes EEG1.chaninfo to both eeg_checkchanlocs calls.
    eeg2["chaninfo"]["nodatchans"] = []
    msgs = [d.message for d in eeg_compare(eeg1, eeg2)]
    assert msgs == ["Field chaninfo differs"]


def test_event_latency_field_and_count_differences() -> None:
    eeg1 = _base_eeg()
    eeg2 = deepcopy(eeg1)
    eeg2["event"][0]["latency"] = 2.25
    msgs = [d.message for d in eeg_compare(eeg1, eeg2)]
    assert msgs == [
        "Field event differs",
        "Event latency (50.0 %) are not OK (abs diff of these is 0.2500 samples)",
    ]

    eeg3 = deepcopy(eeg1)
    eeg3["event"][1]["code"] = "other"
    msgs_field = [d.message for d in eeg_compare(eeg1, eeg3)]
    assert msgs_field == [
        "Field event differs",
        'Event fields "code" are NOT OK (50.0 % of them)',
    ]

    eeg4 = deepcopy(eeg1)
    eeg4["event"].append({"type": "end", "latency": 4.0, "duration": 0.0, "code": "end"})
    msgs_count = [d.message for d in eeg_compare(eeg1, eeg4)]
    assert msgs_count == [
        "Field event differs",
        "Different numbers of events",
    ]


def test_event_percentage_rounding() -> None:
    # MATLAB R2025b fprintf('%2.1f', 100 / 16) prints 6.2.
    first = _base_eeg()
    first["event"] = [dict(first["event"][0]) for _ in range(16)]
    second = deepcopy(first)
    second["event"][0]["type"] = "other"
    assert eeg_compare_lines(first, second, include_ok=False) == [
        "Field event differs",
        'Event fields "type" are NOT OK (6.2 % of them)',
    ]


def test_epoch_differences() -> None:
    eeg1 = _base_eeg()
    eeg1["trials"] = 2
    eeg1["epoch"] = [
        {"event": [0], "eventtype": ["stim"]},
        {"event": [1], "eventtype": ["resp"]},
    ]

    eeg_same = deepcopy(eeg1)
    assert "All epoch and all epoch fields are OK" in eeg_compare_lines(eeg1, eeg_same)

    eeg_field = deepcopy(eeg1)
    eeg_field["epoch"][1]["eventtype"] = ["wrong"]
    msgs_field = [d.message for d in eeg_compare(eeg1, eeg_field)]
    assert msgs_field == [
        "Field epoch differs",
        'Epoch fields "eventtype" are NOT OK (50.0 % of them)',
    ]

    eeg_count = deepcopy(eeg1)
    eeg_count["epoch"].pop()
    msgs_count = [d.message for d in eeg_compare(eeg1, eeg_count)]
    assert msgs_count == [
        "Field epoch differs",
        "Different numbers of epochs",
    ]


def test_parse_matlab_compare_output_strips_warnings_and_plot_line() -> None:
    raw = (
        "Field setname differs\n"
        "[\x08Warning: channel labels should not be empty]\x08\n"
        "[\x08> In eeg_checkchanlocs (line 161)]\x08\n"
        "All channel coordinates are OK\n"
        "All channel labels are OK\n"
        "Event latency (50.0 %) are not OK (abs diff of these is 0.2500 samples)\n"
        " ******** (see plot)\n"
        "All other events OK (unless warning above)\n"
        "Differences checked and OK\n"
    )
    diffs = parse_matlab_compare_output(
        raw,
        include_ok=False,
        info_note="Differences checked and OK",
    )
    assert diffs == [
        "Field setname differs",
        "Event latency (50.0 %) are not OK (abs diff of these is 0.2500 samples)",
    ]


def test_matlab_parity_on_eeglab_sample_mff(
    matlab_backend: Any,
    tmp_path: Path,
) -> None:
    """When MATLAB and EEGLAB's sample testmff.mff are present, verify exact line parity."""
    import os

    eeglab_dir = Path(os.environ.get("EEGLAB_PATH", "/Users/arno/GitHub/core_eeg/eeglab"))
    sample_mff = eeglab_dir / "sample_data" / "test_data" / "testmff.mff"
    if not sample_mff.is_dir():
        pytest.skip(f"EEGLAB sample MFF not found at {sample_mff}")

    stage, msg, txt, eeg1, eeg2 = matlab_backend.roundtrip_with_matlab_compare(
        sample_mff,
        tmp_path / "export_sample.mff",
        tmp_path,
    )
    assert stage == "done", f"Sample roundtrip failed at {stage}: {msg}"
    assert eeg1 is not None and eeg2 is not None

    matlab_lines = parse_matlab_compare_output(txt, include_ok=True)
    python_lines = eeg_compare_lines(eeg1, eeg2, include_ok=True)
    assert python_lines == matlab_lines


@pytest.mark.parametrize(
    "mff_name",
    (
        "test_egi.mff",
        "test_egi_evoked.mff",
        "test_egi_multiepoch_eprime.mff",
        "test_egi_multiepoch_paused.mff",
        "test_egi_pns.mff",
        "w1337_20191014_105416.mff",
    ),
)
def test_matlab_parity_on_public_mff_roundtrips(
    mff_name: str,
    matlab_backend: Any,
    public_manifest: dict[str, Any],
    public_cache_dir: Path,
    tmp_path: Path,
) -> None:
    """Verify Python eeg_compare matches private/eeg_compare.m on diverse public MFF round trips."""
    import shutil
    from tests.conftest import ensure_public_mff_folder

    cached_dir = ensure_public_mff_folder(mff_name, public_manifest, public_cache_dir)
    in_copy = tmp_path / f"in_{mff_name}"
    shutil.copytree(cached_dir, in_copy)

    stage, msg, txt, eeg1, eeg2 = matlab_backend.roundtrip_with_matlab_compare(
        in_copy,
        tmp_path / f"out_{mff_name}",
        tmp_path,
    )
    if stage != "done":
        pytest.skip(f"MATLAB roundtrip did not complete on {mff_name} ({stage}: {msg})")
    assert eeg1 is not None and eeg2 is not None

    matlab_lines = parse_matlab_compare_output(txt, include_ok=True)
    python_lines = eeg_compare_lines(eeg1, eeg2, include_ok=True)
    assert python_lines == matlab_lines
