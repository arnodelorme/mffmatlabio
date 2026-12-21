"""Pure-Python MFF importer, exporter, and EEGPrep plugin (port of mffmatlabio 5.1)."""

from __future__ import annotations

from eeglab_mffio.mff_createmff import mff_createmff
from eeglab_mffio.mff_decodetime import mff_decodetime
from eeglab_mffio.mff_encodetime import mff_encodetime
from eeglab_mffio.mff_export import mff_export
from eeglab_mffio.mff_exportcategories import mff_exportcategories
from eeglab_mffio.mff_exportcoordinates import mff_exportcoordinates
from eeglab_mffio.mff_exportepochs import mff_exportepochs
from eeglab_mffio.mff_exportevents import mff_exportevents
from eeglab_mffio.mff_exportinfo import mff_exportinfo
from eeglab_mffio.mff_exportinfon import mff_exportinfon
from eeglab_mffio.mff_exportpnsset import mff_exportpnsset
from eeglab_mffio.mff_exportsensorlayout import mff_exportsensorlayout
from eeglab_mffio.mff_exportsignal import mff_exportsignal
from eeglab_mffio.mff_exportsubject import mff_exportsubject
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
from eeglab_mffio.pop_mffexport import pop_mffexport
from eeglab_mffio.pop_mffimport import pop_mffimport

__version__ = "5.1"

__all__ = [
    "__version__",
    "mff_createmff",
    "mff_decodetime",
    "mff_encodetime",
    "mff_export",
    "mff_exportcategories",
    "mff_exportcoordinates",
    "mff_exportepochs",
    "mff_exportevents",
    "mff_exportinfo",
    "mff_exportinfon",
    "mff_exportpnsset",
    "mff_exportsensorlayout",
    "mff_exportsignal",
    "mff_exportsubject",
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
    "pop_mffexport",
    "pop_mffimport",
]
