#!/usr/bin/env python3
"""Set GentiRumi user-facing names in Gentium-derived font sources."""

from __future__ import annotations

import argparse
import plistlib
import re
import sys
from pathlib import Path

DESIGNSPACES = (
    "GentiumRoman.designspace",
    "GentiumItalic.designspace",
    "GentiumRoman-VF.designspace",
    "GentiumItalic-VF.designspace",
    "GentiumBookRoman.designspace",
    "GentiumBookItalic.designspace",
)
MASTERS = (
    "Gentium-Regular.ufo",
    "Gentium-ExtraBold.ufo",
    "Gentium-Italic.ufo",
    "Gentium-ExtraBoldItalic.ufo",
)
WOFF_METADATA = (
    (
        "gentium-WOFF-metadata.xml",
        "org.sil.fonts.gentium.",
        "org.gentirumi.fonts.GentiRumi.",
    ),
    (
        "gentiumbook-WOFF-metadata.xml",
        "org.sil.fonts.gentiumbook.",
        "org.gentirumi.fonts.GentiRumiBook.",
    ),
)
NOTO_COPYRIGHT = (
    "Copyright 2022 The Noto Project Authors (https://github.com/notofonts/symbols)"
)
PROJECT_URL = "https://github.com/theodore-s-beers/font-gentium"
IDENTITY_KEYS = (
    "familyName",
    "openTypeNamePreferredFamilyName",
    "openTypeNameUniqueID",
    "postscriptFontName",
)


def designspace_names(text: str) -> str:
    pattern = re.compile(
        r"(?<![A-Za-z])"
        r'(?P<attribute>familyname|name|stylemapfamilyname|postscriptfontname)="'
        r'(?P<value>[^\"]*)"'
    )

    def replace(match: re.Match[str]) -> str:
        value = match.group("value")
        if value.startswith("Gentium"):
            value = "GentiRumi" + value.removeprefix("Gentium")
        return f'{match.group("attribute")}="{value}"'

    result = pattern.sub(replace, text)
    identity_values = [match.group("value") for match in pattern.finditer(result)]
    if not identity_values or not any(
        "GentiRumi" in value for value in identity_values
    ):
        raise ValueError("designspace does not contain GentiRumi identity fields")
    if any("Gentium" in value for value in identity_values):
        raise ValueError("designspace retains Gentium in an identity field")
    return result


def plist_value(text: str, key: str, transform) -> str:
    pattern = re.compile(
        rf"(<key>{re.escape(key)}</key>\s*<string>)(.*?)(</string>)",
        re.DOTALL,
    )
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise ValueError(f"expected one {key} value, found {len(matches)}")
    return pattern.sub(
        lambda match: match.group(1) + transform(match.group(2)) + match.group(3),
        text,
    )


def append_notice(value: str) -> str:
    if NOTO_COPYRIGHT in value:
        return value
    return value.rstrip() + "\n" + NOTO_COPYRIGHT


def fontinfo_names(text: str) -> str:
    text = plist_value(text, "copyright", append_notice)
    text = plist_value(text, "familyName", lambda _value: "GentiRumi")
    text = plist_value(text, "openTypeNameLicense", append_notice)
    text = plist_value(
        text, "openTypeNameManufacturer", lambda _value: "GentiRumi project"
    )
    text = plist_value(text, "openTypeNameManufacturerURL", lambda _value: PROJECT_URL)
    text = plist_value(
        text, "openTypeNamePreferredFamilyName", lambda _value: "GentiRumi"
    )
    text = plist_value(
        text,
        "openTypeNameUniqueID",
        lambda value: value.replace(
            "SIL Global: Gentium", "GentiRumi project: GentiRumi"
        ),
    )
    text = plist_value(
        text,
        "postscriptFontName",
        lambda value: value.replace("Gentium", "GentiRumi"),
    )

    info = plistlib.loads(text.encode("utf-8"))
    for key in IDENTITY_KEYS:
        value = info.get(key)
        if not isinstance(value, str) or "GentiRumi" not in value:
            raise ValueError(f"{key} does not contain GentiRumi")
        if "Gentium" in value:
            raise ValueError(f"{key} retains the Reserved Font Name")
    return text


def add_metadata_notice(text: str, element: str) -> str:
    pattern = re.compile(
        rf"(<{element}\b[^>]*>.*?<text\b[^>]*>)(.*?)(</text>.*?</{element}>)",
        re.DOTALL,
    )
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise ValueError(f"expected one WOFF {element} section, found {len(matches)}")
    body = matches[0].group(2)
    if NOTO_COPYRIGHT not in body:
        copyright_line = re.compile(
            r"^(?P<indent>[ ]*)Copyright \(c\) 2003-2026 SIL Global[^\n]*$",
            re.MULTILINE,
        )
        if copyright_line.search(body) is None:
            raise ValueError(f"WOFF {element} section lacks the Gentium copyright")
        body = copyright_line.sub(
            lambda match: (
                match.group(0) + "\n" + match.group("indent") + NOTO_COPYRIGHT
            ),
            body,
            count=1,
        )
    match = matches[0]
    return (
        text[: match.start()]
        + match.group(1)
        + body
        + match.group(3)
        + text[match.end() :]
    )


def woff_names(text: str, upstream_id: str, project_id: str) -> str:
    text = text.replace(f'uniqueid id="{upstream_id}', f'uniqueid id="{project_id}')
    text = re.sub(
        r'<vendor name="[^"]+" url="[^"]+" />',
        f'<vendor name="GentiRumi project" url="{PROJECT_URL}" />',
        text,
        count=1,
    )
    text = add_metadata_notice(text, "license")
    text = add_metadata_notice(text, "copyright")
    if f'uniqueid id="{project_id}' not in text:
        raise ValueError("WOFF metadata does not contain a GentiRumi unique ID")
    if '<vendor name="GentiRumi project"' not in text:
        raise ValueError("WOFF metadata does not contain the GentiRumi vendor")
    return text if text.endswith("\n") else text + "\n"


def expected_files(repository: Path) -> dict[Path, str]:
    expected = {}
    for filename in DESIGNSPACES:
        path = repository / "source" / filename
        expected[path] = designspace_names(path.read_text(encoding="utf-8"))
    for master in MASTERS:
        path = repository / "source" / "masters" / master / "fontinfo.plist"
        expected[path] = fontinfo_names(path.read_text(encoding="utf-8"))
    for filename, upstream_id, project_id in WOFF_METADATA:
        path = repository / "source" / filename
        expected[path] = woff_names(
            path.read_text(encoding="utf-8"), upstream_id, project_id
        )
    return expected


def main() -> int:
    repository = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=repository)
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--write", action="store_true", help="write GentiRumi source names"
    )
    action.add_argument(
        "--check", action="store_true", help="verify GentiRumi source names"
    )
    arguments = parser.parse_args()

    expected = expected_files(arguments.repository)
    changed = [
        path
        for path, content in expected.items()
        if path.read_text(encoding="utf-8") != content
    ]
    if arguments.check:
        if changed:
            print(
                "\n".join(f"out of date: {path}" for path in changed), file=sys.stderr
            )
            return 1
        print(f"verified GentiRumi names in {len(expected)} source files")
        return 0
    if not arguments.write:
        print(f"dry run: {len(changed)} source files to update")
        print("pass --write to set GentiRumi user-facing names")
        return 0

    for path in changed:
        path.write_text(expected[path], encoding="utf-8")
    print(f"set GentiRumi names in {len(changed)} source files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
