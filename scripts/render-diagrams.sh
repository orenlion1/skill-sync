#!/usr/bin/env bash
# Render each README diagram with fixed light and dark palettes and an adaptive SVG.
# Modeled on investigation-skills/scripts/render-workflow-diagram.sh.
set -euo pipefail

repository_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
diagrams="$repository_root/diagrams"

command -v dot >/dev/null || { printf 'Graphviz dot is required.\n' >&2; exit 1; }
command -v python3 >/dev/null || { printf 'Python 3.10+ is required.\n' >&2; exit 1; }

refuse_symlink() {
  [[ ! -L "$1" ]] || { printf 'Refusing symlink: %s\n' "${1#"$repository_root/"}" >&2; exit 1; }
}

for name in skill-sync-overview carried-skills-flow; do
  source_path="$diagrams/DIAGRAM-$name.dot"
  refuse_symlink "$source_path"
  test -f "$source_path" || { printf 'Missing diagram source: %s\n' "$source_path" >&2; exit 1; }

  for theme in light dark; do
    if [[ "$theme" == light ]]; then
      palette=(-Gbgcolor='#ffffff' -Gfontcolor='#0f172a' -Gfillcolor='#fffde7' -Gcolor='#aaaa33'
        -Nfontcolor='#0f172a' -Nfillcolor='#ECECFF' -Ncolor='#9370DB'
        -Ecolor='#64748b' -Efontcolor='#075985')
    else
      palette=(-Gbgcolor='#0f172a' -Gfontcolor='#f1f5f9' -Gfillcolor='#374151' -Gcolor='#9ca3af'
        -Nfontcolor='#f1f5f9' -Nfillcolor='#1e293b' -Ncolor='#a5b4fc'
        -Ecolor='#94a3b8' -Efontcolor='#a5f3fc')
    fi
    for format in svg png; do
      output_path="$diagrams/DIAGRAM-$name-$theme.$format"
      refuse_symlink "$output_path"
      dot -Gdpi=144 "${palette[@]}" -T"$format" -o "$output_path" "$source_path"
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
