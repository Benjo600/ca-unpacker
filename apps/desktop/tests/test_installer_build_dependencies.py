"""Both unsigned Windows build entry points must use the same packager pins."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]


def test_windows_build_entry_points_share_exact_packager_versions():
    requirements = (ROOT / "requirements-build.txt").read_text(encoding="utf-8")
    inputs = [line.strip() for line in requirements.splitlines()
              if line.strip() and not line.lstrip().startswith("#")]
    assert "-r requirements.txt" in inputs
    for distribution in ("pyinstaller", "pyinstaller-hooks-contrib"):
        matches = [line for line in inputs
                   if re.match(rf"^{distribution}(?=[^\w-]|$)", line, re.IGNORECASE)]
        assert len(matches) == 1
        assert re.fullmatch(rf"{distribution}==\d+(?:\.\d+){{1,2}}", matches[0])

    for filename in ("build_installer.bat", ".github/workflows/build-installer.yml"):
        commands = [line for line in (ROOT / filename).read_text(encoding="utf-8").splitlines()
                    if "-m pip install " in line and "requirements-dev.txt" not in line]
        assert len(commands) == 1, filename
        assert re.search(r"-r requirements-build\.txt\s*$", commands[0]), filename
