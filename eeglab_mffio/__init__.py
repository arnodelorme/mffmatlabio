"""Pure-Python MFF importer, exporter, and EEGPrep plugin (port of mffmatlabio 5.1)."""

from __future__ import annotations

from eeglab_mffio.mff_decodetime import mff_decodetime
from eeglab_mffio.mff_encodetime import mff_encodetime
from eeglab_mffio.mff_import import mff_import
from eeglab_mffio.mff_importcategories import mff_importcategories
from eeglab_mffio.mff_importcoordinates import mff_importcoordinates
from eeglab_mffio.mff_importepochs import mff_importepochs
from eeglab_mffio.mff_importevents import mff_importevents
from eeglab_mffio.mff_importinfo import mff_importinfo
from eeglab_mffio.mff_importinfon import mff_importinfon
from eeglab_mffio.mff_importkeys import mff_importkeys
from eeglab_mffio.mff_importpnsset import mff_importpnsset
from eeglab_mffio.mff_importsensorlayout import mff_importsensorlayout
from eeglab_mffio.mff_importsignal import mff_importsignal
from eeglab_mffio.mff_importsubject import mff_importsubject

__version__ = "5.1"

__all__ = [
    "__version__",
    "mff_decodetime",
    "mff_encodetime",
    "mff_import",
    "mff_importcategories",
    "mff_importcoordinates",
    "mff_importepochs",
    "mff_importevents",
    "mff_importinfo",
    "mff_importinfon",
    "mff_importkeys",
    "mff_importpnsset",
    "mff_importsensorlayout",
    "mff_importsignal",
    "mff_importsubject",
]
