"""Bit-exact parity tests for mff_decodetime and mff_encodetime."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eeglab_mffio.mff_decodetime import mff_decodetime
from eeglab_mffio.mff_encodetime import mff_encodetime

REPO_ROOT = Path(__file__).resolve().parent.parent
TIME_REF_PATH = REPO_ROOT / "tests" / "data" / "time_reference.json"


def test_time_reference_exact_float64_and_string_parity() -> None:
    """Check all 2000 stored MATLAB R2025b cases with exact == on float64 and str."""
    assert TIME_REF_PATH.is_file(), f"Missing {TIME_REF_PATH}"
    payload = json.loads(TIME_REF_PATH.read_text("utf-8"))
    assert payload["plugin_version"] == "5.1"
    assert "R2025b" in payload["matlab_version"]
    cases = payload["cases"]
    assert len(cases) == 2000

    for idx, case in enumerate(cases):
        raw = case["input"]
        full_res = int(case["full_res"])
        tz = case["timezone"]
        expected_day = float(case["day_num"])
        expected_enc = str(case["encoded"])

        decoded = mff_decodetime(raw) if full_res == 0 else mff_decodetime(raw, full_res)
        assert isinstance(decoded, float)
        assert decoded == expected_day, (
            f"Case {idx} ({raw!r}, full_res={full_res}): "
            f"{decoded!r} ({decoded.hex()}) != {expected_day!r} ({expected_day.hex()})"
        )

        encoded = mff_encodetime(decoded, tz)
        assert encoded == expected_enc, (
            f"Case {idx} ({raw!r}, tz={tz!r}): {encoded!r} != {expected_enc!r}"
        )


def test_time_against_matlab_engine(matlab_backend: Any, tmp_path: Path) -> None:
    """Regenerate every case in one engine call, including full-resolution dates."""
    eng = matlab_backend.eng
    output = tmp_path / "time_reference.json"
    eng.addpath(str(TIME_REF_PATH.parents[1]), "-begin", nargout=0)
    try:
        eng.make_time_reference(str(output), nargout=0)
    finally:
        eng.rmpath(str(TIME_REF_PATH.parents[1]), nargout=0)
    assert json.loads(output.read_text("utf-8"))["cases"] == json.loads(
        TIME_REF_PATH.read_text("utf-8")
    )["cases"]
