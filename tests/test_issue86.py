"""Recorded events should follow the samples when the first trial starts late."""

import json
import os
from pathlib import Path
import re
import shutil

import numpy as np
import pytest

from tests.conftest import ensure_public_mff_folder


def _delay(folder, gap):
    # Categories list trial 2 first. Identify each segment by its original start.
    for name in ("epochs.xml", "categories.xml"):
        path = folder / name
        text = path.read_text()
        offset = 400000

        def shift(match):
            nonlocal offset
            if match[1] == "beginTime":
                offset = 400000 + (gap if int(match[2]) == 1200000 else 0)
            return f"<{match[1]}>{int(match[2]) + offset}"

        path.write_text(re.sub(r"<(beginTime|endTime|evtBegin|evtEnd)>(\d+)", shift, text))

    info = folder / "info.xml"
    info.write_text(info.read_text().replace("16:24:33.641960", "16:24:33.241960"))
    if gap:
        for path in folder.glob("Events_*.xml"):
            path.write_text(path.read_text().replace("16:24:35.044920", "16:24:35.444920"))


@pytest.mark.parametrize("gap", [0, 400000])
def test_late_first_trial(backend, tmp_path, gap):
    manifest = json.loads(Path(__file__).with_name("data").joinpath("testmff_files.json").read_text())
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "eeglab_mffio" / "eeglab"
    source = ensure_public_mff_folder("testmff.mff", manifest, cache)
    reference = shutil.copytree(source, tmp_path / "reference.mff")
    late = shutil.copytree(source, tmp_path / "late.mff")
    _delay(late, gap)

    ref = backend.mff_import(reference)
    eeg = backend.mff_import(late)
    np.testing.assert_array_equal(eeg["data"], ref["data"])
    for key in ("xmin", "pnts", "trials"):
        assert eeg[key] == ref[key]

    events = eeg["event"]
    for key in ("type", "epoch"):
        assert [e[key] for e in events] == [e[key] for e in ref["event"]]
    # Converting dates through fractional days introduces sub-sample rounding.
    np.testing.assert_allclose(
        [e["latency"] for e in events], [e["latency"] for e in ref["event"]], atol=0.01, rtol=0
    )
    selected = [e for e in events if e["type"] in ("stm+", "resp")]
    assert [e["type"] for e in selected] == ["stm+", "resp", "stm+"]
    assert [e["epoch"] for e in selected] == [1, 1, 2]
    np.testing.assert_allclose([e["latency"] for e in selected], [50.99, 242.24, 350.74], atol=0.01, rtol=0)
