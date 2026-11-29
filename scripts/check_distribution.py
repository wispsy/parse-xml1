from __future__ import annotations

import argparse
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and verify parse-xml1 distributions.")
    parser.add_argument("--tag", default="")
    parser.add_argument("--output-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    if args.tag and args.tag != f"v{version}":
        raise SystemExit("Release tag must match the package version.")

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        ["uv", "build", "--no-sources", "--out-dir", str(output_dir)],
        check=True,
    )
    wheels = sorted(output_dir.glob(f"parse_xml1-{version}-*.whl"))
    sdists = sorted(output_dir.glob(f"parse_xml1-{version}.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise SystemExit(f"Expected exactly one parse-xml1 {version} wheel and source archive.")

    with zipfile.ZipFile(wheels[0]) as wheel:
        names = set(wheel.namelist())
        if "parse_xml1/__init__.py" not in names or "parse_xml1/py.typed" not in names:
            raise SystemExit("Wheel is missing the typed parse_xml1 package.")
        metadata_name = next(name for name in names if name.endswith(".dist-info/METADATA"))
        metadata = wheel.read(metadata_name).decode("utf-8")
        if "Name: parse-xml1\n" not in metadata or "Requires-Dist:" in metadata:
            raise SystemExit("Wheel metadata has an unexpected name or runtime dependency.")

    with tarfile.open(sdists[0], "r:gz") as sdist:
        names = {member.name for member in sdist.getmembers()}
        for expected in ("pyproject.toml", "docs/api.md", "tests/test_parser.py", "src/parse_xml1/py.typed"):
            if not any(name.endswith("/" + expected) for name in names):
                raise SystemExit(f"Source archive is missing {expected}.")

    with tempfile.TemporaryDirectory(prefix="parse-xml1-install-") as target:
        subprocess.run(
            ["uv", "pip", "install", "--python", sys.executable, "--no-deps", "--target", target, str(wheels[0])],
            check=True,
        )
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "import parse_xml1; "
                "assert parse_xml1.parse('<root/>').root.name == 'root'",
                target,
            ],
            check=True,
        )

    print(f"Verified {wheels[0].name} and {sdists[0].name}")


if __name__ == "__main__":
    main()
