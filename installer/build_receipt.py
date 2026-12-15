"""Describe the unsigned candidate and selected build inputs, without publishing."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import struct


ROOT = Path(__file__).resolve().parents[1]
RECIPE_FILES = (
    "requirements.txt",
    "requirements-build.txt",
    "build_installer.bat",
    "CAUnpacker.spec",
    "CAUnpackerUpdater.spec",
    "installer/ca-unpacker.iss",
    ".github/workflows/build-installer.yml",
)


def file_receipt(path: Path) -> dict:
    with path.open("rb") as stream:
        byte_count = os.fstat(stream.fileno()).st_size
        if byte_count == 0:
            raise ValueError(f"Expected nonempty file: {path.name}")
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"sha256": digest, "bytes": byte_count}


def build_receipt(version: str, compiler: Path, candidate: Path) -> dict:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected a numeric major.minor.patch application version")
    packages = sorted(
        (
            {"name": dist.metadata["Name"], "version": dist.version}
            for dist in importlib.metadata.distributions()
            if dist.metadata["Name"] and dist.version
        ),
        key=lambda item: (item["name"].casefold(), item["version"]),
    )
    return {
        "schema_version": 1,
        "app_version": version,
        "candidate": file_receipt(candidate),
        "inno_compiler": file_receipt(compiler),
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "bits": struct.calcsize("P") * 8,
        },
        "host": {"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
        "packages": packages,
        "recipe_files": {name: file_receipt(ROOT / name) for name in RECIPE_FILES},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.dumps(build_receipt(args.version, args.compiler, args.candidate), sort_keys=True, indent=2)
    if args.output is None:
        print(payload)
    else:
        args.output.write_text(payload + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
