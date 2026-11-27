# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""
Sync the unfilled polymer notes with the polymer matrices of the soft magnetic compounds.

For every polymer used as `Matrix` by a note in notes/hardware/Soft magnetic materials.base,
makes sure a note exists in notes/hardware/materials/unfilled material categories/notes/.
It never overwrites what you wrote:

- missing polymer note      -> created with every property below, empty
- property added later      -> the empty property is added to existing notes
- `Soft magnetic grades` and `Soft magnetic availability` are owned by this script and refreshed
  every run (the count of soft magnetic grades, and its score: 3+ grades = 5, 2 = 3, 1 = 1)
- `Max permeability` and `Max permeability compound` are owned too: the highest Permeability of
  those compounds (upper end of a range) and which compound it comes from; the base scores it

Score properties = the `W <name>` weight properties of the criteria note (each note gets `<name>`),
except the CALCULATED ones, which the base works out from their value property.
Value properties = VALUE_PROPS below: the measured value each score is read from.

Spellings are matched through each polymer note's `aliases`, so when a new spelling shows up,
add it to that note's aliases instead of changing this script.

Run from the vault root:
    uv run tools/sync_polymer_notes.py           # dry run: shows what would change
    uv run tools/sync_polymer_notes.py --write   # creates / updates the notes
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "figures" / "_shared"))
import vaultplot as vp  # noqa: E402

# ---------- settings ----------
VAULT = vp.VAULT
SOURCE_BASE = VAULT / "notes" / "hardware" / "Soft magnetic materials.base"  # which compounds count
CATEGORY_DIR = VAULT / "notes" / "hardware" / "materials" / "unfilled material categories"
NOTES_DIR = CATEGORY_DIR / "notes"
# Benchmark polymers you add by hand (e.g. PLA, ABS): kept in sync with the properties, never counted
# as orphans, and they only get soft magnetic counts if a compound actually uses them.
REFERENCE_DIR = NOTES_DIR / "reference"
CRITERIA_NOTE = CATEGORY_DIR / "Unfilled materials printability evaluation criteria.md"
MATRIX_KEY = "Matrix"

# Criteria the base calculates from their value property (see the base's formulas): no score property.
CALCULATED = {"Processing temperature", "Shrinkage", "Moisture", "Surface energy", "Crystallinity",
              "Permeability", "Heat deflection temperature", "Thermal expansion"}

COUNT_PROP = "Soft magnetic grades"
AVAILABILITY_PROP = "Soft magnetic availability"
AVAILABILITY_SCORE = [(3, 5), (2, 3), (1, 1)]  # (at least this many grades, score)

# Best permeability among the soft magnetic compounds with this matrix (upper end of a range),
# and which compound(s) it comes from. The base scores it (Permeability criterion).
PERMEABILITY_KEY = "Permeability"
MAX_MU_PROP = "Max permeability"
MAX_MU_FROM_PROP = "Max permeability compound"

# The value each score is read from (see the criteria note); sources go in the note body.
VALUE_PROPS = [
    "Max processing temperature (°C)",
    "Mould shrinkage (%)",
    "Crystallinity (%)",
    "Water absorption (%)",
    "Surface energy (mN/m)",
    "HDT at 0.46 MPa (°C)",
    "CTE (×10⁻⁵ /°C)",
    "Mould temperature (°C)",
]

# Built-in spellings (comparison key -> note name); anything else is matched through the polymer
# notes' aliases. Grades of one polymer (homopolymer, HD/LD, copolymer) share a note.
BUILTIN = {"POLYPROPYLENE": "PP", "PPH": "PP", "PPHOMOPOLYMER": "PP", "PPCOPOLYMER": "PP",
           "POLYETHYLENE": "PE", "HDPE": "PE", "PEHD": "PE", "LDPE": "PE", "PELD": "PE",
           "POLYPHENYLENESULFIDE": "PPS", "POLYPHENYLENESULPHIDE": "PPS", "POLYCARBONATE": "PC",
           "POLYOXYMETHYLENE": "POM", "ACETAL": "POM", "POMCOPOLYMER": "POM", "POMHOMOPOLYMER": "POM",
           "PA9T": "PPA", "PA666": "PA6-66", "TPES": "TPE-S", "SEBS": "TPE-S"}
DROP = {"ESTERTYPE", "ETHERTYPE"}  # qualifiers written after a comma, not polymers


def key(s: str) -> str:
    """Comparison key: upper case, no spaces/dashes/dots/asterisks. 'PA 6.6' -> 'PA66'."""
    return re.sub(r"[\s\-.*_]", "", s).upper()


def split_matrix(v) -> list[str]:
    """'PP, PBT, PA12' -> 3 parts; 'PPA (PA9T)' -> ['PPA']; n/a / empty -> []."""
    if v is None:
        return []
    items = v if isinstance(v, list) else [v]
    parts = []
    for item in items:
        s = re.sub(r"\(.*?\)", "", str(item).replace("[[", "").replace("]]", ""))
        s = re.sub(r"(?i)\bn/a\b", "", s)  # before splitting on '/', or 'n/a' becomes 'n' and 'a'
        for p in re.split(r"[,;/+&]|\band\b", s):
            p = p.strip(" *\"'")
            if p and p.lower() not in {"na", "-", "unknown", "none", "?"} and key(p) not in DROP:
                parts.append(p)
    return parts


def canonical(part: str, alias_map: dict[str, str]) -> str:
    """Note name for one matrix spelling: aliases first, then built-ins, then the spelling itself."""
    k = key(part)
    if k in alias_map:
        return alias_map[k]
    if k in BUILTIN:
        return BUILTIN[k]
    m = re.fullmatch(r"(NYLON|POLYAMIDE|PA)(\d+)", k)  # Nylon 12 / Polyamide 12 / PA 12 -> PA12
    if m:
        return f"PA{m.group(2)}"
    p = part.strip()
    return k if p.upper() == p else p  # 'pps' stays an acronym (PPS); 'Polyester' keeps its case


def existing_polymer_notes():
    """name -> path (candidates and references), plus alias key -> name (from each note's name and aliases)."""
    notes, alias_map = {}, {}
    paths = list(NOTES_DIR.glob("*.md")) if NOTES_DIR.exists() else []
    paths += list(REFERENCE_DIR.glob("*.md")) if REFERENCE_DIR.exists() else []
    for path in paths:
        notes[path.stem] = path
        alias_map[key(path.stem)] = path.stem
        aliases = vp.frontmatter(path).get("aliases") or []
        for a in [aliases] if isinstance(aliases, str) else aliases:
            alias_map[key(str(a))] = path.stem
    return notes, alias_map


def score_props():
    """Score properties = criteria with a `W <name>` weight in the criteria note, minus the owned and calculated ones."""
    fm = vp.frontmatter(CRITERIA_NOTE) if CRITERIA_NOTE.exists() else {}
    return [k[2:] for k in fm if isinstance(k, str) and k.startswith("W ")
            and k[2:] != AVAILABILITY_PROP and k[2:] not in CALCULATED]


def availability(n: int):
    return next((s for at_least, s in AVAILABILITY_SCORE if n >= at_least), None)


def permeability(raw):
    """Upper end of a range ('30-60' -> 60), or the single value ('35' -> 35, '< 5' -> 5); None if missing."""
    hi = vp.parse_upper(raw)
    return hi if hi is not None else vp.parse_value(raw)


def collect(alias_map):
    keep, _ = vp.load_base_filter(SOURCE_BASE)
    grades, spellings, no_matrix = Counter(), defaultdict(set), []
    best = {}  # polymer -> (best permeability, [compounds with it])
    for path, rel in vp.vault_notes():
        fm = vp.frontmatter(path)
        if not fm or not keep(fm, rel):
            continue
        parts = split_matrix(fm.get(MATRIX_KEY))
        if not parts:
            no_matrix.append(path.stem)
            continue
        mu = permeability(fm.get(PERMEABILITY_KEY))
        for p in {canonical(p, alias_map) for p in parts}:
            grades[p] += 1
            if mu is not None:
                cur = best.get(p)
                if cur is None or mu > cur[0]:
                    best[p] = (mu, [path.stem])
                elif mu == cur[0]:
                    cur[1].append(path.stem)
        for p in parts:
            spellings[canonical(p, alias_map)].add(p)
    return grades, spellings, no_matrix, best


# ---------- writing (plain text edits, so the rest of a note is left exactly as it is) ----------
def owned_values(n: int, best=None) -> dict:
    mu, names = best if best else (None, [])
    links = ", ".join(f"[[{c}]]" for c in sorted(names))
    return {COUNT_PROP: n, AVAILABILITY_PROP: availability(n),
            MAX_MU_PROP: None if mu is None else f"{mu:g}",
            MAX_MU_FROM_PROP: f'"{links}"' if links else None}


def new_note(name, aliases, owned, scores):
    lines = ["---", "aliases:"] + [f"  - {a}" for a in aliases]
    lines += [f"{k}: {'' if v is None else v}" for k, v in owned.items()]
    lines += [f"{s}:" for s in scores]
    lines += [f"{v}:" for v in VALUE_PROPS]
    lines += ["---", f"# {name}", "", "## Sources",
              "One line per value property: the value, where it comes from (datasheet, paper, print guide).", ""]
    return "\n".join(lines)


def update_note(text, owned, scores):
    """Refresh owned values, add missing properties. Returns (new_text, changes)."""
    m = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return text, []
    lines = m.group(1).split("\n")
    present = {mm.group(1) for l in lines if (mm := re.match(r"^([^:\s][^:]*):", l))}
    changes = []
    for k, v in owned.items():
        line = f"{k}: {'' if v is None else v}".rstrip()
        idx = next((i for i, l in enumerate(lines) if l.startswith(f"{k}:")), None)
        if idx is None:
            lines.append(line); changes.append(f"+{k}")
        elif lines[idx].rstrip() != line:
            lines[idx] = line; changes.append(f"~{k}")
    for p in scores + VALUE_PROPS:
        if p not in present:
            lines.append(f"{p}:"); changes.append(f"+{p}")
    if not changes:
        return text, []
    return text[:m.start(1)] + "\n".join(lines) + text[m.end(1):], changes


def main():
    write = "--write" in sys.argv
    notes, alias_map = existing_polymer_notes()
    scores = score_props()
    grades, spellings, no_matrix, best = collect(alias_map)

    print(f"Soft magnetic compounds -> {len(grades)} polymers")
    print(f"Score properties (from the criteria note): {', '.join(scores) or 'none'} + {AVAILABILITY_PROP} (auto)")
    print(f"{'Polymer':<10}{'grades':>7}{'score':>7}{'max mu':>8}   from / spellings seen")
    for p, n in grades.most_common():
        mu, names = best.get(p, (None, []))
        print(f"{p:<10}{n:>7}{availability(n) or '-':>7}{'-' if mu is None else f'{mu:g}':>8}   "
              f"{', '.join(names) or '-'}  /  {', '.join(sorted(spellings[p]))}")
    if no_matrix:
        print(f"\nSoft magnetic compounds without a {MATRIX_KEY} (not counted): {', '.join(sorted(no_matrix))}")

    created, updated = [], []
    for p in sorted(grades):
        owned = owned_values(grades[p], best.get(p))
        if p in notes:
            new, changes = update_note(notes[p].read_text(encoding="utf-8"), owned, scores)
            if changes:
                updated.append(f"{p} ({', '.join(changes)})")
                if write:
                    notes[p].write_text(new, encoding="utf-8")
        else:
            created.append(p)
            if write:
                NOTES_DIR.mkdir(parents=True, exist_ok=True)
                aliases = sorted({s for s in spellings[p] if s != p})
                (NOTES_DIR / f"{p}.md").write_text(new_note(p, aliases, owned, scores), encoding="utf-8")
    for p in sorted(n for n, path in notes.items() if path.parent == REFERENCE_DIR and n not in grades):
        new, changes = update_note(notes[p].read_text(encoding="utf-8"), {}, scores)  # properties only
        if changes:
            updated.append(f"{p} [reference] ({', '.join(changes)})")
            if write:
                notes[p].write_text(new, encoding="utf-8")
    orphans = sorted(n for n, path in notes.items() if n not in grades and path.parent != REFERENCE_DIR)

    verb = "" if write else "would be "
    print(f"\nNotes {verb}created ({len(created)}): {', '.join(created) or 'none'}")
    print(f"Notes {verb}updated ({len(updated)}): {', '.join(updated) or 'none'}")
    if orphans:
        print(f"Polymer notes no soft magnetic compound uses any more (left alone): {', '.join(orphans)}")
    if not write and (created or updated):
        print("\nDry run. Run again with --write to apply.")


if __name__ == "__main__":
    main()
