#!/usr/bin/env python3
"""Generate Gentium UFO glyphs from the OFL-licensed Noto Rumi SVGs.

The SVG files remain the source of truth. This importer writes identical,
interpolation-compatible outlines to Gentium's four masters. It intentionally
does not synthesize a bold or italic design; those are later design steps.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

BASELINE = 850.0
# The selected working maximum is approximately 116.7% of Gentium's 1260-unit
# cap height. This is a Rumi-block maximum, not a change to Gentium's declared
# cap height.
RUMI_MAX_HEIGHT = 1470.0
SIDE_BEARING = 100
MASTER_NAMES = (
    "Gentium-Regular.ufo",
    "Gentium-ExtraBold.ufo",
    "Gentium-Italic.ufo",
    "Gentium-ExtraBoldItalic.ufo",
)
TOKEN = re.compile(r"[A-Za-z]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?")


@dataclass(frozen=True)
class Point:
    x: float
    y: float
    kind: str | None = None


@dataclass(frozen=True)
class GlyphSource:
    codepoint: int
    unicode_name: str
    glyph_name: str
    svg_path: Path
    contours: tuple[tuple[Point, ...], ...]


def friendly_name(unicode_name: str) -> str:
    return "".join(word.title() for word in unicode_name.split())


def ufo_filename(glyph_name: str) -> str:
    """Apply the capitalization convention used by Gentium's UFOs."""
    return (
        "".join(
            character + "_" if character.isupper() else character
            for character in glyph_name
        )
        + ".glif"
    )


def parse_path(data: str) -> tuple[tuple[Point, ...], ...]:
    tokens = TOKEN.findall(data)
    contours: list[tuple[Point, ...]] = []
    points: list[Point] | None = None
    index = 0

    def number() -> float:
        nonlocal index
        if index >= len(tokens) or tokens[index].isalpha():
            raise ValueError("expected a coordinate in SVG path")
        value = float(tokens[index])
        index += 1
        return value

    while index < len(tokens):
        command = tokens[index]
        index += 1
        if command == "M":
            if points is not None:
                raise ValueError("encountered a new move before closing the contour")
            points = [Point(number(), number(), "line")]
        elif command == "L":
            if points is None:
                raise ValueError("line outside a contour")
            points.append(Point(number(), number(), "line"))
        elif command == "C":
            if points is None:
                raise ValueError("curve outside a contour")
            points.extend(
                (
                    Point(number(), number()),
                    Point(number(), number()),
                    Point(number(), number(), "curve"),
                )
            )
        elif command == "Z":
            if not points:
                raise ValueError("close outside a contour")
            contours.append(tuple(points))
            points = None
        else:
            raise ValueError(f"unsupported SVG path command: {command}")
    # Cairo appends a no-op move back to the start after a closed subpath.
    # It has no painted geometry and should not become a one-point UFO contour.
    if points is not None and len(points) == 1 and contours:
        points = None
    if points is not None:
        raise ValueError("open contours are not supported")
    if not contours:
        raise ValueError("SVG path contains no contours")
    return tuple(contours)


def load_sources(svg_directory: Path) -> list[GlyphSource]:
    manifest_path = svg_directory / "manifest.csv"
    with manifest_path.open(newline="", encoding="utf-8") as manifest:
        rows = list(csv.DictReader(manifest))
    if len(rows) != 31:
        raise ValueError(f"expected 31 manifest rows, found {len(rows)}")

    sources = []
    for offset, row in enumerate(rows):
        codepoint = int(row["codepoint"].removeprefix("U+"), 16)
        expected = 0x10E60 + offset
        if codepoint != expected:
            raise ValueError(f"expected U+{expected:05X}, found U+{codepoint:05X}")
        svg_path = svg_directory / row["filename"]
        root = ElementTree.parse(svg_path).getroot()
        paths = [element for element in root.iter() if element.tag.endswith("path")]
        if len(paths) != 1:
            raise ValueError(f"expected one path in {svg_path}, found {len(paths)}")
        unicode_name = row["unicode_name"]
        sources.append(
            GlyphSource(
                codepoint,
                unicode_name,
                friendly_name(unicode_name),
                svg_path,
                parse_path(paths[0].attrib["d"]),
            )
        )
    return sources


def all_points(sources: list[GlyphSource]):
    for source in sources:
        for contour in source.contours:
            yield from contour


def default_scale(sources: list[GlyphSource], maximum_height: float) -> float:
    top = min(point.y for point in all_points(sources))
    source_height = BASELINE - top
    if source_height <= 0:
        raise ValueError("SVG outlines do not rise above the declared baseline")
    return maximum_height / source_height


def rounded(value: float) -> int:
    return int(math.floor(value + 0.5))


def render_glif(source: GlyphSource, scale: float, side_bearing: int) -> str:
    minimum_x = min(point.x for contour in source.contours for point in contour)
    maximum_x = max(point.x for contour in source.contours for point in contour)
    advance = rounded((maximum_x - minimum_x) * scale) + 2 * side_bearing

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<glyph name="{source.glyph_name}" format="2">',
        f'  <advance width="{advance}"/>',
        f'  <unicode hex="{source.codepoint:05X}"/>',
        "  <note>Generated from Noto Sans Symbols 2 v2.008 Rumi SVG source (SIL OFL 1.1); "
        "edit the SVG source, not this GLIF.</note>",
        "  <outline>",
    ]
    for contour in source.contours:
        lines.append("    <contour>")
        for point in contour:
            x = rounded((point.x - minimum_x) * scale) + side_bearing
            y = rounded((BASELINE - point.y) * scale)
            attributes = f'x="{x}" y="{y}"'
            if point.kind is not None:
                attributes += f' type="{point.kind}"'
            lines.append(f"      <point {attributes}/>")
        lines.append("    </contour>")
    lines.extend(("  </outline>", "</glyph>"))
    return "\n".join(lines) + "\n"


def add_contents_entries(contents: str, sources: list[GlyphSource]) -> str:
    additions = []
    for source in sources:
        filename = ufo_filename(source.glyph_name)
        pattern = re.compile(
            rf"  <key>{re.escape(source.glyph_name)}</key>\s*\n"
            rf"  <string>{re.escape(filename)}</string>"
        )
        if pattern.search(contents):
            continue
        if f"<key>{source.glyph_name}</key>" in contents:
            raise ValueError(
                f"contents.plist has an unexpected filename for {source.glyph_name}"
            )
        additions.extend(
            (f"  <key>{source.glyph_name}</key>", f"  <string>{filename}</string>")
        )
    if not additions:
        return contents
    if contents.count("</dict>") != 1:
        raise ValueError("unexpected contents.plist structure")
    return contents.replace("</dict>", "\n".join(additions) + "\n</dict>")


def glyph_data_rows(sources: list[GlyphSource]) -> list[str]:
    rows = []
    for index, source in enumerate(sources, start=1):
        # 2773 is an unused slot in the R section of Gentium's glyph order.
        sort_key = f"2773.{index:02d}"
        rows.append(
            f"{source.glyph_name},u{source.codepoint:05X},{sort_key},{sort_key},,,,,"
        )
    return rows


def add_glyph_data_rows(text: str, sources: list[GlyphSource]) -> str:
    lines = text.splitlines()
    existing = {line.split(",", 1)[0]: line for line in lines[1:] if line}
    wanted = glyph_data_rows(sources)
    missing = []
    for source, row in zip(sources, wanted, strict=True):
        current = existing.get(source.glyph_name)
        if current is None:
            missing.append(row)
        elif current != row:
            raise ValueError(
                f"glyph_data.csv has unexpected data for {source.glyph_name}"
            )
    if not missing:
        return text

    insertion = len(lines)
    for index, line in enumerate(lines[1:], start=1):
        fields = next(csv.reader([line]))
        try:
            sort_value = float(fields[2])
        except (IndexError, ValueError):
            continue
        if sort_value > 2773.99:
            insertion = index
            break
    lines[insertion:insertion] = missing
    return "\n".join(lines) + "\n"


def expected_changes(
    repository: Path,
    sources: list[GlyphSource],
    scale: float,
    side_bearing: int,
) -> dict[Path, str]:
    expected: dict[Path, str] = {}
    for master_name in MASTER_NAMES:
        glyph_directory = repository / "source" / "masters" / master_name / "glyphs"
        contents_path = glyph_directory / "contents.plist"
        contents = contents_path.read_text(encoding="utf-8")
        expected[contents_path] = add_contents_entries(contents, sources)
        for source in sources:
            expected[glyph_directory / ufo_filename(source.glyph_name)] = render_glif(
                source, scale, side_bearing
            )

    glyph_data_path = repository / "source" / "glyph_data.csv"
    expected[glyph_data_path] = add_glyph_data_rows(
        glyph_data_path.read_text(encoding="utf-8"), sources
    )
    return expected


def main() -> int:
    repository = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=repository)
    parser.add_argument(
        "--svg-directory",
        type=Path,
        default=repository / "source" / "svg" / "rumi" / "noto-sans-symbols2-v2.008",
    )
    parser.add_argument(
        "--max-height",
        "--cap-height",
        dest="maximum_height",
        type=float,
        default=RUMI_MAX_HEIGHT,
        help="height of the tallest Rumi outline (default: 1470)",
    )
    parser.add_argument("--side-bearing", type=int, default=SIDE_BEARING)
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--write", action="store_true", help="write the generated UFO changes"
    )
    action.add_argument(
        "--check", action="store_true", help="verify that the UFOs are current"
    )
    arguments = parser.parse_args()

    sources = load_sources(arguments.svg_directory)
    if arguments.maximum_height <= 0:
        parser.error("--max-height must be positive")
    if arguments.side_bearing < 0:
        parser.error("--side-bearing must not be negative")
    scale = default_scale(sources, arguments.maximum_height)
    expected = expected_changes(
        arguments.repository, sources, scale, arguments.side_bearing
    )
    changed = [
        path
        for path, content in expected.items()
        if not path.exists() or path.read_text(encoding="utf-8") != content
    ]

    if arguments.check:
        if changed:
            print(
                "\n".join(f"out of date: {path}" for path in changed), file=sys.stderr
            )
            return 1
        print(f"verified {len(sources)} Rumi glyphs in {len(MASTER_NAMES)} masters")
        return 0
    if not arguments.write:
        print(
            f"dry run: {len(sources)} glyphs, scale {scale:.6f}, {len(changed)} files to update"
        )
        print("pass --write to update the UFO sources")
        return 0

    for path in changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(expected[path], encoding="utf-8")
    print(
        f"wrote {len(sources)} Rumi glyphs to {len(MASTER_NAMES)} masters; "
        f"updated {len(changed)} files"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
