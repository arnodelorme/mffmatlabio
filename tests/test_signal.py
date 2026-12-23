"""Unit and public-file tests for mff_importsignal."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import struct

import numpy as np
from numpy.testing import assert_array_equal
import pytest

from eeglab_mffio.mff_importsignal import mff_importsignal
from tests.conftest import ensure_public_mff_folder

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_REF_DIR = REPO_ROOT / "tests" / "data" / "public_reference"


def test_signal_version0_continuation_and_single_allocation(public_manifest, public_cache_dir):
    folder = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    raw = (folder / "signal1.bin").read_bytes()
    version, header, size, channels = struct.unpack_from("<iiii", raw)
    assert (version, header, size, channels) == (1, 1076, 2064000, 129)
    assert struct.unpack_from("<i", raw, header + size) == (0,)

    blocks, sizes, freqs, n_chans = mff_importsignal(folder)
    assert len(blocks) == 6 and n_chans == [129, 0]
    assert np.all(freqs == 1000)
    assert list(sizes[:2]) == [size, size]
    for block, start in zip(blocks[:2], (header, header + size + 4), strict=True):
        reference = np.frombuffer(raw, "<f4", count=size // 4, offset=start)
        assert_array_equal(block, reference.reshape(channels, 4000))
    assert all(block.base is blocks[0].base for block in blocks)


def test_signal2_trailing_zero_and_block_mismatch(public_manifest, public_cache_dir, tmp_path):
    folder = ensure_public_mff_folder("test_egi_pns.mff", public_manifest, public_cache_dir)
    raw = (folder / "signal2.bin").read_bytes()
    _, header, size, channels = struct.unpack_from("<iiii", raw)
    assert channels == 8
    pns = np.frombuffer(raw, "<f4", count=size // 4, offset=header).reshape(channels, -1)
    assert not pns[-1].any()
    blocks, sizes, _, n_chans = mff_importsignal(folder)
    assert n_chans == [257, 7]
    assert_array_equal(blocks[0][257:], pns[:-1])
    assert list(sizes) == [3697280]

    # Pair a recorded single-block PNS signal with a six-block EEG signal.
    other = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    shutil.copy(other / "signal1.bin", tmp_path)
    shutil.copy(folder / "signal2.bin", tmp_path)
    msg = ("Block 1: EEG has 4000 samples and PNS has 3488 samples. "
           "Only a zero-padded last block can be imported (issue #58)")
    with pytest.raises(ValueError, match=re.escape(msg)):
        mff_importsignal(tmp_path)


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
