"""Tests against stored MATLAB 5.1 reference values for public MNE EGI MFF files."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
from typing import Any

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal
import pytest

from tests.conftest import PUBLIC_MANIFEST_PATH, ensure_public_mff_folder

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_REF_DIR = REPO_ROOT / "tests" / "data" / "public_reference"

REQUIRED_REF_KEYS = {
    "mff_name",
    "matlab_version",
    "plugin_version",
    "error",
}
REQUIRED_SUCCESS_KEYS = {
    "data_shape",
    "nbchan",
    "srate",
    "pnts",
    "trials",
    "xmin",
    "xmax",
    "chan_labels",
    "events",
    "first_10_samples",
    "channel_sum",
    "channel_abs_sum",
}


def _manifest_folder_names() -> list[str]:
    if not PUBLIC_MANIFEST_PATH.is_file():
        return []
    data = json.loads(PUBLIC_MANIFEST_PATH.read_text("utf-8"))
    return list(data["folder_names"])


def test_public_reference_files_complete() -> None:
    """Runs on GitHub without MATLAB: verifies manifest and reference JSON integrity."""
    assert PUBLIC_MANIFEST_PATH.is_file(), f"Missing manifest {PUBLIC_MANIFEST_PATH}"
    manifest = json.loads(PUBLIC_MANIFEST_PATH.read_text("utf-8"))
    assert manifest["repository"] == "mne-tools/mne-testing-data"
    assert manifest["tag"] == "0.178"
    folder_names = manifest["folder_names"]
    assert len(folder_names) == 7
    assert set(folder_names) == set(manifest["folders"].keys())

    for mff_name in folder_names:
        files = manifest["folders"][mff_name]
        assert len(files) > 0
        for item in files:
            assert item["path"]
            assert isinstance(item["size"], int) and item["size"] >= 0
            assert isinstance(item["sha256"], str) and len(item["sha256"]) == 64

        stem = mff_name.removesuffix(".mff")
        ref_file = PUBLIC_REF_DIR / f"{stem}.json"
        assert ref_file.is_file(), f"Missing reference JSON for {mff_name}: {ref_file}"
        ref = json.loads(ref_file.read_text("utf-8"))
        assert REQUIRED_REF_KEYS.issubset(ref.keys())
        assert ref["mff_name"] == mff_name
        assert ref["plugin_version"] == "5.1"
        assert "R2025b" in ref["matlab_version"]

        err = ref["error"]
        has_err = isinstance(err, str) and bool(err)
        if not has_err:
            assert REQUIRED_SUCCESS_KEYS.issubset(ref.keys()), (
                f"Incomplete reference keys in {ref_file}: {REQUIRED_SUCCESS_KEYS - set(ref.keys())}"
            )
            nbchan = int(ref["nbchan"])
            assert isinstance(ref["events"], list)
            assert isinstance(ref["chan_labels"], list)
            assert len(ref["first_10_samples"]) == nbchan
            assert len(ref["channel_sum"]) == nbchan
            assert len(ref["channel_abs_sum"]) == nbchan


@pytest.mark.parametrize("mff_name", _manifest_folder_names())
def test_public_mff_matches_matlab_reference(
    mff_name: str,
    backend: Any,
    public_manifest: dict[str, Any],
    public_cache_dir: Path,
    tmp_path: Path,
) -> None:
    cached_dir = ensure_public_mff_folder(mff_name, public_manifest, public_cache_dir)
    # Copy to tmp_path because MATLAB mff_importinfon.m rewrites info1.xml in place.
    mff_dir = tmp_path / mff_name
    shutil.copytree(cached_dir, mff_dir)
    stem = mff_name.removesuffix(".mff")
    ref = json.loads((PUBLIC_REF_DIR / f"{stem}.json").read_text("utf-8"))

    err = ref["error"]
    if isinstance(err, str) and err:
        with pytest.raises(Exception) as exc_info:
            backend.mff_import(mff_dir)
        if backend.name == "matlab":
            err_lines = [ln.strip() for ln in err.splitlines() if ln.strip()]
            assert any(ln in str(exc_info.value) for ln in err_lines)
        return

    eeg = backend.mff_import(mff_dir)
    data = np.asarray(eeg["data"])

    assert list(data.shape) == list(ref["data_shape"])
    assert int(eeg["nbchan"]) == int(ref["nbchan"])
    assert float(eeg["srate"]) == pytest.approx(float(ref["srate"]))
    assert int(eeg["pnts"]) == int(ref["pnts"])
    assert int(eeg["trials"]) == int(ref["trials"])
    assert float(eeg["xmin"]) == pytest.approx(float(ref["xmin"]), abs=1e-12)
    assert float(eeg["xmax"]) == pytest.approx(float(ref["xmax"]), abs=1e-12)

    chanlocs = list(eeg.get("chanlocs", []))
    labels = [str(ch["labels"]) for ch in chanlocs]
    assert labels == list(ref["chan_labels"])

    events = list(eeg.get("event", []))
    ref_events = list(ref["events"])
    assert len(events) == len(ref_events)
    for ev, rev in zip(events, ref_events):
        assert str(ev["type"]) == str(rev["type"])
        assert abs(float(ev["latency"]) - float(rev["latency"])) <= 1e-9
        if rev["duration"] is not None and not (
            isinstance(rev["duration"], list) and len(rev["duration"]) == 0
        ):
            assert abs(float(ev["duration"]) - float(rev["duration"])) <= 1e-9

    n_samp = min(10, data.shape[1])
    actual_first10 = np.asarray(
        data[:, :n_samp, 0] if data.ndim == 3 else data[:, :n_samp],
        dtype=np.float32,
    )
    expected_first10 = np.asarray(ref["first_10_samples"], dtype=np.float32)
    assert_array_equal(actual_first10, expected_first10)

    flat_2d = data.astype(np.float64).reshape(data.shape[0], -1, order="F")
    actual_sum = flat_2d.sum(axis=1)
    actual_abs_sum = np.abs(flat_2d).sum(axis=1)
    assert_allclose(actual_sum, np.asarray(ref["channel_sum"], dtype=np.float64), rtol=1e-12, atol=1e-9)
    assert_allclose(
        actual_abs_sum,
        np.asarray(ref["channel_abs_sum"], dtype=np.float64),
        rtol=1e-12,
        atol=1e-9,
    )
