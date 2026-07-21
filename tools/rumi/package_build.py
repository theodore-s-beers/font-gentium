#!/usr/bin/env python3
"""Package separately installable GentiRumi fonts from a Smith build."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

RUMI_CODEPOINTS = set(range(0x10E60, 0x10E7F))
NOTO_COPYRIGHT = (
    "Copyright 2022 The Noto Project Authors (https://github.com/notofonts/symbols)"
)
IDENTITY_NAME_IDS = {1, 3, 4, 6, 16, 21}


def output_filename(filename: str) -> str:
    return filename.replace("GentiumBook", "GentiRumiBook").replace(
        "Gentium", "GentiRumi"
    )


def render_font(path: Path) -> bytes:
    font = TTFont(path, lazy=True)
    try:
        cmap = font.getBestCmap()
        if cmap is None:
            raise ValueError(f"{path} does not contain a usable Unicode cmap")
        missing = RUMI_CODEPOINTS - set(cmap)
        if missing:
            formatted = ", ".join(f"U+{codepoint:05X}" for codepoint in sorted(missing))
            raise ValueError(f"{path} is missing Rumi characters: {formatted}")

        records = [(record.nameID, record.toUnicode()) for record in font["name"].names]
        identity_names = {
            value for name_id, value in records if name_id in IDENTITY_NAME_IDS
        }
        if not identity_names or any(
            "GentiRumi" not in value for value in identity_names
        ):
            raise ValueError(f"{path} has an unexpected user-facing font identity")
        if any("Gentium" in value for value in identity_names):
            raise ValueError(f"{path} retains a Reserved Font Name in its identity")
        if not any(NOTO_COPYRIGHT in value for _name_id, value in records):
            raise ValueError(f"{path} does not contain the Noto copyright notice")
    finally:
        font.close()
    return path.read_bytes()


def supporting_files(repository: Path) -> dict[str, bytes]:
    notes = """GentiRumi experimental build

GentiRumi is a modified, separately named build derived from Gentium. It adds
the Unicode Rumi Numeral Symbols block using outlines adapted from Noto Sans
Symbols 2 v2.008. It is not an official SIL Global, Gentium, or Noto release.

The font software remains licensed under the SIL Open Font License 1.1. See
OFL.txt for the license, copyright notices, and Reserved Font Names.
"""
    return {
        "OFL.txt": (repository / "OFL.txt").read_bytes(),
        "BUILD-NOTES.txt": notes.encode("utf-8"),
    }


def expected_files(repository: Path, input_directory: Path) -> dict[str, bytes]:
    fonts = sorted(input_directory.glob("Gentium*.ttf"))
    if not fonts:
        raise ValueError(f"no built Gentium TTFs found in {input_directory}")
    files: dict[str, bytes] = {}
    for path in fonts:
        filename = output_filename(path.name)
        if filename in files:
            raise ValueError(f"multiple build artifacts map to {filename}")
        files[filename] = render_font(path)
    files.update(supporting_files(repository))
    return files


def main() -> int:
    repository = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=repository / "results")
    parser.add_argument(
        "--output", type=Path, default=repository / "results" / "gentirumi"
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--write", action="store_true", help="write renamed fonts")
    action.add_argument("--check", action="store_true", help="verify renamed fonts")
    arguments = parser.parse_args()

    files = expected_files(repository, arguments.input)
    changed = []
    for filename, expected in files.items():
        path = arguments.output / filename
        if not path.exists() or path.read_bytes() != expected:
            changed.append(path)
    extras = (
        {
            path
            for path in arguments.output.iterdir()
            if path.is_file() and path.name not in files
        }
        if arguments.output.is_dir()
        else set()
    )

    if arguments.check:
        if changed or extras:
            messages = [*(f"out of date: {path}" for path in changed)]
            messages.extend(f"unexpected: {path}" for path in sorted(extras))
            print("\n".join(messages), file=sys.stderr)
            return 1
        print(f"verified {len(files) - 2} GentiRumi fonts in {arguments.output}")
        return 0
    if not arguments.write:
        print(f"dry run: {len(files) - 2} fonts, {len(changed)} files to update")
        print("pass --write to create the separately installable GentiRumi build")
        return 0

    arguments.output.mkdir(parents=True, exist_ok=True)
    for filename, content in files.items():
        (arguments.output / filename).write_bytes(content)
    if extras:
        print(
            "warning: unrelated files remain in output: " + ", ".join(map(str, extras))
        )
    print(f"wrote {len(files) - 2} GentiRumi fonts to {arguments.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
