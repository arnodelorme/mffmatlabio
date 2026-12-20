"""Stop a release when the requested, Python and MATLAB versions disagree."""

import pathlib
import re
import sys
import tomllib


def main(raw_version: str) -> int:
    wanted = raw_version.strip().removeprefix("v")
    if not wanted:
        print("Usage: python .github/check_version.py <version>")
        return 1

    path = pathlib.Path("pyproject.toml")
    if not path.is_file():
        print("No pyproject.toml at the root of the repository.")
        return 1
    project = tomllib.loads(path.read_text("utf-8"))["project"]
    versions = {"requested": wanted, "pyproject.toml": project["version"]}

    plugins = sorted(pathlib.Path(".").glob("eegplugin_*.m"))
    if not plugins:
        print("No eegplugin_<name>.m file at the root of the repository.")
        return 1
    for m_file in plugins:
        text = m_file.read_text("utf-8", errors="replace")
        found = re.search(r"^\s*(?:versionstr|vers)\s*=\s*'[^']*?(\d+(?:\.\d+)*)'", text, re.M)
        if found is None:
            print(f"No version found in {m_file.name} (expected versionstr = '<version>';).")
            return 1
        versions[m_file.name] = found.group(1)

    for where, version in versions.items():
        print(f"{where}: {version}")
    if len(set(versions.values())) != 1:
        print("The versions differ: nothing is published. Set the same version everywhere, then run again.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) == 2 else ""))
