"""Round-trip import -> export -> reimport tests across all 63 MFF files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tests.conftest import (
    RoundtripRecord,
    record_roundtrip_result,
    require_mff_file,
)
from tests.eeg_compare import (
    eeg_compare,
    eeg_compare_lines,
    matlab_isequal,
    parse_matlab_compare_output,
)
from tests.mff_files import (
    ALWAYS_EXPECTED,
    AVERAGE,
    CLOCK,
    MFF_FILES,
    PNS_LOSS,
    REFERENCE_TYPE,
    RELATIVE,
    TRACK,
    MffTestCase,
)
from tests.test_mff_files_list import DIARY_PATH, parse_baseline_diary


@pytest.fixture(scope="session")
def baseline():
    return parse_baseline_diary(DIARY_PATH.read_text("utf-8"))


class KnownExportDefect(AssertionError):
    """Raised only after the parity checks have passed."""


def export_defects(case: MffTestCase) -> list[str]:
    reasons = set(case.expected.values())
    defects = []
    if TRACK in reasons:
        defects.append("#65 exported tracks share a name")
    if AVERAGE in reasons:
        defects.append("#66 single epoch loses its time origin")
    if RELATIVE in reasons or CLOCK in reasons:
        defects.append("#67 event timing metadata lost")
    if PNS_LOSS in reasons:
        defects.append("#68 auxiliary channel lost")
    if case.etc.get("layout") == REFERENCE_TYPE:
        defects.append("#71 reference sensor type lost")
    return defects


def roundtrip_case(case):
    defects = export_defects(case)
    if not defects:
        return case
    return pytest.param(
        case,
        marks=pytest.mark.xfail(
            strict=True, raises=KnownExportDefect, reason=", ".join(defects)
        ),
    )


def check_export_defects(case, eeg1, eeg2, diff_messages):
    """Check every expected symptom before allowing a strict xfail."""
    reasons = set(case.expected.values())
    if TRACK in reasons:
        assert any(line.startswith('Event fields "name" ') for line in diff_messages)
    if AVERAGE in reasons:
        assert eeg1["xmin"] != eeg2["xmin"]
    if PNS_LOSS in reasons:
        assert eeg1["nbchan"] == eeg2["nbchan"] + 1
    if RELATIVE in reasons:
        assert any(np.any(ev["relativebegintime"]) for ev in eeg1["event"])
        assert not any(np.any(ev["relativebegintime"]) for ev in eeg2["event"])
    if CLOCK in reasons:
        assert any(np.size(ev["clockstarttime"]) for ev in eeg1["event"])
        assert all("clockstarttime" not in ev for ev in eeg2["event"])
    if case.etc.get("layout") == REFERENCE_TYPE:
        before, after = (eeg["etc"]["layout"] for eeg in (eeg1, eeg2))
        assert matlab_isequal({**before, "sensors": after["sensors"]}, after)
        changes = []
        for old, new in zip(before["sensors"], after["sensors"], strict=True):
            assert matlab_isequal({**old, "type": new["type"]}, new)
            if old["type"] != new["type"]:
                changes.append((old["type"], new["type"]))
        assert changes == [(1, 0)]

    defects = export_defects(case)
    if defects:
        raise KnownExportDefect(", ".join(defects))


@pytest.mark.parametrize(
    "case",
    [roundtrip_case(c) for c in MFF_FILES],
    ids=[f"{c.index:02d}_{Path(c.file).name}" for c in MFF_FILES],
)
def test_mff_roundtrip(
    case: MffTestCase,
    baseline,
    backend: Any,
    data_root: Path | None,
    tmp_path: Path,
    request: pytest.FixtureRequest,
) -> None:
    in_path = require_mff_file(data_root, case.file)
    out_path = tmp_path / f"testexport_{case.index}.mff"

    matlab_txt = ""
    if backend.name == "matlab":
        stage, msg, matlab_txt, eeg1, eeg2 = backend.roundtrip_with_matlab_compare(
            in_path,
            out_path,
            tmp_path,
        )
    else:
        stage = "import"
        msg = ""
        eeg1 = None
        eeg2 = None
        try:
            eeg1 = backend.mff_import(in_path)
            stage = "export"
            backend.mff_export(eeg1, out_path)
            stage = "reimport"
            eeg2 = backend.mff_import(out_path)
            stage = "done"
        except Exception as exc:
            msg = str(exc)

    if stage != "done":
        imported_col = "ERROR" if stage == "import" else "yes"
        exported_col = "no" if stage == "import" else ("ERROR" if stage == "export" else "yes")
        reimported_col = "ERROR" if stage == "reimport" else "no"
        expected_ok = (
            case.expected_error is not None
            and case.expected_error[0] == stage
            and case.expected_error[1] == msg
        )
        status_label = (
            f"expected error ({stage})"
            if expected_ok
            else f"UNEXPECTED ERROR ({stage})"
        )
        if case.unresolved:
            status_label += " [unresolved]"
        record_roundtrip_result(
            request.config,
            backend.name,
            RoundtripRecord(
                index=case.index,
                file=case.file,
                imported=imported_col,
                exported=exported_col,
                reimported=reimported_col,
                differences=[f"{stage} error: {msg.splitlines()[0] if msg else 'unknown'}"],
                expected_status=status_label,
            ),
        )
        assert case.expected_error is not None, (
            f"File #{case.index} ({case.file}) failed unexpectedly at {stage}: {msg}"
        )
        exp_stage, exp_msg = case.expected_error
        assert stage == exp_stage, (
            f"File #{case.index} ({case.file}) failed at stage {stage!r}, expected {exp_stage!r}: {msg}"
        )
        assert exp_msg == msg, (
            f"File #{case.index} ({case.file}) error {msg!r} did not match {exp_msg!r}"
        )
        return

    assert eeg1 is not None and eeg2 is not None
    diffs = eeg_compare(eeg1, eeg2)
    diff_messages = [d.message for d in diffs]
    expected_map = {**ALWAYS_EXPECTED, **case.expected}

    unexpected = [m for m in diff_messages if m not in expected_map]
    missing_expected = [m for m in expected_map if m not in diff_messages]

    before, after = eeg1["etc"], eeg2["etc"]
    etc_keys = {
        key for key in before.keys() | after.keys()
        if key not in before or key not in after or not matlab_isequal(before[key], after[key])
    }
    matlab_lines = parse_matlab_compare_output(matlab_txt, info_note=case.info)
    python_lines = eeg_compare_lines(eeg1, eeg2)
    diary_lines = baseline[case.index - 1]["lines"]
    if backend.name == "matlab" and python_lines != matlab_lines:
        expected_col = "NO (Python and MATLAB comparison lines differ)"
    elif python_lines != diary_lines:
        expected_col = "NO (comparison differs from the diary)"
    elif etc_keys != set(case.etc):
        expected_col = f"NO (changed etc keys: {sorted(etc_keys)})"
    elif not unexpected and not missing_expected and case.expected_error is None:
        reasons = sorted(set(case.expected.values()))
        if not reasons:
            expected_col = "yes (folder renamed)"
        elif case.unresolved:
            expected_col = "unresolved: " + "; ".join(reasons)
        else:
            expected_col = "yes: " + "; ".join(reasons)
    else:
        expected_col = "NO (verdict mismatch)"

    record_roundtrip_result(
        request.config,
        backend.name,
        RoundtripRecord(
            index=case.index,
            file=case.file,
            imported="yes",
            exported="yes",
            reimported="yes",
            differences=diff_messages,
            expected_status=expected_col,
        ),
    )

    assert case.expected_error is None, (
        f"File #{case.index} ({case.file}) succeeded, expected error {case.expected_error!r}"
    )

    # 1. On the MATLAB backend, Python eeg_compare lines (OK lines included) must equal private/eeg_compare.m.
    if backend.name == "matlab":
        assert python_lines == matlab_lines, (
            f"eeg_compare parity mismatch on file #{case.index} ({case.file}):\n"
            f"  Python: {python_lines}\n"
            f"  MATLAB: {matlab_lines}"
        )

    # Keep ordering and repeated lines, including the event and epoch field warnings.
    assert python_lines == diary_lines

    # 2. Differences must match ALWAYS_EXPECTED + case.expected exactly.
    assert not unexpected and not missing_expected, (
        f"Verdict mismatch on file #{case.index} ({case.file}):\n"
        f"  unexpected differences: {unexpected}\n"
        f"  missing expected diffs: {missing_expected}\n"
        f"  details: {[(d.message, d.detail) for d in diffs]}"
    )

    assert etc_keys == set(case.etc)
    check_export_defects(case, eeg1, eeg2, diff_messages)
