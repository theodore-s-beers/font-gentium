# Rumi sources

## Noto Sans Symbols 2 (build source)

The Rumi glyphs used by the Gentium UFOs come from the editable source of
Noto Sans Symbols 2 v2.008, released under the SIL Open Font License 1.1.
They are pinned to the official `notofonts/symbols` release commit
`25b00f0d3f40873a005287514ba2a48558655314`.

`extract_noto.py` converts the 31 Glyphs-package contours into simple cubic
SVGs without going through a compiled font. To reproduce the extraction:

```sh
git clone https://github.com/notofonts/symbols.git /tmp/noto-symbols
git -C /tmp/noto-symbols checkout NotoSansSymbols2-v2.008
python3 tools/rumi/extract_noto.py /tmp/noto-symbols --write
python3 tools/rumi/extract_noto.py /tmp/noto-symbols --check
```

The resulting source-of-truth files are in
`source/svg/rumi/noto-sans-symbols2-v2.008/`, together with the upstream OFL
text and exact source information. The repository's combined `OFL.txt`
retains both the SIL Global/Gentium and Noto Project copyright notices.

### Importing into Gentium UFO sources

`import_to_ufo.py` converts the Noto SVG paths to GLIF contours for all four
Gentium masters. It uses upright, identical geometry in Roman and Italic and
does not synthesize an ExtraBold design. Keeping the point structure identical
makes this initial import safe for interpolation while actual bold drawings
remain future design work.

Preview the operation, apply it, or verify already-imported sources with:

```sh
python3 tools/rumi/import_to_ufo.py
python3 tools/rumi/import_to_ufo.py --write
python3 tools/rumi/import_to_ufo.py --check
```

The importer scales the tallest outline to 1470 units, approximately 116.7% of
Gentium's 1260-unit cap height. In a Regular build, the Rumi digits span
approximately -51..1215, with median and average tops of 1080 and 1097. The
full block spans about -241..1470 and has an average 1167-unit advance, versus
961 units for Gentium's Latin digits. This is the selected working scale for
the Rumi block; it does not alter Gentium's declared cap height.

The importer places the SVG baseline at zero, derives proportional advances
from the ink bounds, and adds 100-unit sidebearings. These parameters can be
explored with `--max-height` (also accepted as `--cap-height` for compatibility)
and `--side-bearing` before writing. It also adds the glyphs to each UFO's
`contents.plist` and records their production names and sort order in
`source/glyph_data.csv`.

After packaging a build, open `tools/rumi/specimen.html` to compare the Rumi
digits and remaining symbols with Gentium's Latin numerals in Regular, Bold,
and Italic. The specimen is kept outside `results/` so `smith clean` does not
remove it.

### Derivative font names

Gentium and SIL are Reserved Font Names. `set_project_names.py` makes the
user-facing family, PostScript, unique-ID, manufacturer, and WOFF identity
fields GentiRumi in all production designspaces, masters, and webfont metadata
while retaining Gentium references in copyright, trademark, acknowledgments,
and upstream filenames.

```sh
python3 tools/rumi/set_project_names.py --write
python3 tools/rumi/set_project_names.py --check
```
