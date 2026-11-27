# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "matplotlib"]
# ///
"""
Figure 05: how printability is split into categories and criteria (top-down tree diagram for slides).

  05a          overview: Printability -> categories (with category weight) -> criteria
  05b, 05c ... the same tree with one category highlighted and the rest greyed, in category order,
               to zoom into one category per slide
  next letter  the overview with each criterion's weight (share W of its category) in its box
               (05e with three categories)

Nothing is written in this script; it is read from the vault on every run:
  - categories and their weights: the `Category:` line of each criterion and the `C <category>`
    properties of the criteria note
  - which criteria count as printability: the `total` formula of the printability comparison base
  - order: categories by category weight, criteria by their share `W` (highest first)
  - colours: figure 04's colours: per-category hue, criteria shaded dark (highest weight) to light,
    category box in the darkest shade

Outputs PNG (Obsidian, LaTeX) and SVG (scales cleanly on slides).

Run from the vault root:
    uv run figures/05_printability_tree/make.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_shared"))
import vaultplot as vp  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent
CATEGORY = vp.VAULT / "notes" / "hardware" / "materials" / "unfilled material categories"
CRITERIA_NOTE = CATEGORY / "Unfilled materials printability evaluation criteria.md"
PRINT_BASE = CATEGORY / "Unfilled polymer printability comparison.base"

ROOT_LABEL = "Printability"
TITLE = "How printability is assessed"
SUIT_LABEL = "Suitability"
SUIT_TITLE = "How suitability is assessed"
# Same hue order as figure 04 (categories sorted by category weight get these in turn).
CATEGORY_HUES = ["#2a78d6", "#1baf7a", "#6250d6", "#eb6834", "#e87ba4", "#eda100", "#008300", "#e34948"]
INK, MUTED, SURFACE, GREY = "#0b0b0b", "#898781", "#fcfcfb", "#d9d8d2"


def mix(a: str, b: str, t: float) -> str:
    ca, cb = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb))


def read_structure():
    """{category: [criteria, highest share first]} for the printability categories, {category: C},
    {category: hue} and {criterion: share W}."""
    fm = vp.frontmatter(CRITERIA_NOTE)
    shares = {k[2:]: float(v) for k, v in fm.items() if isinstance(k, str) and k.startswith("W ")}
    cat_w = {k[2:]: float(v) for k, v in fm.items() if isinstance(k, str) and k.startswith("C ")}
    text = CRITERIA_NOTE.read_text(encoding="utf-8")
    sections = {m.group(1).strip(): m.group(2)
                for m in re.finditer(r"^###\s+(.+?)\s*$(.*?)(?=^#{1,3}\s|\Z)", text, re.M | re.S)}
    category = {}
    for c in shares:
        m = re.search(r"^Category:\s*(.+?)\s*$", sections.get(c, ""), re.M)
        if m:
            category[c] = m.group(1)
        else:
            vp.warnings.append(f"criteria note: '{c}' has no 'Category:' line, left out")
    base = yaml.safe_load(PRINT_BASE.read_text(encoding="utf-8")) or {}
    counted = set(re.findall(r'"W ([^"]+)"', str((base.get("formulas") or {}).get("total", ""))))

    # All categories in figure 04's order (so the colours match), then keep the printability ones.
    by_share = sorted(shares, key=lambda c: -shares[c])
    order = list(dict.fromkeys(category[c] for c in by_share if c in category))
    groups = {k: [c for c in by_share if category.get(c) == k] for k in order}
    printish = {k: all(c in counted for c in cs) for k, cs in groups.items()}
    first = {k: i for i, k in enumerate(order)}
    order.sort(key=lambda k: (not printish[k], -cat_w.get(k, 1.0), first[k]))
    hue = {k: CATEGORY_HUES[i % len(CATEGORY_HUES)] for i, k in enumerate(order)}
    tree = {k: groups[k] for k in order if printish[k]}
    other = {k: groups[k] for k in order if not printish[k]}  # e.g. Application
    return tree, cat_w, hue, shares, other


DARKEST, LIGHTEST = -0.30, 0.45  # same shading as figure 04: mix toward black (-) or white (+)


def shade(hexcol: str, t: float) -> str:
    return mix(hexcol, "#000000", -t) if t < 0 else mix(hexcol, "#ffffff", t)


def shades(hue: str, n: int) -> list[str]:
    """Figure 04's colours for a category's criteria: dark (highest weight) to light."""
    return [shade(hue, 0.0 if n == 1 else DARKEST + (LIGHTEST - DARKEST) * k / (n - 1)) for k in range(n)]


def text_on(hexcol: str) -> str:
    r, g, b = (int(hexcol[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return "#ffffff" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.6 else INK


def draw(tree, cat_w, hue, focus, name, shares=None):
    """shares: {criterion: W} to print each criterion's weight in its box; None leaves them out."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, PathPatch
    from matplotlib.path import Path as MPath

    # Layout in inches (the axes fill the figure, 1 data unit = 1 inch), top to bottom.
    COL_W = 3.15                       # width of one category column
    ROOT = dict(cy=1.15, w=2.3, h=0.74)
    CAT = dict(cy=2.55, w=2.75, h=0.66)
    LEAF = dict(y0=3.55, step=0.64, h=0.50, w=2.45, indent=0.32)
    if shares is not None:  # room for the weight at the right of each box
        COL_W += 0.55; LEAF["w"] += 0.55
    ncol = len(tree)
    nmax = max(len(cs) for cs in tree.values())
    width = ncol * COL_W + 0.5
    height = LEAF["y0"] + (nmax - 1) * LEAF["step"] + LEAF["h"] / 2 + 0.45
    xs = {cat: 0.25 + COL_W * (i + 0.5) for i, cat in enumerate(tree)}
    root_x = width / 2

    fig = plt.figure(figsize=(width, height), dpi=220)
    fig.patch.set_facecolor(SURFACE)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width); ax.set_ylim(height, 0); ax.axis("off")

    def box(cx, cy, w, h, face, r=0.14, z=3):
        ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                    facecolor=face, edgecolor="none", zorder=z))

    def curve(x0, y0, x1, y1, color, lw):
        dy = (y1 - y0) * 0.5  # smooth vertical S-curve
        path = MPath([(x0, y0), (x0, y0 + dy), (x1, y1 - dy), (x1, y1)],
                     [MPath.MOVETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4])
        ax.add_patch(PathPatch(path, facecolor="none", edgecolor=color, lw=lw, zorder=1, capstyle="round"))

    for cat, crits in tree.items():
        on = focus is None or focus == cat
        cols = shades(hue[cat], len(crits)) if on else [GREY] * len(crits)
        head = cols[0]                       # category box: the darkest shade, as the 04c rule
        line = head if on else mix(GREY, SURFACE, 0.25)
        cx = xs[cat]
        # root -> category
        curve(root_x, ROOT["cy"] + ROOT["h"] / 2, cx, CAT["cy"] - CAT["h"] / 2, line, 2.6)
        # category box and its weight
        box(cx, CAT["cy"], CAT["w"], CAT["h"], head, r=0.16)
        ax.text(cx, CAT["cy"], cat, ha="center", va="center", fontsize=12.5, fontweight="bold",
                color="#ffffff" if on else "#f4f3ef", zorder=4)
        ax.text(cx, CAT["cy"] + CAT["h"] / 2 + 0.08, f"weight ×{cat_w.get(cat, 1.0):g}", ha="center",
                va="top", fontsize=9, color=MUTED if on else mix(MUTED, SURFACE, 0.45), zorder=4)
        # criteria stacked below on a spine (in figure 04's shades, darkest = highest weight)
        left = cx - (LEAF["indent"] + LEAF["w"]) / 2  # spine + boxes centred under the category
        ys = [LEAF["y0"] + k * LEAF["step"] for k in range(len(crits))]
        ax.plot([left, left], [CAT["cy"] + CAT["h"] / 2 + 0.36, ys[-1]], color=line, lw=1.8, zorder=1,
                solid_capstyle="round")
        for c, ly, col in zip(crits, ys, cols):
            x0 = left + LEAF["indent"]
            ax.plot([left, x0], [ly, ly], color=line, lw=1.8, zorder=1, solid_capstyle="round")
            box(x0 + LEAF["w"] / 2, ly, LEAF["w"], LEAF["h"], col, r=0.12)
            ax.text(x0 + 0.18, ly, c, ha="left", va="center", fontsize=11, zorder=4,
                    color="#ffffff" if on else "#f4f3ef")
            if shares is not None:
                ax.text(x0 + LEAF["w"] - 0.16, ly, f"×{shares[c]:g}", ha="right", va="center", fontsize=10,
                        fontweight="bold", zorder=4, color="#ffffff" if on else "#f4f3ef")

    # root node
    box(root_x, ROOT["cy"], ROOT["w"], ROOT["h"], INK, r=0.2)
    ax.text(root_x, ROOT["cy"], ROOT_LABEL, ha="center", va="center", fontsize=15, fontweight="bold",
            color="#ffffff", zorder=4)

    ax.text(width / 2, 0.42, TITLE, ha="center", va="center", fontsize=15, color=INK)
    outs = vp.save_matplotlib(fig, OUT_DIR, name, formats=("png", "svg"), facecolor=SURFACE)
    plt.close(fig)
    return outs


def draw_suitability(tree, other, cat_w, hue, name, shares=None):
    """Suitability -> Printability (-> its categories -> criteria) and the other categories (e.g.
    Application -> criteria), top to bottom. shares: print each criterion's weight in its box."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, PathPatch
    from matplotlib.path import Path as MPath

    COL_W, BLOCK_GAP = 3.4, 0.45
    TOP = dict(cy=1.15, w=2.3, h=0.74)          # Suitability
    MID = dict(cy=2.45, w=2.75, h=0.70)         # Printability / Application
    CAT = dict(cy=3.75, w=2.75, h=0.66)         # printability categories
    LEAF = dict(y0=4.75, step=0.64, h=0.50, w=2.75, indent=0.32)
    if shares is not None:
        COL_W += 0.5; LEAF["w"] += 0.5
    cols = list(tree) + list(other)
    nmax = max(len(cs) for cs in list(tree.values()) + list(other.values()))
    width = len(cols) * COL_W + BLOCK_GAP + 0.5
    height = LEAF["y0"] + (nmax - 1) * LEAF["step"] + LEAF["h"] / 2 + 0.45
    xs = {}
    for i, cat in enumerate(cols):
        xs[cat] = 0.25 + COL_W * (i + 0.5) + (BLOCK_GAP if cat in other else 0)
    print_x = sum(xs[c] for c in tree) / len(tree)
    top_x = (print_x + sum(xs[c] for c in other) / len(other)) / 2 if other else print_x

    fig = plt.figure(figsize=(width, height), dpi=220)
    fig.patch.set_facecolor(SURFACE)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width); ax.set_ylim(height, 0); ax.axis("off")

    def box(cx, cy, w, h, face, r=0.14, z=3):
        ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                    facecolor=face, edgecolor="none", zorder=z))

    def curve(x0, y0, x1, y1, color, lw):
        dy = (y1 - y0) * 0.5
        path = MPath([(x0, y0), (x0, y0 + dy), (x1, y1 - dy), (x1, y1)],
                     [MPath.MOVETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4])
        ax.add_patch(PathPatch(path, facecolor="none", edgecolor=color, lw=lw, zorder=1, capstyle="round"))

    def label(cx, cy, text, size=12.5):
        ax.text(cx, cy, text, ha="center", va="center", fontsize=size, fontweight="bold", color="#ffffff", zorder=4)

    def weight_under(cx, y, cat):
        ax.text(cx, y + 0.08, f"weight ×{cat_w.get(cat, 1.0):g}", ha="center", va="top", fontsize=9,
                color=MUTED, zorder=4)

    def leaves(cx, y_from, crits, colors, line, y0=None):
        left = cx - (LEAF["indent"] + LEAF["w"]) / 2
        ys = [(LEAF["y0"] if y0 is None else y0) + k * LEAF["step"] for k in range(len(crits))]
        ax.plot([left, left], [y_from, ys[-1]], color=line, lw=1.8, zorder=1, solid_capstyle="round")
        for c, ly, col in zip(crits, ys, colors):
            x0 = left + LEAF["indent"]
            ax.plot([left, x0], [ly, ly], color=line, lw=1.8, zorder=1, solid_capstyle="round")
            box(x0 + LEAF["w"] / 2, ly, LEAF["w"], LEAF["h"], col, r=0.12)
            ax.text(x0 + 0.18, ly, c, ha="left", va="center", fontsize=11, color="#ffffff", zorder=4)
            if shares is not None:
                ax.text(x0 + LEAF["w"] - 0.16, ly, f"×{shares[c]:g}", ha="right", va="center", fontsize=10,
                        fontweight="bold", color="#ffffff", zorder=4)

    PRINT_COL = "#3a3a38"
    # Suitability -> Printability -> categories -> criteria
    curve(top_x, TOP["cy"] + TOP["h"] / 2, print_x, MID["cy"] - MID["h"] / 2, PRINT_COL, 2.8)
    box(print_x, MID["cy"], MID["w"], MID["h"], PRINT_COL, r=0.18)
    label(print_x, MID["cy"], "Printability", 13.5)
    for cat, crits in tree.items():
        colors = shades(hue[cat], len(crits))
        curve(print_x, MID["cy"] + MID["h"] / 2, xs[cat], CAT["cy"] - CAT["h"] / 2, colors[0], 2.4)
        box(xs[cat], CAT["cy"], CAT["w"], CAT["h"], colors[0], r=0.16)
        label(xs[cat], CAT["cy"], cat)
        weight_under(xs[cat], CAT["cy"] + CAT["h"] / 2, cat)
        leaves(xs[cat], CAT["cy"] + CAT["h"] / 2 + 0.36, crits, colors, colors[0])
    # Suitability -> other categories (Application) -> criteria
    for cat, crits in other.items():
        colors = shades(hue[cat], len(crits))
        curve(top_x, TOP["cy"] + TOP["h"] / 2, xs[cat], MID["cy"] - MID["h"] / 2, colors[0], 2.8)
        box(xs[cat], MID["cy"], MID["w"], MID["h"], colors[0], r=0.18)
        label(xs[cat], MID["cy"], cat, 13.5)
        weight_under(xs[cat], MID["cy"] + MID["h"] / 2, cat)
        # its criteria start one row higher (right under it), as it has no category level
        leaves(xs[cat], MID["cy"] + MID["h"] / 2 + 0.36, crits, colors, colors[0], y0=CAT["cy"])

    box(top_x, TOP["cy"], TOP["w"], TOP["h"], INK, r=0.2)
    label(top_x, TOP["cy"], SUIT_LABEL, 15)
    ax.text(width / 2, 0.42, SUIT_TITLE, ha="center", va="center", fontsize=15, color=INK)
    outs = vp.save_matplotlib(fig, OUT_DIR, name, formats=("png", "svg"), facecolor=SURFACE)
    plt.close(fig)
    return outs


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def main():
    tree, cat_w, hue, shares, other = read_structure()
    print("Printability categories: " + "; ".join(f"{k} ×{cat_w.get(k, 1.0):g}: {', '.join(v)}"
                                                  for k, v in tree.items()))
    outs = draw(tree, cat_w, hue, None, "05a_printability_tree")
    for letter, cat in zip("bcdefgh", tree):
        outs += draw(tree, cat_w, hue, cat, f"05{letter}_printability_tree_{slug(cat)}")
    # The overview again, with each criterion's weight (its share of the category) in its box.
    letters = iter("bcdefghijklmnop"[len(tree):])
    outs += draw(tree, cat_w, hue, None, f"05{next(letters)}_printability_tree_weights", shares)
    # The full assessment: Suitability -> Printability + Application, without and with criterion weights.
    if other:
        outs += draw_suitability(tree, other, cat_w, hue, f"05{next(letters)}_suitability_tree")
        outs += draw_suitability(tree, other, cat_w, hue, f"05{next(letters)}_suitability_tree_weights", shares)
    print("Wrote: " + "\n       ".join(vp.rel(p) for p in outs))
    vp.print_warnings()


if __name__ == "__main__":
    main()
