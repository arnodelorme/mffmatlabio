"""Offline checks for tests/mff_files.py, test_mff_files.m, and the baseline diary."""

from __future__ import annotations

from pathlib import Path
import re
import tomllib

import pytest

import eeglab_mffio
from tests.eeg_compare import parse_matlab_compare_output
from tests.mff_files import ALWAYS_EXPECTED, MFF_FILES

REPO_ROOT = Path(__file__).resolve().parent.parent
MATLAB_SCRIPT = REPO_ROOT / "test_mff_files.m"
PLUGIN_M = REPO_ROOT / "eegplugin_mffmatlabio.m"
PYPROJECT = REPO_ROOT / "pyproject.toml"
DIARY_PATH = REPO_ROOT / "tests" / "data" / "matlab_baseline_diary.txt"


def parse_test_mff_files_script(script_text: str) -> list[tuple[str, str | None]]:
    """Parse ``inputFilenames`` entries (file, info) in order from ``test_mff_files.m``."""
    entries: list[list[str | None]] = []
    file_re = re.compile(
        r"inputFilenames\(end\+1\)\.file\s*=\s*'((?:''|[^'])*)'\s*;"
    )
    info_re = re.compile(
        r"inputFilenames\(end\)\.info\s*=\s*'((?:''|[^'])*)'\s*;"
    )

    for raw_line in script_text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("%") or not stripped:
            continue
        m_file = file_re.search(raw_line)
        if m_file:
            file_val = m_file.group(1).replace("''", "'")
            entries.append([file_val, None])
        m_info = info_re.search(raw_line)
        if m_info and entries:
            # Make sure the info assignment is not commented out before it
            before = raw_line[: m_info.start()]
            if "%" not in before:
                info_val = m_info.group(1).replace("''", "'")
                entries[-1][1] = info_val

    return [(str(f), i) for f, i in entries]


def parse_baseline_diary(diary_text: str) -> list[dict[str, object]]:
    """Parse ``tests/data/matlab_baseline_diary.txt`` into per-file verdicts."""
    blocks = diary_text.split("-------------------------")
    parsed: list[dict[str, object]] = []
    header_re = re.compile(
        r"File number\s+(\d+)\s*\r?\nComparing reimported file\s+(.+)"
    )

    for block in blocks[1:]:
        match = header_re.search(block)
        if not match:
            continue
        file_num = int(match.group(1))
        file_name = match.group(2).strip()
        body = block[match.end() :].strip("\r\n")
        case = MFF_FILES[file_num - 1]
        lines = parse_matlab_compare_output(
            body,
            include_ok=True,
            info_note=case.info,
        )
        ok_markers = {
            "All channel coordinates are OK",
            "All channel labels are OK",
            "All events OK (empty)",
            "All other events OK (unless warning above)",
            "All epoch and all epoch fields are OK",
        }
        has_compare_markers = any(
            ln in ok_markers
            or ln.startswith("Field ")
            or ln == "Different numbers of channels"
            or ln == "Different numbers of events"
            or ln == "Different numbers of epochs"
            for ln in lines
        )
        diff_lines = [ln for ln in lines if ln not in ok_markers]
        parsed.append(
            {
                "index": file_num,
                "file": file_name,
                "is_error": not has_compare_markers,
                "diff_lines": diff_lines,
                "raw_body": body.strip(),
            }
        )
    return parsed


def test_version_matches_across_package_and_matlab_plugin() -> None:
    pyproject = tomllib.loads(PYPROJECT.read_text("utf-8"))
    py_ver = pyproject["project"]["version"]
    assert py_ver == eeglab_mffio.__version__

    m_text = PLUGIN_M.read_text("utf-8")
    match = re.search(r"versionstr\s*=\s*'([^']+)'", m_text)
    assert match is not None
    assert match.group(1) == py_ver == "5.1"


def test_mff_files_list_matches_matlab_script() -> None:
    parsed = parse_test_mff_files_script(MATLAB_SCRIPT.read_text("utf-8"))
    assert len(parsed) == 63
    assert len(MFF_FILES) == 63

    for idx, (case, (script_file, script_info)) in enumerate(
        zip(MFF_FILES, parsed), start=1
    ):
        assert case.index == idx
        assert case.file == script_file
        assert case.info == script_info


def test_expected_reasons_are_substantive() -> None:
    banned = {"", "it is in the diary", "diary", "baseline"}
    for line, reason in ALWAYS_EXPECTED.items():
        assert line.strip()
        assert reason.strip().lower() not in banned

    for case in MFF_FILES:
        for line, reason in case.expected.items():
            assert line.strip()
            assert reason.strip().lower() not in banned, (
                f"File #{case.index} ({case.file}) has non-substantive reason {reason!r} for {line!r}"
            )


def test_diary_parser_unit() -> None:
    sample_diary = (
        "-------------------------\n"
        "File number 1\n"
        "Comparing reimported file MFF_Files/Bugs/RHYM_MFF_issue19/AA_1756.mff\n"
        "Field setname differs\n"
        "All channel coordinates are OK\n"
        "All channel labels are OK\n"
        "All events OK (empty)\n"
        "-------------------------\n"
        "File number 8\n"
        "Comparing reimported file MFF_Files/Grand Average Multiple Subjects/GNG_F_Day_1_GAve.mff\n"
        "Field setname differs\n"
        "Field etc differs\n"
        "All channel coordinates are OK\n"
        "All channel labels are OK\n"
        "All events OK (empty)\n"
        "Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)\n"
        "Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)\n"
    )
    entries = parse_baseline_diary(sample_diary)
    assert len(entries) == 2
    assert entries[0]["is_error"] is False
    assert entries[0]["diff_lines"] == ["Field setname differs"]
    assert entries[1]["diff_lines"] == ["Field setname differs", "Field etc differs"]


def test_baseline_diary_matches_expected_verdicts() -> None:
    if not DIARY_PATH.is_file():
        pytest.skip(
            "tests/data/matlab_baseline_diary.txt is not present yet (requires MFF_TEST_DATA)."
        )

    entries = parse_baseline_diary(DIARY_PATH.read_text("utf-8"))
    assert len(entries) == len(MFF_FILES) == 63

    for case, entry in zip(MFF_FILES, entries):
        assert entry["index"] == case.index
        assert entry["file"] == case.file
        if case.expected_error is not None:
            _stage, err_substr = case.expected_error
            assert entry["is_error"] is True, (
                f"File #{case.index} ({case.file}) succeeded in diary but has expected_error={case.expected_error!r}"
            )
            assert err_substr in str(entry["raw_body"])
        else:
            assert entry["is_error"] is False, (
                f"File #{case.index} ({case.file}) errored in diary: {entry['raw_body']!r}"
            )
            expected_set = set(ALWAYS_EXPECTED.keys()) | set(case.expected.keys())
            actual_set = set(entry["diff_lines"])  # type: ignore[arg-type]
            assert actual_set == expected_set, (
                f"File #{case.index} ({case.file}) diary mismatch:\n"
                f"  only in diary:    {sorted(actual_set - expected_set)}\n"
                f"  only in expected: {sorted(expected_set - actual_set)}"
            )
