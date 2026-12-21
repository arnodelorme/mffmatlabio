"""Port of pop_mffexport.m: export an EEGPrep dataset to an EGI MFF folder."""

from __future__ import annotations

import os
from typing import Any

from eeglab_mffio.mff_export import mff_export
from eeglab_mffio.mff_importkeys import _matlab_str2str


def pop_mffexport(
    EEG: dict[str, Any],
    filename: str | os.PathLike[str],
    *,
    return_com: bool = False,
) -> Any:
    """Export ``EEG`` to an EGI ``.mff`` folder and return the MATLAB history string."""
    file_str = str(filename)
    mff_export(EEG, file_str)
    com = f"pop_mffexport(EEG, {_matlab_str2str(file_str)});"
    return (EEG, com) if return_com else com
