"""Port of mff_createmff.m: create an empty MFF bundle directory and Contents metadata."""

from __future__ import annotations

import os
from pathlib import Path


def mff_createmff(mff_uri: str | os.PathLike[str]) -> None:
    """Create ``mff_uri`` folder with ``Contents/Info.plist`` and ``Contents/PkgInfo``."""
    folder = Path(mff_uri)
    contents = folder / "Contents"
    contents.mkdir(parents=True, exist_ok=True)
    info_plist = contents / "Info.plist"
    pkg_info = contents / "PkgInfo"
    if not info_plist.exists():
        info_plist.write_bytes(b"")
    if not pkg_info.exists():
        pkg_info.write_bytes(b"MFFrNETs")
