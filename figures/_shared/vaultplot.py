"""
Shared helpers for every figure in figures/: reading the vault (base filters, frontmatter, values),
the colour palette, and saving outputs (PNG for matplotlib, HTML for Plotly).

Each figure's make.py adds this folder to sys.path and imports what it needs:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_shared"))
    import vaultplot as vp
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import yaml

VAULT = Path(__file__).resolve().parent.parent.parent  # figures/_shared/ -> vault root
FIGURES = VAULT / "figures"

# Dataviz reference-palette slots in their validated order; the first three are documented as
# distinguishable in scatter plots (all pairs, incl. colour-blindness).
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#e87ba4", "#4a3aa7", "#e34948"]
GREY = "#a8a69e"   # "other" / de-emphasised data
INK = "#52514e"    # dark grey: generic legend symbols, reference lines, annotations

warnings: list[str] = []


# ---------- base filters ----------
def compile_filter(node):
    """Turn a base filter tree into a predicate(note_dict, rel_path) -> bool."""
    if node is None:
        return lambda n, p: True
    if isinstance(node, dict):
        if "and" in node:
            parts = [compile_filter(x) for x in node["and"]]
            return lambda n, p: all(f(n, p) for f in parts)
        if "or" in node:
            parts = [compile_filter(x) for x in node["or"]]
            return lambda n, p: any(f(n, p) for f in parts)
        if "not" in node:
            parts = [compile_filter(x) for x in node["not"]]
            return lambda n, p: not any(f(n, p) for f in parts)
        warnings.append(f"unsupported filter group: {node}")
        return lambda n, p: True

    s = str(node).strip()
    m = re.fullmatch(r'(!)?\s*file\.inFolder\(\s*"(.+?)"\s*\)', s)
    if m:
        neg, folder = bool(m.group(1)), m.group(2).strip("/")
        def in_folder(n, p, folder=folder, neg=neg):
            hit = p == folder or p.startswith(folder + "/")
            return not hit if neg else hit
        return in_folder
    m = re.fullmatch(r'(!)?\s*file\.hasTag\(\s*"(.+?)"\s*\)', s)
    if m:
        neg, tag = bool(m.group(1)), m.group(2)
        def has_tag(n, p, tag=tag, neg=neg):
            tags = n.get("tags") or []
            tags = [tags] if isinstance(tags, str) else tags
            hit = tag in [str(t).lstrip("#") for t in tags]
            return not hit if neg else hit
        return has_tag
    m = re.fullmatch(r'(!)?\s*note\[\s*"(.+?)"\s*\]\.isEmpty\(\)', s)
    if m:
        neg, prop = bool(m.group(1)), m.group(2)
        def is_empty(n, p, prop=prop, neg=neg):
            v = n.get(prop)
            hit = v is None or v == [] or (isinstance(v, str) and not v.strip())
            return not hit if neg else hit
        return is_empty
    m = re.fullmatch(r'(?:note\[\s*"(.+?)"\s*\]|note\.(\S+)|([^=!]+?))\s*(==|!=)\s*"(.*)"', s)
    if m:
        prop = (m.group(1) or m.group(2) or m.group(3)).strip()
        op, val = m.group(4), m.group(5)
        def compare(n, p, prop=prop, op=op, val=val):
            v = n.get(prop)
            vals = [str(x).strip() for x in v] if isinstance(v, list) else [str(v if v is not None else "").strip()]
            hit = val in vals
            return hit if op == "==" else not hit
        return compare
    warnings.append(f"unsupported filter (ignored): {s}")
    return lambda n, p: True


def load_base_filter(base_file: Path):
    """Predicate for the notes the base's first view shows (base filters AND view filters)."""
    base = yaml.safe_load(base_file.read_text(encoding="utf-8")) or {}
    view = (base.get("views") or [{}])[0]
    top, view_f = compile_filter(base.get("filters")), compile_filter(view.get("filters"))
    desc = {"base filters": base.get("filters"), "view filters": view.get("filters"), "view": view.get("name")}
    return (lambda n, p: top(n, p) and view_f(n, p)), desc


# ---------- notes ----------
def vault_notes():
    """(path, rel_posix) for every note in the vault, skipping hidden folders."""
    for path in VAULT.rglob("*.md"):
        rel = path.relative_to(VAULT).as_posix()
        if rel.startswith(".") or "/." in rel:
            continue
        yield path, rel


def frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return {}
    try:
        return yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as e:
        warnings.append(f"bad frontmatter in {path.name}: {e}")
        return {}


NUM = r"\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?"


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def parse_value(v):
    """'< 5'->5, '≤ 0.30'->0.30, '~47'->47, '44-94'->44 (lower), '17 (at 1 MHz)'->17, n/a/empty->None."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().strip('"').strip()
    if not s or s.lower() in {"n/a", "na", "-", "none", "?"}:
        return None
    m = re.search(NUM, s)  # first number = the bound for '<'/'≤', the lower end of a range
    return _num(m.group(0)) if m else None


def parse_upper(v):
    """Upper end of a range ('44-94' -> 94, '30 – 45*' -> 45); None if the value isn't a range."""
    if v is None or isinstance(v, (bool, int, float)):
        return None
    m = re.search(rf"({NUM})\s*(?:-|–|—|to)\s*({NUM})", str(v))
    if not m:
        return None
    lo, hi = _num(m.group(1)), _num(m.group(2))
    return hi if hi > lo else None


# ---------- output ----------
def replace_file(tmp: Path, out: Path):
    """Swap a freshly written file into place; retry briefly if OneDrive or a viewer holds the old one."""
    for _ in range(10):
        try:
            tmp.replace(out)
            return
        except OSError:
            time.sleep(0.5)
    sys.exit(f"Could not overwrite {out.name} (is it open somewhere?). New version left at {tmp.name}.")


def save_matplotlib(fig, out_dir: Path, name: str, formats=("png",), **kw) -> list[Path]:
    """Static image (PNG by default). Returns the written paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    kw.setdefault("bbox_inches", "tight")
    outs = []
    for fmt in formats:
        out, tmp = out_dir / f"{name}.{fmt}", out_dir / f"{name}.tmp.{fmt}"
        fig.savefig(tmp, **kw)
        replace_file(tmp, out)
        outs.append(out)
    return outs


def save_plotly_html(fig, out_dir: Path, name: str) -> Path:
    """Interactive HTML (hover shows the note behind each point)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    out, tmp = out_dir / f"{name}.html", out_dir / f"{name}.tmp.html"
    fig.write_html(tmp, include_plotlyjs=True, full_html=True)
    replace_file(tmp, out)
    return out


def print_warnings():
    for w in warnings:
        print(f"  WARNING: {w}")


def rel(p: Path) -> str:
    return p.relative_to(VAULT).as_posix()
