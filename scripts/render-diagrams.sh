#!/usr/bin/env bash
# Render each README diagram in light and dark palettes, plus an adaptive SVG.
# Modeled on investigation-skills/scripts/render-workflow-diagram.sh.
set -euo pipefail

repository_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
diagrams="$repository_root/diagrams"

command -v dot >/dev/null || { printf 'Graphviz dot is required.\n' >&2; exit 1; }
command -v python3 >/dev/null || { printf 'Python 3.11+ is required.\n' >&2; exit 1; }

refuse_symlink() {
  [[ ! -L "$1" ]] || { printf 'Refusing symlink: %s\n' "${1#"$repository_root/"}" >&2; exit 1; }
}

# Each source is written in the light palette. The dark rendition swaps every light colour for
# its counterpart below, so both renditions share one layout. Amber marks the problem and blue
# the solution: a pair that stays distinct under common colour-vision deficiencies.
dark_palette='{
  "#ffffff": "#0d1117", "#1f2328": "#e6edf3", "#57606a": "#9198a1",
  "#8c959f": "#6e7681", "#f6f8fa": "#161b22", "#eaeef2": "#262c36",
  "#b26f00": "#e69f00", "#8a4b00": "#f2b84b", "#fff4dc": "#2b2111",
  "#0072b2": "#56b4e9", "#0b4f8a": "#8cc8f0", "#e6f1fa": "#0f2537"
}'

themed_source() {
  python3 - "$1" "$2" "$dark_palette" <<'PY'
import json
import re
import sys

source = open(sys.argv[1], encoding="utf-8").read()
if sys.argv[2] == "dark":
    palette = json.loads(sys.argv[3])
    colour = re.compile(r"#[0-9A-Fa-f]{6}\b")
    unknown = sorted({match.lower() for match in colour.findall(source)} - set(palette))
    if unknown:
        raise SystemExit("No dark colour for: " + ", ".join(unknown))
    source = colour.sub(lambda match: palette[match.group(0).lower()], source)
sys.stdout.write(source)
PY
}

# shellcheck disable=SC2043 # One diagram for now; add more names here.
for name in one-update-two-paths; do
  source_path="$diagrams/DIAGRAM-$name.dot"
  refuse_symlink "$source_path"
  test -f "$source_path" || { printf 'Missing diagram source: %s\n' "$source_path" >&2; exit 1; }

  for theme in light dark; do
    for format in svg png; do
      output_path="$diagrams/DIAGRAM-$name-$theme.$format"
      refuse_symlink "$output_path"
      themed_source "$source_path" "$theme" | dot -Gdpi=144 -T"$format" -o "$output_path"
      printf 'Rendered %s\n' "${output_path#"$repository_root/"}"
    done
  done

  adaptive_path="$diagrams/DIAGRAM-$name.svg"
  refuse_symlink "$adaptive_path"
  python3 - "$diagrams/DIAGRAM-$name-light.svg" "$diagrams/DIAGRAM-$name-dark.svg" \
    "$adaptive_path" <<'PY'
import sys
import xml.etree.ElementTree as ET

namespace = "http://www.w3.org/2000/svg"
ET.register_namespace("", namespace)
light = ET.parse(sys.argv[1])
dark = ET.parse(sys.argv[2])
light_elements, dark_elements = list(light.getroot().iter()), list(dark.getroot().iter())
if len(light_elements) != len(dark_elements):
    raise SystemExit("Light and dark SVG structures differ")
colors = {}
for left, right in zip(light_elements, dark_elements):
    if left.tag != right.tag or left.text != right.text or left.attrib.keys() != right.attrib.keys():
        raise SystemExit("Light and dark SVG content differs")
    for attribute, value in left.attrib.items():
        replacement = right.attrib[attribute]
        if value == replacement:
            continue
        if attribute not in ("fill", "stroke") or not value.startswith("#") or not replacement.startswith("#"):
            raise SystemExit("Light and dark SVG geometry differs")
        key = (attribute, value)
        if key in colors and colors[key] != replacement:
            raise SystemExit("Conflicting dark palette mapping")
        colors[key] = replacement

style = ET.Element(f"{{{namespace}}}style")
rules = [f'  [{attribute}="{value}"] {{ {attribute}: {replacement}; }}'
         for (attribute, value), replacement in sorted(colors.items())]
style.text = "\n@media (prefers-color-scheme: dark) {\n" + "\n".join(rules) + "\n}\n"
light.getroot().insert(0, style)
light.write(sys.argv[3], encoding="utf-8", xml_declaration=True)
PY
  printf 'Rendered %s\n' "${adaptive_path#"$repository_root/"}"
done
