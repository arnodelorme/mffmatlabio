"""Tests for the EEGPrep plugin manifest, help pages, and pop_mffimport / pop_mffexport."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
import shutil
from typing import Any

from eegprep import pop_loadset
from eegprep.extension_manifest import parse_plugin_manifest
import numpy as np
from numpy.testing import assert_array_equal

from eeglab_mffio import pop_mffexport, pop_mffimport
from tests.conftest import ensure_public_mff_folder

REPO_ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = REPO_ROOT / "eeglab_mffio"
MANIFEST_PATH = PKG_DIR / "eeglab_plugin.json"


def test_plugin_manifest_targets_and_help_files() -> None:
    assert MANIFEST_PATH.is_file()
    raw = json.loads(MANIFEST_PATH.read_text("utf-8"))
    manifest = parse_plugin_manifest(raw, package="eeglab_mffio", root=PKG_DIR)
    assert manifest.name == "mffio"
    assert len(manifest.functions) == 2

    by_name = {fn.name: fn for fn in manifest.functions}
    assert set(by_name) == {"pop_mffimport", "pop_mffexport"}
    assert by_name["pop_mffimport"].menu == ("File", "Import data")
    assert by_name["pop_mffimport"].label == "Import Magstim/EGI .mff file"
    assert by_name["pop_mffimport"].kind == "import"
    assert by_name["pop_mffexport"].menu == ("File", "Export")
    assert by_name["pop_mffexport"].label == "Export Magstim/EGI .mff file"
    assert by_name["pop_mffexport"].kind == "export"

    for fn in manifest.functions:
        help_file = PKG_DIR / fn.help_path
        assert help_file.is_file() and help_file.stat().st_size > 0
        mod = importlib.import_module(fn.module)
        target = getattr(mod, fn.attr)
        assert callable(target)


def test_pop_mffimport_and_pop_mffexport_on_public_file(
    public_manifest: dict[str, Any],
    public_cache_dir: Path,
    tmp_path: Path,
) -> None:
    cached = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    src = shutil.copytree(cached, tmp_path / "50% O'Brien.mff")

    eeg, com_in = pop_mffimport(src, typefield=["code", "label"], return_com=True)
    assert eeg["saved"] == "justloaded"
    assert len(eeg["urevent"]) == len(eeg["event"])
    # Import uses MATLAB vararg2str. Export passes the filename straight to sprintf.
    escaped = str(src).replace("\\", "\\\\").replace("%", "%%").replace("'", "''")
    assert com_in == f"EEG = pop_mffimport({{'{escaped}'}},{{'code','label'}},0,0);"
    assert com_in in eeg["history"]

    out_mff = tmp_path / "50% exported.mff"
    eeg_ret, com_out = pop_mffexport(eeg, out_mff, return_com=True)
    assert eeg_ret is eeg
    assert com_out == f"pop_mffexport(EEG, '{out_mff}');"
    assert (out_mff / "signal1.bin").is_file()

    eeg2 = pop_mffimport(out_mff)
    assert_array_equal(np.asarray(eeg2["data"], dtype=np.float32), np.asarray(eeg["data"], dtype=np.float32))

    # List of files returns a list of datasets.
    multi, com_multi = pop_mffimport([src, out_mff], return_com=True)
    assert isinstance(multi, list) and len(multi) == 2
    assert com_multi.startswith("EEG = pop_mffimport({")


def test_pop_mffimport_savedata(public_manifest, public_cache_dir, tmp_path):
    cached = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    source = shutil.copytree(cached, tmp_path / cached.name)
    eeg = pop_mffimport(source, savedata=1)
    again = pop_loadset(str(source.with_suffix(".set")))
    assert_array_equal(eeg["data"], again["data"])
    assert [event["urevent"] for event in again["event"]] == list(range(len(eeg["event"])))
