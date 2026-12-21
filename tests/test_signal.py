"""Unit and public-file tests for mff_importsignal."""

from __future__ import annotations

import json
from pathlib import Path
import struct

import numpy as np
from numpy.testing import assert_array_equal
import pytest

from eeglab_mffio.mff_importsignal import mff_importsignal
from tests.conftest import ensure_public_mff_folder

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_REF_DIR = REPO_ROOT / "tests" / "data" / "public_reference"


def _write_v1_block(
    n_signals: int,
    samples: np.ndarray,
    srate: int = 250,
    opt_header: bytes = b"",
) -> bytes:
    """Build a version-1 little-endian MFF signal block from (n_signals, n_samples) float32."""
    arr = np.asarray(samples, dtype="<f4")
    n_sig, n_samp = arr.shape
    assert n_sig == n_signals
    header_size = 20 + 8 * n_sig + len(opt_header)
    data_size = n_sig * n_samp * 4
    offsets = [i * n_samp * 4 for i in range(n_sig)]
    words = [(int(srate) << 8) | 32 for _ in range(n_sig)]
    parts = [
        struct.pack("<iiii", 1, header_size, data_size, n_sig),
        struct.pack(f"<{n_sig}i", *offsets),
        struct.pack(f"<{n_sig}I", *words),
        struct.pack("<i", len(opt_header)),
        opt_header,
        arr.tobytes(order="C"),
    ]
    return b"".join(parts)


def test_signal_version0_continuation_and_single_allocation(tmp_path: Path) -> None:
    mff = tmp_path / "syn.mff"
    mff.mkdir()
    b0 = np.arange(6, dtype=np.float32).reshape(2, 3)
    b1 = (np.arange(6, dtype=np.float32).reshape(2, 3) + 10.0)
    v0_block = struct.pack("<i", 0) + b1.astype("<f4").tobytes(order="C")
    (mff / "signal1.bin").write_bytes(_write_v1_block(2, b0, srate=500) + v0_block)

    blocks, sizes, freqs, n_chans = mff_importsignal(mff)
    assert len(blocks) == 2
    assert n_chans == [2, 0]
    assert list(freqs) == [500, 500]
    assert list(sizes) == [24.0, 24.0]
    assert_array_equal(blocks[0], b0)
    assert_array_equal(blocks[1], b1)
    # Blocks share one preallocated backing array.
    assert blocks[0].base is blocks[1].base


def test_signal2_drops_trailing_zero_channel_and_checks_block_mismatch(tmp_path: Path) -> None:
    mff = tmp_path / "pns.mff"
    mff.mkdir()
    eeg = np.ones((2, 4), dtype=np.float32)
    pns = np.array([[2.0, 3.0, 4.0, 5.0], [0.0, 0.0, 0.0, 0.0]], dtype=np.float32)
    (mff / "signal1.bin").write_bytes(_write_v1_block(2, eeg, srate=250))
    (mff / "signal2.bin").write_bytes(_write_v1_block(2, pns, srate=250))

    blocks, sizes, _, n_chans = mff_importsignal(mff)
    assert n_chans == [2, 1]
    assert blocks[0].shape == (3, 4)
    assert_array_equal(blocks[0][2], pns[0])
    assert list(sizes) == [32.0 + 32.0]

    # Mismatched block counts raise exact MATLAB message.
    (mff / "signal2.bin").write_bytes(
        _write_v1_block(2, pns, srate=250) + _write_v1_block(2, pns, srate=250)
    )
    with pytest.raises(ValueError, match="Issue with concatenating the autonomous data and the EEG data"):
        mff_importsignal(mff)


def test_public_signal_files_and_pns_bug_issue58(
    public_manifest: dict[str, object],
    public_cache_dir: Path,
) -> None:
    pns_bug = ensure_public_mff_folder("test_egi_pns_bug.mff", public_manifest, public_cache_dir)
    with pytest.raises(ValueError) as exc_info:
        mff_importsignal(pns_bug)
    msg = str(exc_info.value)
    assert "reshape" in msg
    assert "block 0" in msg
    assert "#58" in msg

    test_egi = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    ref = json.loads((PUBLIC_REF_DIR / "test_egi.json").read_text("utf-8"))
    blocks, _, freqs, n_chans = mff_importsignal(test_egi)
    assert n_chans == [129, 0]
    assert int(freqs[0]) == int(ref["srate"])
    total_samples = sum(b.shape[1] for b in blocks)
    assert [n_chans[0], total_samples] == ref["data_shape"]
