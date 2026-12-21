"""Tests against stored MATLAB 5.1 reference values for public MNE EGI MFF files."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from typing import Any

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal
import pytest

import eeglab_mffio
from tests.conftest import PUBLIC_MANIFEST_PATH, ensure_public_mff_folder
from tests.eeg_compare import matlab_isequal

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
    "data_sha256",
    "roundtrip_latency",
    "roundtrip_begintime",
    "nbchan",
    "srate",
    "pnts",
    "trials",
    "xmin",
    "xmax",
    "ref",
    "n_epochs",
    "etc_timezone",
    "etc_mffversion",
    "etc_recordingtime",
    "chan_labels",
    "chan_types",
    "chan_X",
    "chan_Y",
    "chan_Z",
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


def _is_empty_coord(val: Any) -> bool:
    if val is None or isinstance(val, str):
        return True
    if isinstance(val, (list, tuple, np.ndarray)):
        return np.asarray(val).size == 0
    return False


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
            assert len(ref["chan_types"]) == nbchan
            assert len(ref["chan_X"]) == nbchan
            assert len(ref["chan_Y"]) == nbchan
            assert len(ref["chan_Z"]) == nbchan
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
        msg = str(exc_info.value)
        if backend.name == "matlab":
            err_lines = [ln.strip() for ln in err.splitlines() if ln.strip()]
            assert any(ln in msg for ln in err_lines)
        else:
            # Both MATLAB and Python fail for the signal2.bin reshape mismatch (issue #58).
            assert "reshape" in msg
        return

    eeg = backend.mff_import(mff_dir)
    data = np.asarray(eeg["data"])

    assert list(data.shape) == list(ref["data_shape"])
    # Compare every single-precision sample in MATLAB column-major order.
    raw = np.asarray(data, dtype="<f4").tobytes(order="F")
    assert hashlib.sha256(raw).hexdigest() == ref["data_sha256"]
    assert int(eeg["nbchan"]) == int(ref["nbchan"])
    assert float(eeg["srate"]) == pytest.approx(float(ref["srate"]))
    assert int(eeg["pnts"]) == int(ref["pnts"])
    assert int(eeg["trials"]) == int(ref["trials"])
    assert float(eeg["xmin"]) == pytest.approx(float(ref["xmin"]), abs=1e-12)
    assert float(eeg["xmax"]) == pytest.approx(float(ref["xmax"]), abs=1e-12)
    assert _as_str(eeg.get("ref", "")) == str(ref["ref"])
    assert len(eeg.get("epoch", [])) == int(ref["n_epochs"])

    etc = eeg["etc"]
    assert _as_str(etc.get("timezone", "")) == str(ref["etc_timezone"])
    assert float(etc["mffversion"]) == float(ref["etc_mffversion"])
    assert float(etc["recordingtime"]) == float(ref["etc_recordingtime"])

    chanlocs = list(eeg.get("chanlocs", []))
    labels = [_as_str(ch["labels"]) for ch in chanlocs]
    assert labels == list(ref["chan_labels"])
    assert [_as_str(ch.get("type", "")) for ch in chanlocs] == list(ref["chan_types"])
    for ch, rx, ry, rz in zip(chanlocs, ref["chan_X"], ref["chan_Y"], ref["chan_Z"], strict=True):
        for axis, rval in (("X", rx), ("Y", ry), ("Z", rz)):
            cval = ch.get(axis)
            if _is_empty_coord(rval):
                assert _is_empty_coord(cval)
            else:
                assert float(cval) == pytest.approx(float(rval), rel=0.0, abs=1e-12)

    events = list(eeg.get("event", []))
    ref_events = list(ref["events"])
    assert len(events) == len(ref_events)
    for ev, rev in zip(events, ref_events, strict=True):
        assert _as_str(ev["type"]) == str(rev["type"])
        assert abs(float(ev["latency"]) - float(rev["latency"])) <= 1e-9
        if rev["duration"] is not None and not (
            isinstance(rev["duration"], list) and len(rev["duration"]) == 0
        ):
            assert abs(float(ev["duration"]) - float(rev["duration"])) <= 1e-9
        assert _as_str(ev.get("begintime", "")) == str(rev["begintime"])
        assert _as_str(ev.get("code", "")) == str(rev["code"])
        assert _as_str(ev.get("mffkeys", "")) == str(rev["mffkeys"])
        rev_ep = rev["epoch"]
        if rev_ep is not None and not (isinstance(rev_ep, list) and len(rev_ep) == 0):
            assert int(ev["epoch"]) == int(rev_ep)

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


@pytest.mark.parametrize(
    "mff_name",
    [n for n in _manifest_folder_names() if n != "test_egi_pns_bug.mff"],
)
def test_public_mff_python_roundtrip(
    mff_name: str,
    public_manifest: dict[str, Any],
    public_cache_dir: Path,
    tmp_path: Path,
) -> None:
    """Exercise Python import -> export -> import on GitHub without MATLAB."""
    cached_dir = ensure_public_mff_folder(mff_name, public_manifest, public_cache_dir)
    eeg1 = eeglab_mffio.mff_import(cached_dir)
    out_dir = tmp_path / f"rt_{mff_name}"
    eeglab_mffio.mff_export(eeg1, out_dir)
    eeg2 = eeglab_mffio.mff_import(out_dir)

    if mff_name == "w1337_20191014_105416.mff":
        # Issue #68: reimport drops the sole remaining PNS channel whose first block is all zero.
        assert eeg1["nbchan"] == 258 and eeg2["nbchan"] == 257
        assert_array_equal(
            np.asarray(eeg2["data"], dtype=np.float32),
            np.asarray(eeg1["data"][:257], dtype=np.float32),
        )
    else:
        assert_array_equal(
            np.asarray(eeg2["data"], dtype=np.float32),
            np.asarray(eeg1["data"], dtype=np.float32),
        )
    ev1 = list(eeg1.get("event", []))
    ev2 = list(eeg2.get("event", []))
    assert len(ev2) == len(ev1)
    # MATLAB 5.1 also shifts two public recordings' latencies on export.
    # Use the measured round trip, including sub-sample changes, as the target.
    ref = json.loads((PUBLIC_REF_DIR / f"{cached_dir.stem}.json").read_text("utf-8"))
    for e1, e2, latency, begin in zip(
        ev1, ev2, ref["roundtrip_latency"], ref["roundtrip_begintime"], strict=True
    ):
        assert abs(float(e2["latency"]) - latency) <= 1e-9
        assert _as_str(e2.get("begintime")) == begin
        for key in ("type", "code", "mffkeys", "epoch", "duration"):
            assert _as_str(e2.get(key)) == _as_str(e1.get(key)), key


def test_python_import_preserves_mixed_case_resources(public_manifest, public_cache_dir, tmp_path):
    """Import the same recorded data under alternate MFF resource names."""
    cached = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    folder = shutil.copytree(cached, tmp_path / cached.name)
    (folder / "epochs.xml").rename(folder / "Epoch.XML")
    (folder / "info1.xml").rename(folder / "INFO1.XML")
    events = next(folder.glob("Events_*.xml"))
    events.rename(folder / events.name.upper())

    def hashes():
        return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in folder.iterdir() if f.is_file()}

    original = eeglab_mffio.mff_import(cached)
    before = hashes()
    imported = eeglab_mffio.mff_import(folder, correct_events=True)
    assert hashes() == before
    assert_array_equal(imported["data"], original["data"])
    assert matlab_isequal(imported["event"], original["event"])
    assert matlab_isequal(imported["etc"]["info1"], original["etc"]["info1"])
    assert eeglab_mffio.mff_importepochs(folder) == eeglab_mffio.mff_importepochs(cached)
