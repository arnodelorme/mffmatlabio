"""Truncated MFF signals, using cuts in copies of recorded EEG and PNS data."""

import shutil
import warnings

import numpy as np
import pytest

from tests.conftest import PythonBackend, ensure_public_mff_folder, parity_dataset
from tests.eeg_compare import eeg_compare_lines
from tests.test_issue58 import readblock, recording, writeblocks


def data_warning(file, missing, first, last):
    return (
        f"signal{file}.bin is cut short: it ends before the end of its last block. "
        f"{missing} of the samples kept in this block, in channels {first} to {last} of this file, "
        "are missing from the file and are imported as zeros. They are missing data, not recorded zeros."
    )


def header_warning(file, kept, block):
    return (
        f"signal{file}.bin is cut short: it ends {kept} bytes into the header of block {block}. "
        "This block and any following blocks are not imported."
    )


def block_warning(eeg, pns, file, samples):
    return (
        f"Block counts: signal1.bin = {eeg}, signal2.bin = {pns}. "
        f"Blocks left out of signal{file}.bin: 1 ({samples} samples)."
    )


def truncate(path, size):
    with path.open("r+b") as f:
        f.truncate(size)


@pytest.fixture
def source(public_manifest, public_cache_dir):
    return ensure_public_mff_folder("test_egi_pns.mff", public_manifest, public_cache_dir)


# Case number from the issue plan, signal number and variable cut position (0 if unused).
CASES = [
    (1, 0, 0), (2, 0, 0), (3, 1, 0), (4, 1, 0), (5, 2, 0),
    *((6, f, k) for f, header in [(1, 2076), (2, 84)] for k in (0, 14, header - 1)),
    *((7, f, k) for f in (1, 2) for k in (0, 14)),
    (8, 1, 2076), (8, 1, 6076),
    (9, 1, 0), (9, 1, 14), (9, 1, 6076),
    (10, 1, 10), (11, 1, 2081), (12, 2, 10),
    *((13, 1, k) for k in (4129080, 4129082, 4133084)),
    (14, 2, 0),
]


def continuation(source, path, kept):
    # A version 0 continuation has just the four-byte version before its data.
    raw = (source / "signal1.bin").read_bytes()
    truncate(path / "signal1.bin", kept)
    offsets = [1076, 2065080, 4129084]
    blocks = [np.frombuffer(raw, "<f4", 129 * 4000, start).reshape(129, 4000) for start in offsets]
    messages = []
    if kept == 4133084:
        blocks[2] = blocks[2].copy()
        blocks[2][0, 1000:] = 0
        blocks[2][1:] = 0
        messages.append(data_warning(1, 515000, 1, 129))
    else:
        blocks.pop()
        if kept == 4129082:
            messages.append(header_warning(1, 2, 3))
    return blocks, [129, 0], messages


def cut_recording(source, root, case, file, kept):
    path = root / "cut.mff"
    if case == 13:
        shutil.copytree(source, path)
        return path, *continuation(source, path, kept)

    eeg, eeg_words, eeg_opt = readblock(source / "signal1.bin")
    pns, pns_words, pns_opt = readblock(source / "signal2.bin")
    if case in (2, 6, 7, 8, 9, 12, 14):
        # Reuse the two-block EEG and epochs.xml from issue 58.
        path = recording(source, root, "more_eeg_blocks")
        writeblocks(path / "signal2.bin", pns_words, pns_opt, [pns, pns[:, :1000]], 4488)
    else:
        shutil.copytree(source, path)

    signal1, signal2 = path / "signal1.bin", path / "signal2.bin"
    if case in (4, 9):
        signal2.unlink()
    if case == 10:
        truncate(signal1, kept)
        return path, [], [0, 7], [header_warning(1, kept, 1)]

    # The eighth PNS row counts in the file size, but is empty and removed.
    first = eeg.copy() if case in (4, 9, 12) else np.vstack((eeg, pns[:-1]))
    channels = [257, first.shape[0] - 257]
    blocks = [first]
    if case in (2, 8, 12, 14) or (case == 9 and kept == 6076):
        blocks.append(first[:, :1000].copy())
    messages = []
    if case in (3, 4):
        truncate(signal1, signal1.stat().st_size - 32768)
        first[254, 2272:] = 0
        first[255:257] = 0
        messages.append(data_warning(1, 8192, 255, 257))
    elif case == 5:
        truncate(signal2, signal2.stat().st_size - 14352)
        first[-1, -100:] = 0
        messages.append(data_warning(2, 3588, 7, 8))
    elif case in (6, 7, 8, 9):
        # Block one has the same byte length as the original single-block file.
        signals = {1: signal1, 2: signal2}
        starts = {i: (source / p.name).stat().st_size for i, p in signals.items()}
        truncate(signals[file], starts[file] + kept)
        if case == 7:
            other = 3 - file
            header = 2076 if other == 1 else 84
            truncate(signals[other], starts[other] + header + 4000)
        if kept in (2076, 6076):
            rows = int(kept == 6076)
            blocks[1][rows:257] = 0
            messages.append(data_warning(1, (257 - rows) * 1000, rows + 1, 257))
        elif kept:
            messages.append(header_warning(file, kept, 2))
        if case in (6, 7):
            counts = (1, 2) if file == 1 else (2, 1)
            messages.append(block_warning(*counts, 3 - file, 1000))
    elif case == 11:
        truncate(signal1, kept)
        first[:257] = 0
        messages.append(data_warning(1, 896416, 1, 257))
    elif case == 12:
        truncate(signal2, kept)
        messages.append(header_warning(2, kept, 1))
    elif case == 14:
        writeblocks(signal1, eeg_words, eeg_opt, [eeg, eeg[:, :1000], eeg[:, :500]], 4988)
        truncate(signal2, signal2.stat().st_size - 8000)
        blocks[1][-1] = 0
        messages = [data_warning(2, 2000, 7, 8), block_warning(3, 2, 1, 500)]
    return path, blocks, channels, messages


@pytest.fixture(params=CASES, ids=lambda c: f"case{c[0]}-file{c[1]}-{c[2]}")
def cut(request, source, public_manifest, public_cache_dir, tmp_path):
    case, file, kept = request.param
    if case == 13:
        source = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    return case, *cut_recording(source, tmp_path, case, file, kept)


def assert_samples(actual, expected):
    assert actual.dtype == expected.dtype == np.float32
    np.testing.assert_array_equal(actual.view(np.uint32), expected.view(np.uint32))


def test_signal(backend, cut):
    case, path, blocks, channels, messages = cut
    report = backend.signal_report(path)
    assert not report.error
    assert report.warnings == messages
    assert report.channels == channels
    assert report.lengths == [b.shape[1] for b in blocks]
    assert report.sizes == [b.nbytes + (4 * b.shape[1] if channels[1] else 0) for b in blocks]
    expected = np.concatenate(blocks, axis=1) if blocks else np.empty((0, 0), np.float32)
    assert_samples(report.data, expected)
    if case in (3, 6):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            eeg = backend.mff_import(path)
        assert (eeg["nbchan"], eeg["pnts"]) == (264, 3488)


def test_no_eeg_block(request, source, tmp_path):
    if "python" not in request.config._mff_backends:
        pytest.skip("Python import error for an incomplete first EEG header")
    path, *_ = cut_recording(source, tmp_path, 10, 1, 10)
    with pytest.warns(UserWarning, match="header of block 1"):
        with pytest.raises(ValueError, match=r"signal1\.bin.*no complete block"):
            PythonBackend().mff_import(path)


def test_signal_parity(request, cut, source, tmp_path):
    if set(request.config._mff_backends) != {"matlab", "python"}:
        pytest.skip("Cross reads require both backends")
    matlab = request.getfixturevalue("matlab_backend")
    python = PythonBackend()
    case, path, *_ = cut
    other = shutil.copytree(path, tmp_path / "python" / path.name)
    a, b = matlab.signal_report(path), python.signal_report(other)
    assert not a.error and not b.error
    assert (a.warnings, a.lengths, a.sizes, a.channels) == (b.warnings, b.lengths, b.sizes, b.channels)
    assert_samples(a.data, b.data)
    if case in (3, 6):
        def compare(left, right):
            x = matlab.mff_import(left)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                y = python.mff_import(right)
            assert_samples(x["data"], y["data"])
            return eeg_compare_lines(parity_dataset(x), parity_dataset(y))

        reference = compare(recording(source, tmp_path, "reference"),
                            recording(source, tmp_path / "python", "reference"))
        assert compare(path, other) == reference


def test_matlab_issue79(matlab_backend, source, tmp_path):
    matlab_backend.eng.mfftest_issue79(str(source), str(tmp_path), nargout=1)
