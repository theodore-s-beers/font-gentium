#!/usr/bin/env python3
"""Extract Rumi SVGs from the OFL-licensed Noto Sans Symbols 2 source."""

from __future__ import annotations

import argparse
import csv
import io
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

FIRST_CODEPOINT = 0x10E60
LAST_CODEPOINT = 0x10E7E
BASELINE = 850
PINNED_VERSION = "2.008"
PINNED_COMMIT = "25b00f0d3f40873a005287514ba2a48558655314"
SOURCE_URL = "https://github.com/notofonts/symbols"
LAYER_ID = "6E183CFB-E55F-4C96-8804-AC4D4AF4B24B"
NODE = re.compile(r"\((-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?),([a-z]+)\)")
CONTOUR = re.compile(r"\{\s*closed = 1;\s*nodes = \((.*?)\);\s*\}", re.DOTALL)
WIDTH = re.compile(r"\bwidth = (\d+(?:\.\d+)?);")
UNICODE = re.compile(r"\bunicode = (\d+);")


@dataclass(frozen=True)
class Point:
    x: float
    y: float
    kind: str


@dataclass(frozen=True)
class Glyph:
    codepoint: int
    source_name: str
    width: float
    contours: tuple[tuple[Point, ...], ...]


def formatted(value: float) -> str:
    return str(int(value)) if value.is_integer() else f"{value:g}"


def source_filename(codepoint: int) -> str:
    name = f"u{codepoint:X}"
    return (
        "".join(
            character + "_" if character.isupper() else character for character in name
        )
        + ".glyph"
    )


def load_glyph(path: Path, codepoint: int) -> Glyph:
    text = path.read_text(encoding="utf-8")
    unicode_match = UNICODE.search(text)
    width_match = WIDTH.search(text)
    if unicode_match is None or int(unicode_match.group(1)) != codepoint:
        raise ValueError(f"unexpected Unicode value in {path}")
    if width_match is None:
        raise ValueError(f"missing width in {path}")
    if f'layerId = "{LAYER_ID}";' not in text:
        raise ValueError(f"expected Noto Sans Symbols 2 source layer in {path}")

    contours = []
    for node_block in CONTOUR.findall(text):
        points = tuple(
            Point(float(x), float(y), kind) for x, y, kind in NODE.findall(node_block)
        )
        if not points:
            raise ValueError(f"empty contour in {path}")
        contours.append(points)
    if not contours:
        raise ValueError(f"no contours in {path}")
    return Glyph(
        codepoint, f"u{codepoint:X}", float(width_match.group(1)), tuple(contours)
    )


def svg_path(contours: tuple[tuple[Point, ...], ...]) -> str:
    commands = []
    for contour in contours:
        try:
            start_index = next(
                index for index, point in enumerate(contour) if point.kind != "o"
            )
        except StopIteration as error:
            raise ValueError("contour contains no on-curve point") from error
        points = contour[start_index:] + contour[:start_index]
        start = points[0]
        commands.append(f"M {formatted(start.x)} {formatted(BASELINE - start.y)}")
        off_curves: list[Point] = []
        for point in points[1:]:
            if point.kind == "o":
                off_curves.append(point)
            elif point.kind in {"c", "cs"}:
                if len(off_curves) != 2:
                    raise ValueError(
                        "cubic endpoint does not have two off-curve points"
                    )
                controls = " ".join(
                    f"{formatted(control.x)} {formatted(BASELINE - control.y)}"
                    for control in off_curves
                )
                commands.append(
                    f"C {controls} {formatted(point.x)} {formatted(BASELINE - point.y)}"
                )
                off_curves.clear()
            elif point.kind in {"l", "ls"}:
                if off_curves:
                    raise ValueError("line endpoint follows off-curve points")
                commands.append(
                    f"L {formatted(point.x)} {formatted(BASELINE - point.y)}"
                )
            else:
                raise ValueError(f"unsupported Glyphs node type: {point.kind}")

        if off_curves:
            if start.kind not in {"c", "cs"} or len(off_curves) != 2:
                raise ValueError("invalid closing cubic segment")
            controls = " ".join(
                f"{formatted(control.x)} {formatted(BASELINE - control.y)}"
                for control in off_curves
            )
            commands.append(
                f"C {controls} {formatted(start.x)} {formatted(BASELINE - start.y)}"
            )
        commands.append("Z")
    return " ".join(commands)


def render_svg(glyph: Glyph) -> str:
    title = unicodedata.name(chr(glyph.codepoint))
    metadata = (
        f"Extracted from Noto Sans Symbols 2 v{PINNED_VERSION}, commit {PINNED_COMMIT}, "
        f"glyph {glyph.source_name}; Copyright 2022 The Noto Project Authors; SIL OFL 1.1."
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {formatted(glyph.width)} 1000">\n'
        f"  <title>U+{glyph.codepoint:05X} {title}</title>\n"
        f"  <metadata>{metadata}</metadata>\n"
        f'  <path fill="#000" fill-rule="nonzero" d="{svg_path(glyph.contours)}"/>\n'
        "</svg>\n"
    )


def repository_commit(source_repository: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(source_repository), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def expected_files(source_repository: Path) -> dict[str, str]:
    commit = repository_commit(source_repository)
    if commit != PINNED_COMMIT:
        raise ValueError(
            f"expected Noto Sans Symbols 2 v{PINNED_VERSION} commit {PINNED_COMMIT}, found {commit}"
        )
    package = (
        source_repository / "sources" / "NotoSansSymbols2.glyphspackage" / "glyphs"
    )
    files: dict[str, str] = {}
    rows = []
    for codepoint in range(FIRST_CODEPOINT, LAST_CODEPOINT + 1):
        glyph = load_glyph(package / source_filename(codepoint), codepoint)
        filename = f"uni{codepoint:X}.svg"
        files[filename] = render_svg(glyph)
        points = [point for contour in glyph.contours for point in contour]
        rows.append(
            {
                "codepoint": f"U+{codepoint:05X}",
                "unicode_name": unicodedata.name(chr(codepoint)),
                "filename": filename,
                "source_glyph": glyph.source_name,
                "source_advance": formatted(glyph.width),
                "source_min_x": formatted(min(point.x for point in points)),
                "source_max_x": formatted(max(point.x for point in points)),
                "source_min_y": formatted(min(point.y for point in points)),
                "source_max_y": formatted(max(point.y for point in points)),
            }
        )
    manifest = io.StringIO(newline="")
    fieldnames = list(rows[0])
    writer = csv.DictWriter(manifest, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    files["manifest.csv"] = manifest.getvalue()
    license_lines = (
        (source_repository / "OFL.txt").read_text(encoding="utf-8").splitlines()
    )
    files["OFL-NOTO.txt"] = "\n".join(line.rstrip() for line in license_lines) + "\n"
    files["SOURCE.txt"] = (
        f"Noto Sans Symbols 2 v{PINNED_VERSION}\n"
        f"Source: {SOURCE_URL}\n"
        f"Commit: {PINNED_COMMIT}\n"
        "Glyphs: U+10E60..U+10E7E from sources/NotoSansSymbols2.glyphspackage\n"
        "Copyright 2022 The Noto Project Authors\n"
        "License: SIL Open Font License 1.1; see OFL-NOTO.txt\n"
    )
    return files


def main() -> int:
    repository = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source_repository", type=Path, help="checkout of notofonts/symbols"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=repository / "source" / "svg" / "rumi" / "noto-sans-symbols2-v2.008",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--write", action="store_true", help="write extracted SVGs")
    action.add_argument("--check", action="store_true", help="verify committed SVGs")
    arguments = parser.parse_args()

    try:
        expected = expected_files(arguments.source_repository.resolve())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    changed = [
        arguments.output / filename
        for filename, content in expected.items()
        if not (arguments.output / filename).exists()
        or (arguments.output / filename).read_text(encoding="utf-8") != content
    ]
    if arguments.check:
        if changed:
            print(
                "\n".join(f"out of date: {path}" for path in changed), file=sys.stderr
            )
            return 1
        print(f"verified 31 Noto Rumi SVGs from v{PINNED_VERSION}")
        return 0
    if not arguments.write:
        print(f"dry run: 31 glyphs, {len(changed)} files to update")
        print("pass --write to extract the Noto sources")
        return 0

    arguments.output.mkdir(parents=True, exist_ok=True)
    for filename, content in expected.items():
        (arguments.output / filename).write_text(content, encoding="utf-8")
    print(f"wrote 31 Noto Rumi SVGs from v{PINNED_VERSION} to {arguments.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
