# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "matplotlib", "plotly"]
# ///
"""
Figure 04: scores of the unfilled polymers (candidates and reference materials).

  04a  stacked bars, full assessment (candidates)      -> what each criterion contributes to the total
  04b  stacked bars, printability with references      -> candidates next to ABS / PET-G / PLA
  04c  top 3 side by side (polymers x criteria, grouped) -> where the best three differ (green 5 .. red 1)
  04d  top 3 "choose by priority" cards                -> what each is best for, pros and cons (wording in CARDS)

Nothing about the scoring is written in this script; it is all read from the vault on every run:
  - criteria and weights: the `W <name>` properties of the criteria note
  - categories (one colour each in 04a/04b): the `Category:` line under each `### <criterion>`
  - scoring bands: the bullet lists under each `### <criterion>` in the criteria note
    (a criterion whose bullets aren't numeric, e.g. Fumes, is read as a score from the polymer note)
  - which criteria count, and which polymers are shown: each base's `total` formula and filters
  - values: the polymer notes
The bands are also written in the two bases; the script warns if a base disagrees with the note.

Run from the vault root:
    uv run figures/04_polymer_scores/make.py
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_shared"))
import vaultplot as vp  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent
CATEGORY = vp.VAULT / "notes" / "hardware" / "materials" / "unfilled material categories"
CRITERIA_NOTE = CATEGORY / "Unfilled materials printability evaluation criteria.md"
FULL_BASE = CATEGORY / "Unfilled polymer evaluation matrix.base"
PRINT_BASE = CATEGORY / "Unfilled polymer printability comparison.base"
REFERENCE_FOLDER = "reference"  # polymer notes in a folder with this name are reference materials

NAMES = {"a": "04a_scores_full_assessment", "b": "04b_scores_printability_vs_references",
         "c": "04c_top3_comparison", "d": "04d_top3_cards"}
TITLE_A = "Suitability of unfilled polymers as matrices for 3D-printed soft magnetic compounds"
TITLE_B = "Printability of unfilled polymers compared with common filament materials"
TITLE_C = "Differences between the top {n} soft magnetic matrices"
TOP_N = 3  # how many of the best polymers (by full-assessment total) 04c compares

# Reference palette (dataviz): 8 categorical slots in validated order; criterion i gets slot i.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
# 04c: score 5 green -> 3 neutral grey -> 1 red. The number is always printed in the cell, so the
# score never depends on telling red from green.
DIVERGING = {5: "#1e8e3e", 4: "#9fd3a5", 3: "#d9d8d2", 2: "#f2a7a1", 1: "#d03b3b"}
FAIL = "#d03b3b"        # score 0 (outside the scale, e.g. above the Mahor's 500 °C)
MISSING = "#f0efec"     # no value yet
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#898781", "#e1e0d9", "#fcfcfb"
FONT = "system-ui, -apple-system, Segoe UI, sans-serif"


# ---------- reading the criteria ----------
def criteria_from_note():
    """[(criterion, share W)] in note order, {category: weight C}, and {criterion: section text}."""
    fm = vp.frontmatter(CRITERIA_NOTE)
    shares = [(k[2:], float(v)) for k, v in fm.items() if isinstance(k, str) and k.startswith("W ")]
    cat_weights = {k[2:]: float(v) for k, v in fm.items() if isinstance(k, str) and k.startswith("C ")}
    text = CRITERIA_NOTE.read_text(encoding="utf-8")
    sections = {m.group(1).strip(): m.group(2)
                for m in re.finditer(r"^###\s+(.+?)\s*$(.*?)(?=^#{1,3}\s|\Z)", text, re.M | re.S)}
    return shares, cat_weights, sections


def check_base_terms(base_file: Path, formulas: dict, category: dict):
    """Warn when a base's total multiplies a criterion's W by another category's C (or by none)."""
    total = str(formulas.get("total", ""))
    for term in re.findall(r'if\((.*?), 0\)', total):
        w = re.search(r'"W ([^"]+)"', term)
        if not w:
            continue
        c = re.search(r'"C ([^"]+)"', term)
        want = category.get(w.group(1))
        if not c:
            vp.warnings.append(f"{base_file.name}: '{w.group(1)}' in total has no category weight C")
        elif want and c.group(1) != want:
            vp.warnings.append(f"{base_file.name}: '{w.group(1)}' is multiplied by 'C {c.group(1)}', "
                               f"but its category is '{want}'")


def parse_bands(section: str):
    """Value property and bands from a criterion section, or (None, None) if the bullets aren't numeric.

    Bands: list of (score, lo, hi). Lower-is-better scales (5 is '≤ x') use (lo, hi]; higher-is-better
    scales (5 is '≥ x') use [lo, hi). A value on a limit gets the better score, as the note says.
    """
    m = re.search(r"^Values?:\s*`([^`]+)`", section, re.M)
    prop = m.group(1) if m else None
    bullets = re.findall(r"^-\s*\*\*(\d)\s*:\*\*\s*(.+)$", section, re.M)
    if not prop or not bullets:
        return prop, None
    num = vp.NUM
    parsed = []
    for score, txt in bullets:
        txt = txt.replace(",", ".")
        if r := re.search(rf"({num})\s*[–-]\s*({num})", txt):
            parsed.append((int(score), "range", float(r[1]), float(r[2])))
        elif r := re.search(rf"(≤|<=|≥|>=|<|>)\s*({num})", txt):
            parsed.append((int(score), r[1], float(r[2]), None))
        else:
            return prop, None  # a text bullet: not a numeric scale
    lower_better = parsed[0][1] in ("≤", "<=", "<")
    bands = []
    for score, op, a, b in parsed:
        if op == "range":
            bands.append((score, a, b))
        elif op in ("≤", "<=", "<"):
            bands.append((score, -math.inf, a))
        else:
            bands.append((score, a, math.inf))
    return prop, (lower_better, bands)


def band_score(v: float, scale) -> int:
    lower_better, bands = scale
    for score, lo, hi in bands:
        if (lo < v <= hi) if lower_better else (lo <= v < hi):
            return score
    return 0


def base_info(base_file: Path):
    base = yaml.safe_load(base_file.read_text(encoding="utf-8")) or {}
    formulas = base.get("formulas") or {}
    counted = re.findall(r'"W ([^"]+)"', str(formulas.get("total", "")))
    keep, _ = vp.load_base_filter(base_file)
    return counted, keep, formulas


def check_base_bands(base_file: Path, formulas: dict, scales: dict):
    """Warn when the limits written in a base's formula differ from the criteria note."""
    for name, (prop, scale) in scales.items():
        f = next((v for v in formulas.values() if f'note["{prop}"]' in str(v)
                  and re.search(r"(<=|>=)", str(v)) and "Pass" not in str(v)), None)
        if f is None:
            continue
        in_base = {float(x) for x in re.findall(rf"(?:<=|>=)\s*({vp.NUM})", str(f))}
        in_note = {x for _, lo, hi in scale[1] for x in (lo, hi) if math.isfinite(x)}
        if in_base != in_note:
            vp.warnings.append(f"{base_file.name}: {name} limits {sorted(in_base)} differ from the "
                               f"criteria note {sorted(in_note)}")


# ---------- reading the polymers ----------
def polymer_notes():
    folder = vp.rel(CATEGORY) + "/notes"
    for path in sorted((CATEGORY / "notes").rglob("*.md")):
        rel = vp.rel(path)
        yield path.stem, vp.frontmatter(path), rel, f"/{REFERENCE_FOLDER}/" in "/" + rel[len(folder):]


def score_polymer(fm, criteria, scales):
    """{criterion: (score or None, raw value shown on hover)}."""
    out = {}
    for name, _ in criteria:
        direct = vp.parse_value(fm.get(name))
        if name in scales and direct is not None:  # a score entered on the note overrides the bands
            out[name] = (int(round(direct)), f"{name}: {fm.get(name)} (scored on the note)")
            continue
        if name in scales:
            prop, scale = scales[name]
            raw = fm.get(prop)
            v = vp.parse_value(raw)
            if v is not None and vp.parse_upper(raw) is not None:
                vp.warnings.append(f"{fm.get('_name')}: {prop} is a range ({raw}); the base can't score "
                                   f"ranges, enter one number (the midpoint rule)")
            out[name] = (None if v is None else band_score(v, scale), f"{prop}: {raw if raw not in (None, '') else '–'}")
        else:
            v = vp.parse_value(fm.get(name))
            out[name] = (None if v is None else int(round(v)), f"{name}: {fm.get(name) if fm.get(name) not in (None, '') else '–'}")
    return out


# ---------- drawing ----------
# 04a/04b colours: one hue per category (the `Category:` line of each criterion in the criteria
# note), in category order; inside a category the criteria step from dark (highest weight) to light.
CATEGORY_HUES = ["#2a78d6", "#1baf7a", "#6250d6", "#eb6834", "#e87ba4", "#eda100", "#008300", "#e34948"]
DARKEST, LIGHTEST = -0.30, 0.45  # mix toward black (negative) or white (positive)
OTHER = "Other"  # category for a criterion without a `Category:` line


def _mix(a: str, b: str, t: float) -> str:
    ca, cb = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb))


def category_colours(categories: dict[str, list[str]]) -> dict[str, str]:
    """{category: [criteria, highest weight first]} -> {criterion: colour}.

    Category i gets hue i; its criteria are evenly shaded from dark (first) to light (last).
    """
    out = {}
    for i, (cat, crits) in enumerate(categories.items()):
        hue = CATEGORY_HUES[i % len(CATEGORY_HUES)]
        for k, c in enumerate(crits):
            t = 0.0 if len(crits) == 1 else DARKEST + (LIGHTEST - DARKEST) * k / (len(crits) - 1)
            out[c] = _mix(hue, "#000000", -t) if t < 0 else _mix(hue, "#ffffff", t)
    return out


def group_by_category(crits: list[str], category: dict[str, str], print_crit: list[str],
                      cat_weights: dict[str, float]) -> dict[str, list[str]]:
    """Criteria (highest weight first) -> {category: criteria}. Categories made only of printability
    criteria come first, so 04a and 04b start alike; within that, the highest category weight C first
    (ties: the order the criteria come in)."""
    groups: dict[str, list[str]] = {}
    for c in crits:
        groups.setdefault(category.get(c, OTHER), []).append(c)
    order = list(groups)
    return {k: groups[k] for k in sorted(order, key=lambda k: (any(c not in print_crit for c in groups[k]),
                                                              -cat_weights.get(k, 1.0), order.index(k)))}


def stacked_bars(rows, families, weights, shares, cat_weights, colours, title, name):
    """rows: [(polymer, is_ref, {crit: (score, raw)})] already sorted, top first.
    families: {family: [criteria]} in drawing order (segments run family by family, heaviest first)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    import plotly.graph_objects as go

    criteria = [c for crits in families.values() for c in crits]
    max_total = sum(weights[c] * 5 for c in criteria)
    labels = [p + ("  (reference)" if ref else "") for p, ref, _ in rows]
    n = len(rows)
    has_refs = any(ref for _, ref, _ in rows)

    fig, ax = plt.subplots(figsize=(10, 0.42 * n + 2.0), dpi=200)
    fig.patch.set_facecolor(SURFACE); ax.set_facecolor(SURFACE)
    y = list(range(n))[::-1]
    max_left = 0.0
    for yi, (poly, ref, sc) in zip(y, rows):
        left = 0.0
        for c in criteria:
            s = sc[c][0]
            if not s:
                continue
            w = weights[c] * s
            ax.barh(yi, w, left=left, height=0.62, color=colours[c], edgecolor=SURFACE, linewidth=0.8,
                    alpha=0.5 if ref else 1.0)
            left += w
        missing = sum(1 for c in criteria if sc[c][0] is None)
        x_lab = left + max_total * 0.008
        ax.text(x_lab, yi, f"{left:.2f}".rstrip("0").rstrip("."), va="center", fontsize=9, color=MUTED if ref else INK,
                fontweight="bold", zorder=5, bbox=dict(facecolor=SURFACE, edgecolor="none", pad=1))
        max_left = max(max_left, left)
        if missing:
            ax.annotate(f"{missing} missing", xy=(x_lab, yi), xytext=(6 + 6 * len(f"{left:.2f}".rstrip("0").rstrip(".")), 0),
                        textcoords="offset points", va="center", fontsize=7.5, color=MUTED)
    ax.axvline(max_total, color=MUTED, lw=0.9, ls=(0, (3, 3)))
    ax.annotate(f"max {max_total:.2f}".rstrip("0").rstrip("."), xy=(max_total, 1.0), xycoords=("data", "axes fraction"),
                xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=7.5, color=MUTED)
    if has_refs:
        split = sum(1 for _, ref, _ in rows if not ref)
        ax.axhline(n - split - 0.5, color=GRID, lw=1)
    ax.set_yticks(y); ax.set_yticklabels([p for p, _, _ in rows], fontsize=9.5, color=INK)
    for tick, (_, ref, _) in zip(ax.get_yticklabels(), rows):
        if ref:
            tick.set_color(MUTED); tick.set_fontstyle("italic")
    ax.set_xlim(0, max(max_total * 1.02, max_left + max_total * 0.08)); ax.set_ylim(-0.6, n - 0.4)
    ax.set_xlabel("Weighted score  (category weight × criterion weight × score, summed)", fontsize=8.5, color=MUTED, labelpad=6)
    ax.tick_params(axis="x", colors=MUTED, labelsize=8, length=0); ax.tick_params(axis="y", length=0, pad=6)
    ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)

    # Legend: drawn by hand, right of the bars, in points so the spacing is the same in every figure.
    # A bold heading per category; per criterion a swatch, its name, and the weight below in grey
    # (as in 04c). Order = bar order.
    from matplotlib.transforms import ScaledTranslation
    def at(dx, dy):  # offset in points from the axes' top-right corner
        return ax.transAxes + ScaledTranslation(dx / 72, dy / 72, fig.dpi_scale_trans)
    X0, SW, y_pt = 18, 9, 0
    for k, (cat, crits) in enumerate(families.items()):
        if k:
            y_pt -= 9
        head = ax.text(1.0, 1.0, cat, transform=at(X0, y_pt), fontsize=9, fontweight="bold", color=INK,
                       va="top", ha="left", clip_on=False)
        head_w = head.get_window_extent(fig.canvas.get_renderer()).width / fig.dpi * 72  # points
        ax.text(1.0, 1.0, f"weight ×{cat_weights.get(cat, 1.0):g}", transform=at(X0 + head_w + 6, y_pt - 1.5),
                fontsize=7.5, color=MUTED, va="top", ha="left", clip_on=False)
        y_pt -= 17
        for c in crits:
            # swatch: SW x SW points, its top-left at (X0, y_pt) from the corner
            ax.add_artist(Rectangle((0, 0), SW / 72, SW / 72, facecolor=colours[c], edgecolor="none",
                                    clip_on=False,
                                    transform=fig.dpi_scale_trans + ScaledTranslation(1, 1, ax.transAxes)
                                    + ScaledTranslation(X0 / 72, (y_pt - SW) / 72, fig.dpi_scale_trans)))
            ax.text(1.0, 1.0, c, transform=at(X0 + SW + 6, y_pt + 0.5), fontsize=8.5, color=INK,
                    va="top", ha="left", clip_on=False)
            ax.text(1.0, 1.0, f"weight ×{shares[c]:g}", transform=at(X0 + SW + 6, y_pt - 10.5), fontsize=7,
                    color=MUTED, va="top", ha="left", clip_on=False)
            y_pt -= 26
    # Title centred over everything drawn (tick labels, bars and legend), measured before it is added.
    fig.canvas.draw()
    bb = fig.get_tightbbox(fig.canvas.get_renderer())  # inches
    xc = (bb.x0 + bb.x1) / 2 / fig.get_figwidth()
    ax.annotate(title, xy=(xc, 1.0), xycoords=(fig.transFigure, ax.transAxes), xytext=(0, 18),
                textcoords="offset points", ha="center", va="bottom", fontsize=12.5, color=INK)
    outs = vp.save_matplotlib(fig, OUT_DIR, name, facecolor=SURFACE)
    plt.close(fig)

    gfig = go.Figure()
    for fam, crits in families.items():
        for c in crits:
            xs, hover = [], []
            for poly, ref, sc in rows:
                s, raw = sc[c]
                xs.append(weights[c] * s if s else 0)
                hover.append(f"<b>{poly}</b><br>{c}: score {s if s is not None else '–'} × {shares[c]:g}"
                             f" × {cat_weights.get(fam, 1.0):g} = {weights[c] * s if s else 0:g}<br>{raw}")
            gfig.add_bar(y=labels, x=xs, orientation="h", marker_color=colours[c],
                         name=f"{c}<br><span style='font-size:10px;color:{MUTED}'>weight ×{shares[c]:g}</span>",
                         legendgroup=fam, legendgrouptitle_text=f"<b>{fam}</b> <span style='color:{MUTED}'>weight ×{cat_weights.get(fam, 1.0):g}</span>",
                         opacity=1.0, marker_line=dict(color=SURFACE, width=1), hovertext=hover, hoverinfo="text")
    gfig.add_vline(x=max_total, line_dash="dot", line_color=MUTED, annotation_text=f"max {max_total:g}",
                   annotation_font_color=MUTED)
    gfig.update_layout(barmode="stack", font=dict(family=FONT, color=INK),
                       title=dict(text=title, x=0.5, xanchor="center"),
                       paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, height=max(40 * n + 200, 620),
                       yaxis=dict(autorange="reversed"), margin=dict(t=90),
                       xaxis=dict(gridcolor=GRID, title="Weighted score  (category weight × criterion weight × score, summed)",
                                  range=[0, max_total * 1.02]),
                       legend=dict(orientation="v", x=1.02, y=1, tracegroupgap=14, groupclick="toggleitem"))
    outs.append(vp.save_plotly_html(gfig, OUT_DIR, name))
    return outs


def top_comparison(rows, families, weights, shares, cat_weights, colours, name):
    """Top polymers as rows, criteria as columns grouped by category, green (5) -> grey (3) -> red (1).

    families: {category: [criteria, highest weight first]} in the same order as 04a. Each category has
    a heading with a rule in its 04a colour. Columns where all polymers score the same are faded, so
    the columns that tell them apart stand out. The score key sits under the grid.
    """
    import textwrap
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    import plotly.graph_objects as go

    criteria = [c for cs in families.values() for c in cs]
    polys = [p for p, _, _ in rows]
    totals = [sum(weights[c] * sc[c][0] for c in criteria if sc[c][0]) for _, _, sc in rows]
    m = len(polys)

    def same(c):  # all polymers have the same score (a missing value next to a score differs)
        return len({sc[c][0] for _, _, sc in rows}) == 1

    def cell(s):
        if s is None:
            return SURFACE, "–", MUTED
        if s == 0:
            return FAIL, "0", "#ffffff"
        return DIVERGING[s], str(s), "#ffffff" if s in (1, 5) else INK

    # Column x positions (1 unit per cell); a gap between categories.
    # Each category ends with a narrower "category score" column (separated by a small gap).
    GAP, TGAP, TW = 0.35, 0.12, 1.0
    xs, tx, groups, x = {}, {}, [], 0.0  # groups: (category, x0, x1, criteria)
    for k, (cat, crits) in enumerate(families.items()):
        if k:
            x += GAP
        x0 = x
        for c in crits:
            xs[c] = x; x += 1
        x += TGAP; tx[cat] = x; x += TW
        groups.append((cat, x0, x, crits))
    width = x

    def cat_score(sc, crits):  # share-weighted average score of a category (1-5), over criteria with a value
        got = [c for c in crits if sc[c][0] is not None]
        return sum(shares[c] * sc[c][0] for c in got) / sum(shares[c] for c in got) if got else None

    U = 0.8  # inches per cell
    X_MIN, Y_MIN, Y_MAX = -1.9, -2.15, m + 0.8
    fig = plt.figure(figsize=(U * (width - X_MIN + 0.2), U * (Y_MAX - Y_MIN)), dpi=200)
    fig.patch.set_facecolor(SURFACE)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_facecolor(SURFACE)
    ax.set_xlim(X_MIN, width + 0.2); ax.set_ylim(Y_MAX, Y_MIN)  # set early: header layout is measured

    # Cells.
    for i, (_, _, sc) in enumerate(rows):
        for c in criteria:
            fill, txt, tcol = cell(sc[c][0])
            faded = same(c)
            ax.add_patch(Rectangle((xs[c], i), 1, 1, facecolor=fill, edgecolor=SURFACE, lw=1.2,
                                   alpha=0.4 if faded else 1.0))
            ax.text(xs[c] + 0.5, i + 0.5, txt, ha="center", va="center", fontsize=12,
                    color=MUTED if faded else tcol, fontweight="normal" if faded else "bold")

    # Category score cells: coloured by the nearest whole score, outlined so they read as totals.
    for i, (_, _, sc) in enumerate(rows):
        for cat, crits in families.items():
            v = cat_score(sc, crits)
            fill = SURFACE if v is None else (FAIL if round(v) == 0 else DIVERGING[max(1, min(5, round(v)))])
            ax.add_patch(Rectangle((tx[cat], i), TW, 1, facecolor=fill, edgecolor=SURFACE, lw=1.2))
            ax.add_patch(Rectangle((tx[cat] + 0.03, i + 0.03), TW - 0.06, 0.94, facecolor="none",
                                   edgecolor=INK, lw=1.1))  # thin outline inside the cell marks it as a total
            tcol = MUTED if v is None else ("#ffffff" if round(v) in (1, 5) else INK)
            ax.text(tx[cat] + TW / 2, i + 0.5, "–" if v is None else f"{v:.1f}", ha="center", va="center",
                    fontsize=12, color=tcol, fontweight="bold")

    # Column headers: category heading with a coloured rule, then criterion name and weight.
    rend = fig.canvas.get_renderer()

    def data_width(txt):
        bb = txt.get_window_extent(rend)
        (a, _), (b, _) = ax.transData.inverted().transform([(bb.x0, 0), (bb.x1, 0)])
        return b - a

    for cat, x0, x1, crits in groups:
        # Category name in bold with its weight in grey after it, centred together over the group.
        head = ax.text(0, -1.12, cat, ha="left", va="bottom", fontsize=9.5, fontweight="bold", color=INK)
        wt = ax.text(0, -1.12, f"weight ×{cat_weights.get(cat, 1.0):g}", ha="left", va="bottom",
                     fontsize=7.5, color=MUTED)
        hw, ww, gap = data_width(head), data_width(wt), 0.12
        start = (x0 + x1) / 2 - (hw + gap + ww) / 2
        head.set_x(start); wt.set_x(start + hw + gap)
        ax.plot([x0 + 0.04, x1 - 0.04], [-1.02, -1.02], color=colours[crits[0]], lw=5,
                solid_capstyle="butt")
        for c in crits:
            faded = same(c)
            ax.text(xs[c] + 0.5, -0.36, textwrap.fill(c, 12, break_long_words=False), ha="center", va="bottom", fontsize=7.6,
                    color=MUTED if faded else INK, linespacing=1.05)
            ax.text(xs[c] + 0.5, -0.1, f"×{shares[c]:g}", ha="center", va="bottom", fontsize=7,
                    color=MUTED)
        ax.text(tx[cat] + TW / 2, -0.36, "Category\nscore", ha="center", va="bottom", fontsize=7.6,
                fontweight="bold", color=INK, linespacing=1.05)
        ax.text(tx[cat] + TW / 2, -0.1, "weighted avg.", ha="center", va="bottom", fontsize=7, color=MUTED)

    # Row labels: rank, polymer, total.
    for i, (p, t) in enumerate(zip(polys, totals)):
        ax.text(-0.18, i + 0.42, f"#{i + 1}  {p}", ha="right", va="center", fontsize=12.5,
                fontweight="bold", color=INK)
        ax.text(-0.18, i + 0.74, f"{t:.2f}".rstrip("0").rstrip(".") + " pts", ha="right", va="center", fontsize=8.5, color=MUTED)

    # Score key, under the grid.
    ky = m + 0.45
    ax.text(0, ky, "Score", ha="left", va="center", fontsize=8.5, fontweight="bold", color=INK)
    kx = 0.85
    for k, s in enumerate((5, 4, 3, 2, 1)):
        ax.add_patch(Rectangle((kx + k * 0.42, ky - 0.19), 0.42, 0.38, facecolor=DIVERGING[s], edgecolor="none"))
        ax.text(kx + k * 0.42 + 0.21, ky, str(s), ha="center", va="center", fontsize=7.5,
                color="#ffffff" if s in (1, 5) else INK)
    ax.text(kx + 5 * 0.42 + 0.15, ky, f"5 = best, 1 = worst     faded column = same score for all {m}     category score = weighted average of its criteria (1–5)"
            , ha="left", va="center", fontsize=8, color=MUTED)

    ax.set_xlim(X_MIN, width + 0.2); ax.set_ylim(Y_MAX, Y_MIN)
    ax.axis("off")
    # Title centred over everything drawn, measured after layout.
    fig.canvas.draw()
    bb = ax.get_tightbbox(fig.canvas.get_renderer())
    (x0, _), (x1, _) = ax.transData.inverted().transform([(bb.x0, 0), (bb.x1, 0)])
    ax.text((x0 + x1) / 2, -1.75, TITLE_C.format(n=m), fontsize=13, color=INK, ha="center", va="center")
    outs = vp.save_matplotlib(fig, OUT_DIR, name, facecolor=SURFACE)
    plt.close(fig)

    # Interactive version: same layout, category and criterion as a two-level x axis.
    cats = [cat for cat, cs in families.items() for _ in cs]
    z, text, hover = [], [], []
    for p, _, sc in rows:
        zr, tr, hr = [], [], []
        for c in criteria:
            s, raw = sc[c]
            zr.append(s); tr.append("–" if s is None else str(s))
            hr.append(f"<b>{p}</b><br>{c} (×{weights[c]:g}): {s if s is not None else '–'}<br>{raw}"
                      + (f"<br><i>same for all {m}</i>" if same(c) else ""))
        z.append(zr); text.append(tr); hover.append(hr)
    scale = []
    for k in range(0, 6):  # discrete bands 0..5 over zmin -0.5 .. zmax 5.5
        col = FAIL if k == 0 else DIVERGING[k]
        scale += [[k / 6, col], [(k + 1) / 6, col]]
    gfig = go.Figure(go.Heatmap(z=z, x=[[f"{k} (×{cat_weights.get(k, 1.0):g})" for k in cats], [f"{c} (×{shares[c]:g})" for c in criteria]],
                                y=[f"#{i + 1} {p} ({t:g} pts)" for i, (p, t) in enumerate(zip(polys, totals))],
                                text=text, texttemplate="%{text}", hovertext=hover, hoverinfo="text",
                                zmin=-0.5, zmax=5.5, colorscale=scale, showscale=False, xgap=2, ygap=2))
    gfig.update_layout(title=dict(text=TITLE_C.format(n=m), x=0.5), font=dict(family=FONT, color=INK),
                       paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, height=90 * m + 260,
                       yaxis=dict(autorange="reversed"), xaxis=dict(side="top"))
    outs.append(vp.save_plotly_html(gfig, OUT_DIR, name))
    return outs


# ---------- 04d: "choose by priority" cards for the top 3 ----------
TITLE_D = "Choosing between the top {n} matrices"
# The wording of each card: (best for, pros, cons). It is a conclusion drawn from the scores and the
# notes, so update it when the conclusion changes. Cards follow the full-assessment ranking; a
# polymer that reaches the top 3 without a card here is reported. {property name} in a line is
# replaced by that polymer's note value, {chamber} by what its Chamber score means.
CARDS = {
    "PA12": ("Magnetic performance",
             ["Highest permeability", "Most soft magnetic compounds"],
             ["Few other functional compounds"]),
    "PA6": ("Multi-material printing",
            ["Most other functional compounds", "High heat resistance"],
            ["Absorbs the most moisture", "Lower permeability than PA12"]),
    "PPS": ("Long-term stability",
            ["Least affected by moisture and heat", "Expected to stay stable longest"],
            ["Hardest to print", "Needs a heated chamber"]),
}
CARD_FOOTNOTE = "Relative to each other, for the unfilled matrices and the compounds collected in this survey."
CHAMBER_TEXT = {5: "Prints on an open printer", 3: "Needs an enclosure", 1: "Needs a heated chamber"}
CARD_BG, PRO, CON = "#f1f0ec", "#1e8e3e", "#d03b3b"   # green / red as the 04c score scale


def card_values(polymer: str) -> dict:
    fm = vp.frontmatter(CATEGORY / "notes" / f"{polymer}.md") or {}
    if not fm:
        fm = next((f for p in (CATEGORY / "notes").rglob(f"{polymer}.md") if (f := vp.frontmatter(p))), {})
    v = {k: str(x).strip('"') for k, x in fm.items() if x not in (None, "")}
    score = vp.parse_value(fm.get("Chamber"))
    v["chamber"] = CHAMBER_TEXT.get(int(score), f"Chamber score {score:g}") if score is not None else "?"
    return v


def fill(text: str, v: dict) -> str:
    """Replace each {property name} with the note value (names may contain dots, so no str.format)."""
    def one(m):
        if m.group(1) not in v:
            vp.warnings.append(f"04d card text asks for '{m.group(1)}', which the note does not have")
        return v.get(m.group(1), "?")
    return re.sub(r"\{([^{}]+)\}", one, text)


def top_cards(polymers, name):
    """One card per polymer (in ranking order): what it is best for, pros (green +), cons (red -)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Circle

    cards = []
    for p in polymers:
        if p in CARDS:
            cards.append((p, *CARDS[p]))
        else:
            vp.warnings.append(f"04d: '{p}' is in the top {len(polymers)} but has no card in CARDS; left out")
    if not cards:
        return []
    STEP = 0.46                 # line spacing, inches (1 data unit = 1 inch)
    n_lines = max(len(pr) + len(co) for _, _, pr, co in cards)
    W, H = 4.0, 1.05 + 0.42 + n_lines * STEP + 0.12 + 0.25
    GAP, MX, TOP = 0.35, 0.3, 0.95
    width = len(cards) * W + (len(cards) - 1) * GAP + 2 * MX
    height = TOP + H + 0.7
    fig = plt.figure(figsize=(width, height), dpi=220)
    fig.patch.set_facecolor(SURFACE)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width); ax.set_ylim(height, 0); ax.axis("off")

    for i, (poly, best, pros, cons) in enumerate(cards):
        v = card_values(poly)
        x0, y0 = MX + i * (W + GAP), TOP
        ax.add_patch(FancyBboxPatch((x0, y0), W, H, boxstyle="round,pad=0,rounding_size=0.18",
                                    facecolor=CARD_BG, edgecolor="none", zorder=1))
        ax.add_patch(FancyBboxPatch((x0, y0), W, 1.05, boxstyle="round,pad=0,rounding_size=0.18",
                                    facecolor=INK, edgecolor="none", zorder=2))
        ax.add_patch(plt.Rectangle((x0, y0 + 0.75), W, 0.30, facecolor=INK, edgecolor="none", zorder=2))
        ax.text(x0 + W / 2, y0 + 0.40, poly, ha="center", va="center", fontsize=21, fontweight="bold",
                color="#ffffff", zorder=3)
        ax.text(x0 + W / 2, y0 + 0.80, best, ha="center", va="center", fontsize=11.5, color="#d9d8d2", zorder=3)
        y = y0 + 1.45
        for items, col, sign in ((pros, PRO, "+"), (cons, CON, "−")):
            for item in items:
                ax.add_patch(Circle((x0 + 0.38, y), 0.14, facecolor=col, edgecolor="none", zorder=3))
                ax.text(x0 + 0.38, y - 0.005, sign, ha="center", va="center", fontsize=12, fontweight="bold",
                        color="#ffffff", zorder=4)
                ax.text(x0 + 0.65, y, fill(item, v), ha="left", va="center", fontsize=11.5, color=INK, zorder=3)
                y += STEP
            y += 0.12

    ax.text(width / 2, 0.45, TITLE_D.format(n=len(cards)), ha="center", va="center", fontsize=15, color=INK)
    ax.text(width / 2, TOP + H + 0.35, CARD_FOOTNOTE, ha="center", va="center", fontsize=9.5, color=MUTED)
    outs = vp.save_matplotlib(fig, OUT_DIR, name, formats=("png", "svg"), facecolor=SURFACE)
    plt.close(fig)
    return outs


# ---------- main ----------
def main():
    shares_list, cat_weights, sections = criteria_from_note()
    shares = dict(shares_list)
    # Categories, from the `Category:` line of each criterion in the criteria note.
    category = {}
    for c in shares:
        m = re.search(r"^Category:\s*(.+?)\s*$", sections.get(c, ""), re.M)
        if m:
            category[c] = m.group(1)
        else:
            vp.warnings.append(f"criteria note: '{c}' has no 'Category:' line, drawn under '{OTHER}'")
    # Two-level weights: effective weight = category weight C x share W. Shares in a category sum to 1.
    for cat in dict.fromkeys(category.get(c, OTHER) for c in shares):
        s = sum(shares[c] for c in shares if category.get(c, OTHER) == cat)
        if abs(s - 1) > 0.005:
            vp.warnings.append(f"criteria note: shares (W) in '{cat}' add up to {s:g}, not 1")
        if cat not in cat_weights:
            vp.warnings.append(f"criteria note: no 'C {cat}' category weight, counted as 1")
    weights = {c: shares[c] * cat_weights.get(category.get(c, OTHER), 1.0) for c in shares}
    weights_list = [(c, weights[c]) for c, _ in shares_list]
    scales = {}
    for c, _ in weights_list:
        prop, scale = parse_bands(sections.get(c, ""))
        if scale:
            scales[c] = (prop, scale)

    full_counted, full_keep, full_f = base_info(FULL_BASE)
    print_counted, print_keep, print_f = base_info(PRINT_BASE)
    check_base_bands(FULL_BASE, full_f, scales)
    check_base_bands(PRINT_BASE, print_f, scales)
    check_base_terms(FULL_BASE, full_f, category)
    check_base_terms(PRINT_BASE, print_f, category)
    for c in set(full_counted) | set(print_counted):
        if c not in weights:
            vp.warnings.append(f"a base counts '{c}', but the criteria note has no 'W {c}'")
    # Highest weight first in every figure (stable sort: equal weights keep the criteria note's order).
    by_weight = sorted((c for c, _ in weights_list), key=lambda c: -weights[c])
    full_crit = [c for c in by_weight if c in full_counted]
    print_crit = [c for c in by_weight if c in print_counted]

    polymers = []
    for name, fm, rel, is_ref in polymer_notes():
        fm = dict(fm or {}); fm["_name"] = name
        polymers.append((name, fm, rel, is_ref, score_polymer(fm, weights_list, scales)))

    def total(sc, crit):  # points: sum of C x W x score
        return sum(weights[c] * sc[c][0] for c in crit if sc[c][0])

    full_rows = sorted([(n, r, sc) for n, fm, rel, r, sc in polymers if full_keep(fm, rel)],
                       key=lambda x: -total(x[2], full_crit))
    print_rows = sorted([(n, r, sc) for n, fm, rel, r, sc in polymers if print_keep(fm, rel)],
                        key=lambda x: (x[1], -total(x[2], print_crit)))
    full_names = {n for n, _, _ in full_rows}
    heat_rows = full_rows + [r for r in print_rows if r[0] not in full_names]

    print("Category weights: " + ", ".join(f"{k} ×{v:g}" for k, v in cat_weights.items()))
    print(f"Criteria, effective weight C×W: {', '.join(f'{c} ×{weights[c]:g}' for c in weights)}")
    print(f"  scored from bands: {', '.join(f'{c} <- {scales[c][0]}' for c in scales)}")
    print(f"  read as scores from the notes: {', '.join(c for c in weights if c not in scales)}")
    print(f"Full assessment ({FULL_BASE.name}): {len(full_rows)} polymers, {len(full_crit)} criteria")
    print(f"Printability ({PRINT_BASE.name}): {len(print_rows)} polymers, {len(print_crit)} criteria")
    print(f"{'Polymer':<12}{'full':>8}{'print':>9}  missing")
    for n, r, sc in heat_rows:
        miss = [c for c in (print_crit if r else full_crit) if sc[c][0] is None]
        print(f"{n + (' (ref)' if r else ''):<12}{'' if r else f'{total(sc, full_crit):.2f}':>8}"
              f"{total(sc, print_crit):>9.2f}  {', '.join(miss) or '-'}")

    # Colours are set once from all criteria, so a criterion has the same colour in 04a and 04b.
    families_full = group_by_category(full_crit, category, print_crit, cat_weights)
    families_print = group_by_category(print_crit, category, print_crit, cat_weights)
    colours = category_colours(group_by_category(by_weight, category, print_crit, cat_weights))
    print("Categories: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in families_full.items()))

    outs = []
    outs += stacked_bars(full_rows, families_full, weights, shares, cat_weights, colours,
                         TITLE_A, NAMES["a"])
    outs += stacked_bars(print_rows, families_print, weights, shares, cat_weights, colours,
                         TITLE_B, NAMES["b"])
    outs += top_comparison(full_rows[:TOP_N], families_full, weights, shares, cat_weights, colours, NAMES["c"])
    outs += top_cards([n for n, _, _ in full_rows[:TOP_N]], NAMES["d"])
    print("Wrote: " + "\n       ".join(vp.rel(p) for p in outs))
    vp.print_warnings()


if __name__ == "__main__":
    main()
