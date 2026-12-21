"""FieldTrip File-IO tests (test_single_fileio_file.m and test_mff_files.m fileio targets)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import (
    FileioRecord,
    MatlabBackend,
    record_fileio_result,
    require_mff_file,
)
from tests.eeg_compare import parse_matlab_compare_output
from tests.mff_files import MFF_FILES, SINGLE_FILEIO_FILES, MffTestCase

pytestmark = pytest.mark.fileio


@pytest.mark.parametrize(
    "rel_file",
    SINGLE_FILEIO_FILES,
    ids=[Path(p).name for p in SINGLE_FILEIO_FILES],
)
def test_single_fileio_file(
    rel_file: str,
    fieldtrip_matlab_backend: MatlabBackend,
    data_root: Path | None,
    tmp_path: Path,
) -> None:
    in_path = require_mff_file(data_root, rel_file)
    out_path = tmp_path / "single_fileio_out.mff"
    ok, msg, _txt = fieldtrip_matlab_backend.run_fileio("single", in_path, out_path)
    assert ok, f"FieldTrip single file roundtrip failed on {rel_file}: {msg}"


class KnownFileioDefect(AssertionError):
    """Only the recorded error for this case and target can xfail."""


def fileio_case(case: MffTestCase, target: str):
    marks = []
    expected_error = None
    if target == "fileio" and case.index in {
        8, 10, 11, 18, 19, 30, 31, 32, 33, 34, 35, 37, 43, 44, 45, 47,
    }:
        reason = "#64 FieldTrip segment count differs from epoch count"
        expected_error = (
            'Error using mff_import (line 238) '
            'The number of "segments" do not match the number of epochs'
        )
    elif case.index in {46, 54, 60, 61, 63} or (
        target == "fileioeeglab" and case.index in {32, 47}
    ):
        reason = "#70 incompatible coordinate dimensions in eeg_compare"
        expected_error = "eeg_compare (line 33): Arrays have incompatible sizes for this operation."
    if expected_error:
        marks.append(pytest.mark.xfail(strict=True, raises=KnownFileioDefect, reason=reason))
    return pytest.param(
        case,
        target,
        expected_error,
        marks=marks,
        id=f"{case.index:02d}_{Path(case.file).name}-{target}",
    )


@pytest.mark.parametrize(
    "case, target, expected_error",
    [fileio_case(c, t) for c in MFF_FILES for t in ("fileio", "fileioeeglab")],
)
def test_mff_files_fileio_targets(
    target: str,
    case: MffTestCase,
    expected_error: str | None,
    fieldtrip_matlab_backend: MatlabBackend,
    data_root: Path | None,
    tmp_path: Path,
    request: pytest.FixtureRequest,
) -> None:
    in_path = require_mff_file(data_root, case.file)
    out_path = tmp_path / f"{target}_{case.index}.mff"
    ok, msg, txt = fieldtrip_matlab_backend.run_fileio(target, in_path, out_path)
    compare_lines = (
        parse_matlab_compare_output(txt, include_ok=True, info_note=case.info)
        if ok
        else []
    )
    record_fileio_result(
        request.config,
        target,
        FileioRecord(
            index=case.index,
            file=case.file,
            ok=ok,
            error=msg,
            compare_lines=compare_lines,
        ),
    )
    if not ok and " ".join(msg.split()) == expected_error:
        raise KnownFileioDefect(msg)
    assert ok, f"FieldTrip target {target!r} failed on file #{case.index} ({case.file}): {msg}"
