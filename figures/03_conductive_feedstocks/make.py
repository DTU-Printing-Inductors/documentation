# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "matplotlib", "plotly"]
# ///
"""
Figure 03: conductive feedstocks resistivity map: an overview figure and a zoom on the near-metal window.

Reads the entries listed by the first view of notes/hardware/Conductive feedstocks/Conductive feedstocks.base.
Each entry picks its figure(s) with the `Plots` property (Overview / Zoom). An entry with
`Source note: "[[...]]"` takes its values from the linked material note.

03c (state of the art by category) takes its rows from the category notes: each folder in
Conductive feedstocks/State of the art/ that holds a note of its own name is a category, and its row holds the
materials linked in that note's `## Material selection` table.

03e_ranking_build/ (8 frames for slides) ranks the same categories with the scores on their notes and the
`W <criterion>` weights of State-of-the-art evaluation criteria.md: empty frame, sintering categories removed,
one criterion added per frame (highest weight first, 03d's row order), then sorted by total.

Run from anywhere:   uv run figures/03_conductive_feedstocks/make.py
Writes 03a_feedstock_overview, 03b_feedstock_state_of_the_art and 03c_feedstock_categories (png|html) next to this script.
"""
from __future__ import annotations

import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_shared"))
import vaultplot as vp  # noqa: E402  (shared base-filter, value-parsing and saving helpers)
from vaultplot import compile_filter, frontmatter, parse_upper, parse_value  # noqa: E402

# ---------- settings (the only things meant to be edited) ----------
VAULT = vp.VAULT
FEEDSTOCK_DIR = VAULT / "notes" / "hardware" / "Conductive feedstocks"
BASE_FILE = FEEDSTOCK_DIR / "Conductive feedstocks.base"
SOTA_DIR = FEEDSTOCK_DIR / "State of the art"   # one folder per category, holding <category>.md and its entries
OUT_DIR = Path(__file__).resolve().parent
OVERVIEW_NAME = "03a_feedstock_overview"
ZOOM_NAME = "03b_feedstock_state_of_the_art"
OVERVIEW_TITLE = "Overview of conductive material extrusion feedstocks"
ZOOM_TITLE = "Notable state-of-the-art Material Extrusion feedstocks"

VOL_KEY = "Volume resistivity (Ω·m)"
SURF_KEY = "Surface resistance (Ω)"

ZOOM_WINDOW = (1e-8, 1e-3)   # Ω·m, the near-metal window

ROW_ORDER = [
    "Unfilled thermoplastics (reference)",
    "Antistatic",
    "ESD / static dissipative",
    "Carbon fibre-filled",
    "Carbon black",
    "Graphene / CNT",
    "Metal-polymer",
    "Metals",
    "Bulk metals (reference)",
]
BAND_CATEGORY = "Bands"
# Overview row for each state-of-the-art group (and the old bound-metal area). The overview splits the metal side by
# what carries the current: metal particles held in a polymer, or metal with no polymer in the conducting path.
# Entries of these groups are drawn in the overview whether or not their `Plots` lists Overview.
OVERVIEW_ROW_OF = {
    "Metal-filled polymers": "Metal-polymer",
    "Low-melt alloy hybrids": "Metal-polymer",
    "Cured inks and pastes": "Metal-polymer",
    "Low-melt alloy filaments": "Metals",
    "Liquid metals": "Metals",
    "Sintered metals": "Metals",
    "Bound metal / MIM (sintered)": "Metals",
}

# Overview: colour = row (fixed per row, never by rank). Dataviz reference palette in its validated order.
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#e87ba4", "#4a3aa7", "#e34948"]
ROW_COLOURS = {
    "ESD / static dissipative": PALETTE[3],
    "Carbon fibre-filled": PALETTE[4],
    "Carbon black": PALETTE[1],
    "Graphene / CNT": PALETTE[2],
    "Metal-polymer": PALETTE[0],
    "Metals": PALETTE[5],
    "Antistatic": PALETTE[3],  # same hue as ESD (static control), drawn lighter via ROW_ALPHA
}
ROW_ALPHA = {"Antistatic": 0.45}  # bar opacity per row; default 0.9
GREY = "#a8a69e"
INK = "#52514e"
BAND_FILL = ["#ecebe7", "#dedcd6"]  # alternating band tints

# State of the art: rows = availability (from `Commercial status`), colour = material family (`Plot category`)
ZOOM_ROWS = {
    "Commercial AM feedstock": "Commercially available",
    "Commercial molding-only": "Commercially available",
    "Research": "Research (papers)",
    "Patent": "Patents",
    "Reference": "Bulk metals",
}
ZOOM_ROW_ORDER = ["Commercially available", "Research (papers)", "Patents", "Bulk metals"]
RHO_CU = 1.7241e-8          # Ω·m, 100 % IACS; the state-of-the-art top axis is ρ / RHO_CU
REF_EMPHASIS = {"copper"}   # reference lines drawn darker (others lighter)
COPPER_REF = {"lo": RHO_CU, "hi": None}  # overview: the single dashed reference line (also kept inside the x range)
ZOOM_ROW_COLOURS = {  # colour repeats the row, so availability reads at a glance
    "Commercially available": PALETTE[0],
    "Research (papers)": PALETTE[2],
    "Patents": PALETTE[1],
    "Bulk metals": INK,
}

MARKERS = {"filament": ("o", "circle"), "pellet": ("s", "square"), "ink": ("^", "triangle-up"),
           "other": ("D", "diamond")}
FORMAT_LABEL = {"filament": "Filament", "pellet": "Pellets", "ink": "Ink / paste", "other": "Molded / other"}
TITLE_SIZE = 15    # figure title font size, pt (HTML uses TITLE_SIZE + 5 px)
POINT_D = 7.0      # marker diameter, pt
BAR_W = 9.0        # range bar width in the state-of-the-art plot, pt
OVERVIEW_BAR_H = 1.0   # overview bar height in row units (1.0 = bars fill the row up to the dividers)
ROW_LABEL_CHAR_PT = 4.7  # approx. width of one 8.5 pt character, for fitting row names beside bars
ROW_LABEL_PAD_DEC = 0.25  # gap between a bar and its row name, decades
SINGLE_HALF_DEC = 0.15  # overview: a row with one value gets a bar of ±this many decades
POINT_PX = 10
BAR_PX = 10

warnings = vp.warnings  # compile_filter reports into the shared list


# ---------- loading ----------
def load_base_filter():
    base = yaml.safe_load(BASE_FILE.read_text(encoding="utf-8")) or {}
    view = (base.get("views") or [{}])[0]
    top, view_f = compile_filter(base.get("filters")), compile_filter(view.get("filters"))
    return (lambda n, p: top(n, p) and view_f(n, p)), view.get("name")


def as_list(v):
    if v is None or v == "n/a":
        return []
    return [str(x).strip() for x in v] if isinstance(v, list) else [s.strip() for s in str(v).split(",") if s.strip()]


def clean(v, default="n/a"):
    if v is None or (isinstance(v, str) and not v.strip()):
        return default
    s = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
    return s.replace("[[", "").replace("]]", "")


def fmt_kind(v) -> str:
    s = str(v or "").lower()
    if "pellet" in s:
        return "pellet"
    if "filament" in s:
        return "filament"
    if "ink" in s or "paste" in s:
        return "ink"
    return "other"


def build_index():
    """All vault notes by relative path (no .md) and by basename, for wikilink resolution."""
    by_path, by_name = {}, defaultdict(list)
    for path in VAULT.rglob("*.md"):
        rel = path.relative_to(VAULT).as_posix()
        if rel.startswith(".") or "/." in rel:
            continue
        by_path[rel[:-3]] = path
        by_name[path.stem].append(path)
    return by_path, by_name


def resolve(link, by_path, by_name, owner):
    m = re.search(r"\[\[([^\]|#]+)", str(link))
    if not m:
        warnings.append(f"{owner}: Source note is not a wikilink: {link}")
        return None
    target = m.group(1).strip().removesuffix(".md")
    if target in by_path:
        return by_path[target]
    hits = by_name.get(target.split("/")[-1], [])
    if len(hits) == 1:
        return hits[0]
    warnings.append(f"{owner}: Source note [[{target}]] " + ("is ambiguous" if hits else "not found"))
    return None


def collect():
    keep, view_name = load_base_filter()
    by_path, by_name = build_index()
    rows, skipped, unresolved = [], [], []
    for rel_noext, path in by_path.items():
        rel = rel_noext + ".md"
        n_warn = len(warnings)
        fm = frontmatter(path)
        if not fm or not keep(fm, rel):
            del warnings[n_warn:]  # frontmatter problems in notes outside the base aren't ours to report
            continue
        values = fm
        src_name = "n/a"
        if fm.get("Source note") not in (None, "", "n/a"):
            src = resolve(fm["Source note"], by_path, by_name, path.stem)
            if src is None:
                unresolved.append(path.stem)
                continue
            values, src_name = frontmatter(src), src.stem
        vol_raw, surf_raw = values.get(VOL_KEY), values.get(SURF_KEY)
        lo, hi, basis = parse_value(vol_raw), parse_upper(vol_raw), "volume"
        if lo is None and parse_value(surf_raw) is not None:
            lo, hi, basis = parse_value(surf_raw), parse_upper(surf_raw), "surface"
        if lo is None:
            skipped.append(path.stem)
            continue
        fmt = values.get("Feedstock format")
        if fmt in (None, "", "n/a"):
            fmt = fm.get("Feedstock format")
        rows.append({
            "note": path.stem,
            "type": str(fm.get("Entry type") or "Product"),
            "plots": as_list(fm.get("Plots")),
            "category": str(fm.get("Plot category") or "Uncategorised"),
            "status": str(fm.get("Commercial status") or "n/a"),
            "label": str(fm.get("Plot label") or path.stem),
            "manufacturer": clean(values.get("Manufacturer")),
            "format": fmt_kind(fmt),
            "format_raw": clean(fmt),
            "lo": lo, "hi": hi, "basis": basis,
            "raw": clean(vol_raw if basis == "volume" else surf_raw),
            "sinter": bool(fm.get("Requires sintering")),
            "value_basis": clean(fm.get("Value basis")),
            "source": src_name,
            "refs": as_list(fm.get("References")),
            "to_validate": str(fm.get("Status") or "").lower().startswith("to validate"),
            "printed": fm.get("Printed"),          # True / False, None = not set
            "context": bool(fm.get("Context only")),
            "tag": str(fm.get("Plot tag") or "").strip(),  # short status note shown in 03f
            "group": str(fm.get("Plot group") or "").strip(),  # 03f section heading (story order in FOCUS_SECTIONS)
            "rel": rel,
        })
    return rows, skipped, unresolved, view_name


# ---------- layout helpers ----------
def rows_for(entries, row_order=ROW_ORDER):
    present = {e["category"] for e in entries if e["type"] != "Band"}
    order = [r for r in row_order if r in present] + sorted(present - set(row_order))
    return {r: i for i, r in enumerate(order)}, order


def band_lanes(bands):
    """Greedy lanes so overlapping bands (e.g. EMI inside Conductive) sit on separate strips."""
    lanes = []
    for b in sorted(bands, key=lambda b: -(b["hi"] or b["lo"])):
        for k, lane in enumerate(lanes):
            if all(b["lo"] >= o["hi"] or (b["hi"] or b["lo"]) <= o["lo"] for o in lane):
                lane.append(b); b["lane"] = k
                break
        else:
            lanes.append([b]); b["lane"] = len(lanes) - 1
    return len(lanes)


def x_limits(entries):
    xs = [v for e in entries for v in (e["lo"], e["hi"]) if v]
    lo, hi = min(xs), max(xs)
    return 10 ** (math.floor(math.log10(lo)) - 0.3), 10 ** (math.ceil(math.log10(hi)) + 0.3)


def gmean(a, b):
    return math.sqrt(a * b)


LABEL_SLOTS = [1, -1, 2, -2, 3]   # label offset in units of LABEL_STEP pt (+ = above the mark)
LABEL_STEP = 9
CHAR_PT = 3.9                     # approx. width of one 7 pt character
AXES_PT = 9.0 * 72                # approx. axes width in points


def label_x(e):
    return gmean(e["lo"], e["hi"]) if e["hi"] else e["lo"]


def place_labels(entries, y_of, xmin, xmax, prefer_below_ranges=False):
    """Greedy label slots per row: a label takes the first slot (above, below, higher, lower, ...) where it
    doesn't overlap a label already placed in that slot. Overlap is judged in log-x using an estimated text width."""
    per_decade_pt = AXES_PT / (math.log10(xmax) - math.log10(xmin))
    per_row = defaultdict(list)
    for e in entries:
        per_row[y_of(e)].append(e)
    for group in per_row.values():
        taken = defaultdict(list)  # slot -> [(x0, x1)]
        for e in sorted(group, key=lambda e: -label_x(e)):
            cx = math.log10(label_x(e))
            half = len(e["label"]) * CHAR_PT / 2 / per_decade_pt + 0.05
            slots = ([-1, 1, -2, 2, -3] if (prefer_below_ranges and e["hi"]) else LABEL_SLOTS)
            for s in slots:
                if all(cx + half < a or cx - half > b for a, b in taken[s]):
                    break
            else:
                s = slots[-1]
            taken[s].append((cx - half, cx + half))
            e["label_dy"] = s


def group_labels(entries):
    """One label per product family: entries in the same row from the same manufacturer share a label
    ('Electrifi (3 grades)', 'RTP EMI 161/162'), placed at their geometric centre. Others keep their own label."""
    groups = defaultdict(list)
    for e in entries:
        key = (e["category"], e["manufacturer"]) if e["manufacturer"] != "n/a" else (e["category"], e["note"])
        groups[key].append(e)
    items = []
    for members in groups.values():
        if len(members) == 1:
            items.append(dict(members[0]))
            continue
        words = [m["label"].split() for m in members]
        common = []
        for parts in zip(*words):
            if len(set(parts)) != 1:
                break
            common.append(parts[0])
        rest = [" ".join(w[len(common):]) for w in words]
        noun = "patents" if all(m["status"] == "Patent" for m in members) else "grades"
        if common and all(rest) and len(set(rest)) == len(rest):
            label = f"{' '.join(common)} {'/'.join(rest)}"
        else:  # no shared first word (e.g. two MATE patents): manufacturer and count, not two full names
            label = f"{' '.join(common) or members[0]['manufacturer']} ({len(members)} {noun})"
        xs = [label_x(m) for m in members]
        items.append({**members[0], "label": label, "lo": 10 ** (sum(map(math.log10, xs)) / len(xs)), "hi": None})
    return items


# ---------- matplotlib ----------
def setup_axes(ax, xmin, xmax, order, n_lanes, title, top_axis="conductivity", xlabel="Volume resistivity ρ (Ω·m)"):
    ax.set_xscale("log")
    ax.set_xlim(xmax, xmin)  # reversed: insulators left, metals right
    ax.set_ylim(len(order) - 0.4, -n_lanes - 0.6)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels(order, fontsize=8.5)
    ax.set_xlabel(xlabel)
    ax.grid(True, axis="x", which="major", alpha=0.25)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    import numpy as np

    def inv(x):
        x = np.asarray(x, dtype=float)
        with np.errstate(divide="ignore"):
            return np.where(x > 0, 1.0 / np.where(x > 0, x, 1.0), np.inf)

    if top_axis == "resistivity":
        # Bottom axis shows conductivity σ = 1/ρ, top axis shows the stored volume resistivity ρ (the ESD/insulative
        # band limits are defined in resistivity).
        from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"$10^{{{round(-math.log10(v))}}}$" if v > 0 else ""))
        ax.xaxis.set_minor_formatter(NullFormatter())
        top = ax.secondary_xaxis("top", functions=(lambda x: np.asarray(x), lambda x: np.asarray(x)))
        top.set_xlabel("Volume resistivity ρ (Ω·m)", fontsize=9)
        top.xaxis.set_major_locator(FixedLocator(ax.get_xticks()))  # same decades as the bottom axis
        top.xaxis.set_minor_formatter(NullFormatter())
    elif top_axis == "iacs":
        # Bottom axis shows conductivity σ = 1/ρ (the data stay in ρ; the reversed ρ axis already runs low σ -> high σ),
        # top axis shows conductivity relative to annealed copper (% IACS).
        from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"$10^{{{round(-math.log10(v))}}}$" if v > 0 else ""))
        ax.xaxis.set_minor_formatter(NullFormatter())
        top = ax.secondary_xaxis("top", functions=(lambda x: inv(x) * RHO_CU * 100, lambda p: inv(p) * RHO_CU * 100))
        top.set_xlabel("Conductivity relative to copper (% IACS)", fontsize=9)
        top.xaxis.set_major_locator(LogLocator(base=10))
        top.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g} %"))
    else:
        top = ax.secondary_xaxis("top", functions=(inv, inv))
        top.set_xlabel("Conductivity σ (S/m)", fontsize=9)
    ax.set_title(title, fontsize=TITLE_SIZE, loc="center", pad=30, fontweight="bold")


def draw_bands_png(ax, bands, xmin, xmax, n_rows):
    from matplotlib.patches import Rectangle
    for i, b in enumerate(sorted(bands, key=lambda b: -b["lo"])):
        lo, hi = max(b["lo"], xmin), min(b["hi"] or b["lo"], xmax)
        if hi <= lo:
            continue
        y = -1 - b["lane"]
        ax.add_patch(Rectangle((lo, y - 0.32), hi - lo, 0.64, facecolor=BAND_FILL[i % 2], edgecolor="white",
                               linewidth=1.5, zorder=1))
        ax.text(gmean(lo, hi), y, b["label"], ha="center", va="center", fontsize=7.5, color=INK, zorder=2)
        for edge in (lo, hi):
            if xmin < edge < xmax:
                ax.plot([edge, edge], [y + 0.32, n_rows - 0.4], color=INK, alpha=0.12, linewidth=0.8, zorder=0)


def draw_point_png(ax, x, y, colour, kind, hollow, z=10):
    ax.scatter([x], [y], s=POINT_D ** 2, marker=MARKERS[kind][0], facecolors="white" if hollow else colour,
               edgecolors=colour if hollow else "white", linewidths=1.4 if hollow else 0.8, zorder=z)


def label_png(ax, e, x, y, colour="#333333"):
    s = e.get("label_dy", 1)
    # y axis is inverted (row 0 at top), so "above" on screen is a positive offset in points
    ax.annotate(e["label"], (x, y), xytext=(0, LABEL_STEP * s + (-3 if s < 0 else 0)), textcoords="offset points",
                ha="center", va="bottom" if s > 0 else "top", fontsize=7, color=colour, zorder=30)


def save_png(fig, name):
    """Writes the PNG and returns its path."""
    return vp.save_matplotlib(fig, OUT_DIR, name)[0]


def overview_areas(entries):
    """One general bar per row. A row made only of Range (area) entries shows those ranges; any other row gets
    one bar spanning its entries, range ends included (a single value gets ±SINGLE_HALF_DEC decades).
    No format or product detail."""
    by_row = defaultdict(list)
    for e in entries:
        by_row[e["category"]].append(e)
    areas = []
    for cat, group in by_row.items():
        if all(e["type"] == "Range" for e in group):
            areas += [dict(e) for e in group]
            continue
        commercial = [e for e in group if e["status"].startswith("Commercial") or e["status"] == "Reference"]
        others = [e for e in group if e not in commercial]
        # commercial span only; research and patents are shown in 03b/03c (a row with no commercial entry keeps them)
        for members, light in (((commercial, False),) if commercial else ((group, False),)):
            vals = [v for e in members for v in (e["lo"], e["hi"]) if v]
            lo, hi = min(vals), max(vals)
            if hi / lo < 10 ** (2 * SINGLE_HALF_DEC):
                mid = gmean(lo, hi)
                lo, hi = mid / 10 ** SINGLE_HALF_DEC, mid * 10 ** SINGLE_HALF_DEC
            kind = "commercial" if commercial else "research and patents only"
            areas.append({**members[0], "note": f"{cat} ({kind}, {len(members)} entries)", "lo": lo, "hi": hi,
                          "label": cat, "basis": "volume", "raw": f"{min(vals):.3g}-{max(vals):.3g}", "light": light,
                          "value_basis": f"Span of the row's entries ({kind})",
                          "source": ", ".join(e["note"] for e in members), "refs": []})
    return areas


def plot_overview_png(entries, bands):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch, Rectangle

    y_of, order = rows_for(entries)
    xmin, xmax = x_limits(entries + bands + [COPPER_REF])
    xmin = min(xmin, ZOOM_WINDOW[0] / 10 ** 0.6)  # room right of the copper line and the box edge
    n_lanes = band_lanes(bands)
    fig, ax = plt.subplots(figsize=(11, 0.55 * (len(order) + n_lanes) + 2.4), dpi=200)
    setup_axes(ax, xmin, xmax, order, n_lanes, OVERVIEW_TITLE, top_axis="resistivity",
               xlabel="Electrical conductivity σ (S/m)")
    draw_bands_png(ax, bands, xmin, xmax, len(order))

    # the only reference: annealed copper (100 % IACS)
    ax.axvline(RHO_CU, color=INK, linestyle="-", linewidth=1.1, alpha=0.8, zorder=3)
    ax.text(RHO_CU, -0.42, "Copper ", rotation=90, ha="right", va="top", fontsize=8, color=INK, zorder=31)

    # zoom window
    zlo, zhi = ZOOM_WINDOW
    ax.add_patch(Rectangle((zlo, -0.5), zhi - zlo, len(order), fill=False, linestyle="--", edgecolor=INK,
                           linewidth=1.0, zorder=3))
    ax.text(gmean(zlo, zhi), -0.35, "state-of-the-art", ha="center", va="top", fontsize=8.5, color=INK, zorder=31)

    colour = lambda e: ROW_COLOURS.get(e["category"], GREY)
    h = OVERVIEW_BAR_H
    for e in entries:
        y, c = y_of[e["category"]], colour(e)
        if e["basis"] == "surface":
            ax.add_patch(Rectangle((e["lo"], y - h / 2), e["hi"] - e["lo"], h, facecolor="none", hatch="////",
                                   edgecolor=c, linewidth=1.2, zorder=5))
        else:
            base = ROW_ALPHA.get(e["category"], 0.9)
            light = e.get("light", False)
            ax.add_patch(Rectangle((e["lo"], y - h / 2), e["hi"] - e["lo"], h, facecolor=c, edgecolor="none",
                                   alpha=base / 3 if light else base, zorder=4 if light else 5))

    # dashed dividers between rows, and each row's name written beside its bar
    for i in range(len(order) - 1):
        ax.axhline(i + 0.5, color=INK, linestyle="--", linewidth=0.7, alpha=0.35, zorder=2)
    ax.set_yticks([])
    per_decade_pt = AXES_PT / (math.log10(xmax) - math.log10(xmin))
    for row, y in y_of.items():
        members = [e for e in entries if e["category"] == row]
        lo, hi = min(e["lo"] for e in members), max(e["hi"] or e["lo"] for e in members)
        need = len(row) * ROW_LABEL_CHAR_PT / per_decade_pt + 2 * ROW_LABEL_PAD_DEC
        room_left = math.log10(xmax) - math.log10(hi)  # reversed axis: higher ρ is to the left
        if room_left >= need:
            ax.text(hi * 10 ** ROW_LABEL_PAD_DEC, y, row, ha="right", va="center", fontsize=8.5, color="#333333", zorder=30)
        else:
            ax.text(lo / 10 ** ROW_LABEL_PAD_DEC, y, row, ha="left", va="center", fontsize=8.5, color="#333333", zorder=30)

    if any(e["basis"] == "surface" for e in entries):  # only symbol that needs explaining; bars are commercial spans
        ax.legend(handles=[Patch(facecolor="none", edgecolor=INK, hatch="////",
                                 label="Surface resistance (Ω), position indicative")],
                  loc="upper center", bbox_to_anchor=(0.5, -0.09), fontsize=7.5, frameon=False)
    fig.tight_layout()
    out = save_png(fig, OVERVIEW_NAME)
    plt.close(fig)
    return out


def plot_zoom_png(entries, bands):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    refs = [e for e in entries if e["status"] == "Reference"]  # bulk metals -> vertical reference lines
    entries = [e for e in entries if e["status"] != "Reference"]
    y_of, order = rows_for(entries, ZOOM_ROW_ORDER)
    xmin, xmax = 10 ** (math.log10(ZOOM_WINDOW[0]) - 0.3), 10 ** (math.log10(ZOOM_WINDOW[1]) + 0.3)
    fig, ax = plt.subplots(figsize=(11, 1.0 * len(order) + 2.6), dpi=200)
    setup_axes(ax, xmin, xmax, order, 0, ZOOM_TITLE, top_axis="iacs", xlabel="Electrical conductivity σ (S/m)")

    # reference lines, labelled along the bottom edge; neighbours alternate sides of their line so they don't overlap
    for k, r in enumerate(sorted(refs, key=lambda r: -r["lo"])):
        main = r["label"].lower() in REF_EMPHASIS
        ax.axvline(r["lo"], color=INK, linestyle="--", linewidth=1.1 if main else 0.7, alpha=0.8 if main else 0.4, zorder=1)
        ax.text(r["lo"], len(order) - 0.45, f" {r['label']} ", rotation=90, ha="right" if k % 2 == 0 else "left",
                va="bottom", fontsize=7, color=INK, alpha=1 if main else 0.65)

    colour = lambda e: ZOOM_ROW_COLOURS.get(e["category"], GREY)
    items = group_labels(entries)
    place_labels(items, lambda e: y_of[e["category"]], xmin, xmax)
    for e in entries:
        y, c = y_of[e["category"]], colour(e)
        if e["hi"]:
            ax.plot([e["lo"], e["hi"]], [y, y], color=c, linewidth=BAR_W, solid_capstyle="round", alpha=0.6, zorder=5)
        else:
            draw_point_png(ax, e["lo"], y, c, e["format"], e["sinter"], z=20)
    for it in items:
        label_png(ax, it, label_x(it), y_of[it["category"]])

    handles = [Line2D([], [], marker="o", linestyle="", markersize=POINT_D, markerfacecolor=c, markeredgecolor="white",
                      label=r) for r, c in ZOOM_ROW_COLOURS.items() if r in order]
    handles += [Line2D([], [], marker=MARKERS[k][0], linestyle="", markersize=POINT_D, markerfacecolor=GREY,
                       markeredgecolor="white", label=FORMAT_LABEL[k]) for k in FORMAT_LABEL
                if any(e["format"] == k for e in entries)]
    if any(e["sinter"] for e in entries):
        handles.append(Line2D([], [], marker="o", linestyle="", markersize=POINT_D, markerfacecolor="white",
                              markeredgecolor=INK, markeredgewidth=1.4, label="Hollow = requires sintering"))
    if refs:
        handles.append(Line2D([0, 1], [0, 0], color=INK, linestyle="--", linewidth=1.1, label="Bulk metal reference"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=4, fontsize=7.5, frameon=False,
              title="Colour = availability (row)   ·   shape = feedstock format", title_fontsize=7.5)
    fig.tight_layout()
    out = save_png(fig, ZOOM_NAME)
    plt.close(fig)
    return out


# ---------- plotly ----------
HOVER = ("<b>%{customdata[0]}</b><br>%{customdata[1]}<br>Manufacturer: %{customdata[2]}<br>ρ: %{customdata[3]}"
         "<br>Basis: %{customdata[4]}<br>Status: %{customdata[5]}<br>Format: %{customdata[6]}"
         "<br>Source note: %{customdata[7]}<br>Refs: %{customdata[8]}<extra></extra>")


def custom(e):
    unit = "Ω (surface resistance)" if e["basis"] == "surface" else "Ω·m"
    return [e["label"], e["note"], e["manufacturer"], f"{e['raw']} {unit}", e["value_basis"], e["status"],
            e["format_raw"], e["source"], "<br>".join(e["refs"][:4]) or "n/a"]


def plotly_fig(entries, bands, order, y_of, xmin, xmax, n_lanes, title, colour_of, mode):
    import plotly.graph_objects as go
    fig = go.Figure()
    shapes, annotations = [], []
    for i, b in enumerate(sorted(bands, key=lambda b: -b["lo"])):
        lo, hi = max(b["lo"], xmin), min(b["hi"] or b["lo"], xmax)
        if hi <= lo:
            continue
        y = -1 - b["lane"]
        shapes.append(dict(type="rect", x0=lo, x1=hi, y0=y - 0.32, y1=y + 0.32, fillcolor=BAND_FILL[i % 2],
                           line=dict(color="white", width=1.5), layer="below"))
        annotations.append(dict(x=math.log10(gmean(lo, hi)), y=y, text=b["label"], showarrow=False,
                                font=dict(size=10, color=INK)))
    if mode == "overview":
        shapes.append(dict(type="rect", x0=ZOOM_WINDOW[0], x1=ZOOM_WINDOW[1], y0=-0.5, y1=len(order) - 0.5,
                           line=dict(color=INK, dash="dash", width=1)))
        annotations.append(dict(x=math.log10(gmean(*ZOOM_WINDOW)), y=-0.5, yanchor="top", yshift=-4,
                                text="state-of-the-art", showarrow=False, font=dict(size=11, color=INK)))
        for i in range(len(order) - 1):
            shapes.append(dict(type="line", xref="paper", x0=0, x1=1, y0=i + 0.5, y1=i + 0.5,
                               line=dict(color=INK, dash="dash", width=0.7), opacity=0.35))
        for row, y in y_of.items():
            members = [e for e in entries if e["category"] == row]
            hi = max(e["hi"] or e["lo"] for e in members)
            lo = min(e["lo"] for e in members)
            left = math.log10(xmax) - math.log10(hi) > 3  # rough room check, as in the PNG
            annotations.append(dict(x=math.log10(hi) + ROW_LABEL_PAD_DEC if left else math.log10(lo) - ROW_LABEL_PAD_DEC,
                                    y=y, text=row, showarrow=False, xanchor="right" if left else "left",
                                    font=dict(size=11, color="#333333")))
    for e in entries:
        y, c = y_of[e["category"]], colour_of(e)
        if mode == "overview" and e["hi"]:
            alpha = ROW_ALPHA.get(e["category"], 0.9) / (3 if e.get("light") else 1)
            surface = e["basis"] == "surface"
            shapes.append(dict(type="rect", x0=e["lo"], x1=e["hi"], y0=y - OVERVIEW_BAR_H / 2, y1=y + OVERVIEW_BAR_H / 2,
                               fillcolor="rgba(0,0,0,0)" if surface else c, opacity=1 if surface else alpha,
                               line=dict(color=c, width=1.5 if surface else 0, dash="dot")))
            fig.add_trace(go.Scatter(x=[gmean(e["lo"], e["hi"])], y=[y], mode="markers",
                                     marker=dict(size=24, color="rgba(0,0,0,0)"), customdata=[custom(e)],
                                     hovertemplate=HOVER, showlegend=False))
            continue
        if e["hi"]:
            width = BAR_PX
            fig.add_trace(go.Scatter(x=[e["lo"], e["hi"]], y=[y, y], mode="lines", showlegend=False,
                                     line=dict(color=c, width=width, dash="dot" if e["basis"] == "surface" else "solid"),
                                     opacity=0.3 if e.get("light") else 0.9, hoverinfo="skip"))
            fig.add_trace(go.Scatter(x=[gmean(e["lo"], e["hi"])], y=[y], mode="markers+text",
                                     text=[e["label"] if mode != "overview" else ""],
                                     textposition="top center", marker=dict(size=BAR_PX + 4, color="rgba(0,0,0,0)"),
                                     customdata=[custom(e)], hovertemplate=HOVER, showlegend=False,
                                     textfont=dict(size=10)))
        else:
            sym = MARKERS[e["format"]][1] + ("-open" if e["sinter"] else "")
            fig.add_trace(go.Scatter(x=[e["lo"]], y=[y], mode="markers+text", text=["" if mode == "zoom" else e["label"]],
                                     textposition="top center" if e.get("label_dy", 1) > 0 else "bottom center",
                                     marker=dict(size=POINT_PX, color=c, symbol=sym, line=dict(width=2 if e["sinter"] else 0, color=c)),
                                     customdata=[custom(e)], hovertemplate=HOVER, showlegend=False, textfont=dict(size=10)))
    fig.update_layout(
        title=dict(text=title, x=0.5, xanchor="center", font=dict(size=TITLE_SIZE + 5)), template="plotly_white", shapes=shapes, annotations=annotations,
        height=60 * (len(order) + n_lanes) + 200,
        xaxis=dict(type="log", range=[math.log10(xmax), math.log10(xmin)], title="Volume resistivity ρ (Ω·m)",
                   exponentformat="power"),
        yaxis=dict(tickvals=[] if mode == "overview" else list(range(len(order))),
                   ticktext=[] if mode == "overview" else order, range=[len(order) - 0.5, -n_lanes - 0.6],
                   showgrid=False),
        margin=dict(l=40 if mode == "overview" else 260, r=40, t=70, b=60),
    )
    return fig


def save_html(fig, name):
    return vp.save_plotly_html(fig, OUT_DIR, name)


def plot_html(entries, bands, mode):
    refs = []
    if mode == "zoom":  # same simplifications as the PNG: no bands, bulk metals as reference lines
        refs = [e for e in entries if e["status"] == "Reference"]
        entries, bands = [e for e in entries if e["status"] != "Reference"], []
    y_of, order = rows_for(entries, ROW_ORDER if mode == "overview" else ZOOM_ROW_ORDER)
    n_lanes = band_lanes(bands)
    if mode == "overview":
        xmin, xmax = x_limits(entries + bands + [COPPER_REF])
        colour_of = lambda e: ROW_COLOURS.get(e["category"], GREY)
        title, name = OVERVIEW_TITLE, OVERVIEW_NAME
    else:
        xmin, xmax = 10 ** (math.log10(ZOOM_WINDOW[0]) - 0.3), 10 ** (math.log10(ZOOM_WINDOW[1]) + 0.3)
        colour_of = lambda e: ZOOM_ROW_COLOURS.get(e["category"], GREY)
        title, name = ZOOM_TITLE, ZOOM_NAME
    place_labels(entries, lambda e: y_of[e["category"]], xmin, xmax, prefer_below_ranges=(mode == "overview"))
    fig = plotly_fig(entries, bands, order, y_of, xmin, xmax, n_lanes, title, colour_of, mode)
    if mode == "overview":  # conductivity labels on the bottom axis, as in the PNG
        decades = range(math.ceil(math.log10(xmin)), math.floor(math.log10(xmax)) + 1, 3)
        fig.update_xaxes(title="Electrical conductivity σ (S/m)   (resistivity ρ = 1/σ in the hover)",
                         tickvals=[10 ** d for d in decades], ticktext=[f"10<sup>{-d}</sup>" for d in decades])
        fig.add_vline(x=RHO_CU, line=dict(color=INK, dash="solid", width=1.5), opacity=0.8,
                      annotation_text="Copper", annotation_position="bottom")
    if mode == "zoom":
        items = group_labels(entries)
        place_labels(items, lambda e: y_of[e["category"]], xmin, xmax)
        for it in items:
            fig.add_annotation(x=math.log10(label_x(it)), y=y_of[it["category"]], text=it["label"], showarrow=False,
                               yshift=14 * it.get("label_dy", 1), font=dict(size=10, color="#333333"))
        for r in refs:
            main = r["label"].lower() in REF_EMPHASIS
            fig.add_vline(x=r["lo"], line=dict(color=INK, dash="dash", width=1.5 if main else 1), opacity=0.8 if main else 0.4,
                          annotation_text=r["label"], annotation_position="top")
        decades = range(math.ceil(math.log10(xmin)), math.floor(math.log10(xmax)) + 1)
        fig.update_xaxes(title="Electrical conductivity σ (S/m)", tickvals=[10 ** d for d in decades],
                         ticktext=[f"10<sup>{-d}</sup>" for d in decades])
    return save_html(fig, name)


# ---------- state of the art by category (03c) ----------
def category_note(cat: str) -> Path:
    return SOTA_DIR / cat / f"{cat}.md"


def category_notes() -> list[Path]:
    """The category notes: <folder>/<folder>.md for every folder directly in SOTA_DIR."""
    return sorted(category_note(d.name) for d in SOTA_DIR.iterdir() if d.is_dir() and category_note(d.name).exists())


CAT_NAME = "03c_feedstock_categories"
CAT_TITLE = "Conductor options for 3D-printed windings by category and availability"
# Groups take these colours in alphabetical order of their names, so a group keeps its colour when rows reorder.
GROUP_PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#e8a317", "#e87ba4", "#2e8b2e", "#4a3aa7", "#e34948"]
AVAILABILITY = {  # Commercial status -> (legend label, matplotlib marker, plotly symbol)
    "Commercial AM feedstock": ("Commercially available", "o", "circle"),
    "Commercial molding-only": ("Commercially available", "o", "circle"),
    "Research": ("Research (papers)", "s", "square"),
    "Patent": ("Patents", "D", "diamond"),
}
OTHER_AVAIL = ("Other", "o", "circle")
SELECTED_WORDS = re.compile(r"^\s*(selected|chosen)\b", re.I)  # fallback when `Selected material` is empty
BAND_PAD_DEC = 0.2        # the row's faint band reaches this far past its outermost members, decades
RING_D = POINT_D * 2.4    # selection ring diameter, pt
LINK_RE = re.compile(r"\[\[([^\]|#]+)")


def read_groups():
    """[(group, [(link target, reasoning)], selected target or None)] for every category note with a
    '## Material selection' table, in name order."""
    groups = []
    for path in category_notes():
        text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^##\s*Material selection\s*$(.*?)(?=^#{1,2}\s|\Z)", text, re.M | re.S)
        if not m:
            continue
        links = []
        for line in m.group(1).splitlines():
            if not line.strip().startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            hit = LINK_RE.search(cells[0])
            if hit:
                links.append((hit.group(1).strip().removesuffix(".md"), cells[1] if len(cells) > 1 else ""))
        sel = LINK_RE.search(str(frontmatter(path).get("Selected material") or ""))
        groups.append((path.stem, links, sel.group(1).strip().split("/")[-1] if sel else None))
    return groups


def category_entries(pool):
    """One copy of a state-of-the-art entry per group that links it, with category = the group.
    A link matches the entry of that name, or the entry whose `Source note` points at that material note.
    Selected = the note's `Selected material`; if empty, a row whose reasoning starts with 'Selected'/'Chosen',
    or the only member."""
    pool = [r for r in pool if r["status"] != "Reference"]
    out, used = [], set()
    for name, links, sel in read_groups():
        members = []
        for target, why in links:
            t = target.split("/")[-1]
            e = next((r for r in pool if r["note"] == t), None) or next((r for r in pool if r["source"] == t), None)
            if e is None:
                warnings.append(f"03c: '{name}' links [[{target}]], which matches no state-of-the-art entry")
                continue
            chosen = sel in (t, e["note"], e["source"]) if sel else bool(SELECTED_WORDS.match(why))
            members.append({**e, "category": name, "selected": chosen})
            used.add(e["note"])
        if not members:
            warnings.append(f"03c: '{name}' has no plottable members")
            continue
        if sel is None and len(members) == 1:
            members[0]["selected"] = True
        out += members
    for r in pool:
        if r["note"] not in used:
            warnings.append(f"03c: state-of-the-art entry in no group: {r['note']}")
        if r["printed"] is None:
            warnings.append(f"03c: no `Printed` property, drawn as not printed: {r['note']}")
    return out


def category_layout(entries):
    """Rows sorted by median conductivity (lowest on top); colours by alphabetical group name."""
    by = defaultdict(list)
    for e in entries:
        by[e["category"]].append(e)

    def median_log_rho(group):
        xs = sorted(math.log10(label_x(e)) for e in (g for g in group if not g["context"]) or group)
        n = len(xs)
        return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2

    order = sorted(by, key=lambda g: -median_log_rho(by[g]))
    colours = {g: GROUP_PALETTE[i % len(GROUP_PALETTE)] for i, g in enumerate(sorted(by))}
    return {g: i for i, g in enumerate(order)}, order, colours


def row_span(entries, group):
    cand = [e for e in entries if e["category"] == group and not e["context"]]
    if not cand:
        return None
    return min(e["lo"] for e in cand) / 10 ** BAND_PAD_DEC, max(e["hi"] or e["lo"] for e in cand) * 10 ** BAND_PAD_DEC


def category_labels(entries, y_of, xmin, xmax):
    """Selected entries keep their own (bold) label; the rest share one label per manufacturer and row."""
    items = [dict(e) for e in entries if e["selected"]] + group_labels([e for e in entries if not e["selected"]])
    place_labels(items, lambda e: y_of[e["category"]], xmin, xmax)
    return items


def plot_categories_png(entries, refs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    y_of, order, colours = category_layout(entries)
    xmin, xmax = 10 ** (math.log10(ZOOM_WINDOW[0]) - 0.3), 10 ** (math.log10(ZOOM_WINDOW[1]) + 0.3)
    fig, ax = plt.subplots(figsize=(11, 1.15 * len(order) + 2.8), dpi=200)
    setup_axes(ax, xmin, xmax, order, 0, CAT_TITLE, top_axis="iacs", xlabel="Electrical conductivity σ (S/m)")
    ax.set_ylim(len(order) - 0.4, -0.8)

    for r in sorted(refs, key=lambda r: -r["lo"]):
        main = r["label"].lower() in REF_EMPHASIS
        ax.axvline(r["lo"], color=INK, linestyle="--", linewidth=1.1 if main else 0.7, alpha=0.8 if main else 0.4, zorder=1)
        ax.text(r["lo"], -0.75, f"{r['label']} ", rotation=90, ha="right", va="top", fontsize=7, color=INK,
                alpha=1 if main else 0.65)

    for g, y in y_of.items():
        span = row_span(entries, g)
        if span:
            ax.plot(span, [y, y], color=colours[g], linewidth=24, alpha=0.13, solid_capstyle="round", zorder=2)

    colour_of = lambda e: GREY if e["context"] else colours[e["category"]]
    for e in entries:
        y, c, printed = y_of[e["category"]], colour_of(e), bool(e["printed"])
        x = label_x(e)
        if e["hi"]:
            ax.plot([e["lo"], e["hi"]], [y, y], color=c, linewidth=1.4, linestyle="-" if printed else "--", zorder=8)
            for end in (e["lo"], e["hi"]):
                ax.plot([end, end], [y - 0.08, y + 0.08], color=c, linewidth=1.4, zorder=8)
        marker = AVAILABILITY.get(e["status"], OTHER_AVAIL)[1]
        ax.scatter([x], [y], s=POINT_D ** 2, marker=marker, facecolors=c if printed else "white",
                   edgecolors="white" if printed else c, linewidths=0.8 if printed else 1.6, zorder=20)
        if e["selected"]:
            ax.scatter([x], [y], s=RING_D ** 2, marker="o", facecolors="none", edgecolors=INK, linewidths=1.3, zorder=19)

    for it in category_labels(entries, y_of, xmin, xmax):
        s = it.get("label_dy", 1)
        x, y = label_x(it), y_of[it["category"]]
        dy = LABEL_STEP * s + (-3 if s < 0 else 0) + (4 if it["selected"] else 0) * (1 if s > 0 else -1)
        ax.annotate(it["label"], (x, y), xytext=(0, dy), textcoords="offset points", ha="center",
                    va="bottom" if s > 0 else "top", fontsize=7, color="#333333", zorder=30,
                    fontweight="bold" if it["selected"] else "normal",
                    arrowprops=dict(arrowstyle="-", color=INK, lw=0.6, alpha=0.6, shrinkA=0, shrinkB=5)
                    if abs(s) >= 2 else None)

    present = {AVAILABILITY.get(e["status"], OTHER_AVAIL) for e in entries}
    handles = [Line2D([], [], marker=m, linestyle="", markersize=POINT_D, markerfacecolor=GREY, markeredgecolor="white",
                      label=lab) for lab, m, _ in dict.fromkeys(AVAILABILITY.values()) if (lab, m, _) in present]
    handles += [
        Line2D([], [], marker="o", linestyle="", markersize=POINT_D, markerfacecolor=INK, markeredgecolor="white",
               label="Filled = printed (paper or product)"),
        Line2D([], [], marker="o", linestyle="", markersize=POINT_D, markerfacecolor="white", markeredgecolor=INK,
               markeredgewidth=1.6, label="Hollow = not printed yet (molded or patent only)"),
        Line2D([], [], marker="o", linestyle="", markersize=RING_D * 0.75, markerfacecolor="none", markeredgecolor=INK,
               markeredgewidth=1.3, label="Ring, bold label = selected material"),
    ]
    if any(e["hi"] for e in entries):
        handles.append(Line2D([0, 1], [0, 0], color=INK, linewidth=1.4, label="Whisker = range (dashed: not printed)"))
    if refs:
        handles.append(Line2D([0, 1], [0, 0], color=INK, linestyle="--", linewidth=1.1, label="Bulk metal"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, fontsize=7.5, frameon=False)
    fig.tight_layout()
    out = save_png(fig, CAT_NAME)
    plt.close(fig)
    return out


HOVER_CAT = ("<b>%{customdata[0]}</b><br>%{customdata[1]}<br>Group: %{customdata[9]}<br>Manufacturer: %{customdata[2]}"
             "<br>ρ: %{customdata[3]}<br>Basis: %{customdata[4]}<br>Status: %{customdata[5]}<br>Printed: %{customdata[10]}"
             "<br>Format: %{customdata[6]}<br>Source note: %{customdata[7]}<br>Refs: %{customdata[8]}<extra></extra>")


def plot_categories_html(entries, refs):
    import plotly.graph_objects as go

    y_of, order, colours = category_layout(entries)
    xmin, xmax = 10 ** (math.log10(ZOOM_WINDOW[0]) - 0.3), 10 ** (math.log10(ZOOM_WINDOW[1]) + 0.3)
    fig = go.Figure()
    for g, y in y_of.items():
        span = row_span(entries, g)
        if span:
            fig.add_trace(go.Scatter(x=list(span), y=[y, y], mode="lines", line=dict(color=colours[g], width=30),
                                     opacity=0.15, hoverinfo="skip", showlegend=False))
    colour_of = lambda e: GREY if e["context"] else colours[e["category"]]
    for e in entries:
        y, c, printed = y_of[e["category"]], colour_of(e), bool(e["printed"])
        if e["hi"]:
            fig.add_trace(go.Scatter(x=[e["lo"], e["hi"]], y=[y, y], mode="lines", hoverinfo="skip", showlegend=False,
                                     line=dict(color=c, width=1.5, dash="solid" if printed else "dash")))
        if e["selected"]:
            fig.add_trace(go.Scatter(x=[label_x(e)], y=[y], mode="markers", hoverinfo="skip", showlegend=False,
                                     marker=dict(size=22, symbol="circle-open", color=INK, line=dict(width=1.5))))
        sym = AVAILABILITY.get(e["status"], OTHER_AVAIL)[2] + ("" if printed else "-open")
        fig.add_trace(go.Scatter(x=[label_x(e)], y=[y], mode="markers", showlegend=False, hovertemplate=HOVER_CAT,
                                 customdata=[custom(e) + [e["category"], "yes" if printed else "no"]],
                                 marker=dict(size=POINT_PX, color=c, symbol=sym, line=dict(width=0 if printed else 2, color=c))))
    for it in category_labels(entries, y_of, xmin, xmax):
        text = f"<b>{it['label']}</b>" if it["selected"] else it["label"]
        fig.add_annotation(x=math.log10(label_x(it)), y=y_of[it["category"]], text=text, showarrow=False,
                           yshift=14 * it.get("label_dy", 1) + (5 if it["selected"] else 0) * (1 if it.get("label_dy", 1) > 0 else -1),
                           font=dict(size=10, color="#333333"))
    for r in refs:
        main = r["label"].lower() in REF_EMPHASIS
        fig.add_vline(x=r["lo"], line=dict(color=INK, dash="dash", width=1.5 if main else 1), opacity=0.8 if main else 0.4,
                      annotation_text=r["label"], annotation_position="top")
    decades = range(math.ceil(math.log10(xmin)), math.floor(math.log10(xmax)) + 1)
    fig.update_layout(
        title=dict(text=CAT_TITLE, x=0.5, xanchor="center", font=dict(size=TITLE_SIZE + 5)), template="plotly_white",
        height=80 * len(order) + 220, margin=dict(l=200, r=40, t=90, b=60),
        xaxis=dict(type="log", range=[math.log10(xmax), math.log10(xmin)], title="Electrical conductivity σ (S/m)",
                   tickvals=[10 ** d for d in decades], ticktext=[f"10<sup>{-d}</sup>" for d in decades]),
        yaxis=dict(tickvals=list(range(len(order))), ticktext=order, range=[len(order) - 0.5, -0.8], showgrid=False),
    )
    return save_html(fig, CAT_NAME)


# ---------- Conductive material extrusion feedstock state-of-the-art (03d) ----------
SEL_NAME = "03d_feedstock_selected"
SEL_TITLE = "Conductive material extrusion feedstock state-of-the-art"
SEL_BAR_H = 0.5   # bar height in row units; the chosen material's name sits in the row space above the bar


def selected_rows(entries):
    """Per group: (span lo, span hi, chosen entry). Span = all the group's entries (commercial, research and patents,
    as 3c's band; `Context only` left out), range ends included; a single value gets ±SINGLE_HALF_DEC decades."""
    out = {}
    for g in {e["category"] for e in entries}:
        group = [e for e in entries if e["category"] == g and not e["context"]]
        vals = [v for e in group for v in (e["lo"], e["hi"]) if v]
        lo, hi = min(vals), max(vals)
        if hi / lo < 10 ** (2 * SINGLE_HALF_DEC):
            mid = gmean(lo, hi)
            lo, hi = mid / 10 ** SINGLE_HALF_DEC, mid * 10 ** SINGLE_HALF_DEC
        chosen = next((e for e in entries if e["category"] == g and e["selected"]), None)
        if chosen is None:
            warnings.append(f"03d: '{g}' has no selected material (set `Selected material` in its group note)")
        out[g] = (lo, hi, chosen)
    return out


SEL_BUILD_DIR = OUT_DIR / "03d_build"   # 03d drawn one category at a time, for stepping through on slides


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def plot_selected_png(entries, refs, show=None, out_dir=OUT_DIR, name=SEL_NAME):
    """show = number of categories drawn, top row first (lowest conductivity); the frame (axes, rows, dividers,
    reference lines) is always the full figure, so the build-up images line up exactly."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    y_of, order, colours = category_layout(entries)
    rows = selected_rows(entries)
    xmin, xmax = 10 ** (math.log10(ZOOM_WINDOW[0]) - 0.3), 10 ** (math.log10(ZOOM_WINDOW[1]) + 0.3)
    fig, ax = plt.subplots(figsize=(11, 0.75 * len(order) + 2.4), dpi=200)
    setup_axes(ax, xmin, xmax, order, 0, SEL_TITLE, top_axis="iacs", xlabel="Electrical conductivity σ (S/m)")
    ax.set_yticks([])

    for r in sorted(refs, key=lambda r: -r["lo"]):
        main = r["label"].lower() in REF_EMPHASIS
        ax.axvline(r["lo"], color=INK, linestyle="--", linewidth=1.1 if main else 0.7, alpha=0.8 if main else 0.4, zorder=1)
        ax.text(r["lo"], -0.55, f"{r['label']} ", rotation=90, ha="right", va="top", fontsize=7, color=INK,
                alpha=1 if main else 0.65)
    for i in range(len(order) - 1):
        ax.axhline(i + 0.5, color=INK, linestyle="--", linewidth=0.7, alpha=0.35, zorder=2)

    per_decade_pt = AXES_PT / (math.log10(xmax) - math.log10(xmin))
    for g, y in y_of.items():
        if show is not None and y >= show:
            continue
        lo, hi, chosen = rows[g]
        ax.add_patch(Rectangle((lo, y - SEL_BAR_H / 2), hi - lo, SEL_BAR_H, facecolor=colours[g], edgecolor="none",
                               alpha=0.9, zorder=5))
        need = len(g) * ROW_LABEL_CHAR_PT / per_decade_pt + 2 * ROW_LABEL_PAD_DEC
        if math.log10(xmax) - math.log10(hi) >= need:  # reversed axis: room on the left (higher ρ)
            ax.text(hi * 10 ** ROW_LABEL_PAD_DEC, y, g, ha="right", va="center", fontsize=8.5, color="#333333", zorder=30)
        else:
            ax.text(lo / 10 ** ROW_LABEL_PAD_DEC, y, g, ha="left", va="center", fontsize=8.5, color="#333333", zorder=30)
        if chosen:
            x = label_x(chosen)
            ax.scatter([x], [y], s=(POINT_D * 1.3) ** 2, marker="o", facecolors="white", edgecolors=INK,
                       linewidths=1.4, zorder=20)
            ax.text(x, y - SEL_BAR_H / 2 - 0.04, chosen["label"], ha="center", va="bottom", fontsize=8,
                    fontweight="bold", color="#333333", zorder=30)
    # fixed margins instead of tight_layout, so every build-up frame has the same plot area
    fig.subplots_adjust(left=0.03, right=0.98, top=0.80, bottom=0.12)
    out = vp.save_matplotlib(fig, out_dir, name, bbox_inches=None)[0]
    plt.close(fig)
    return out


def plot_selected_build(entries, refs):
    """03d_build/03d_<n>_<category>.png: the first n categories, n = 1 .. all, in 03d's row order."""
    _, order, _ = category_layout(entries)
    return [plot_selected_png(entries, refs, show=n, out_dir=SEL_BUILD_DIR, name=f"03d_{n}_{slug(order[n - 1])}")
            for n in range(1, len(order) + 1)]


def plot_selected_html(entries, refs):
    import plotly.graph_objects as go

    y_of, order, colours = category_layout(entries)
    rows = selected_rows(entries)
    xmin, xmax = 10 ** (math.log10(ZOOM_WINDOW[0]) - 0.3), 10 ** (math.log10(ZOOM_WINDOW[1]) + 0.3)
    fig = go.Figure()
    shapes = [dict(type="line", xref="paper", x0=0, x1=1, y0=i + 0.5, y1=i + 0.5,
                   line=dict(color=INK, dash="dash", width=0.7), opacity=0.35) for i in range(len(order) - 1)]
    annotations = []
    for g, y in y_of.items():
        lo, hi, chosen = rows[g]
        shapes.append(dict(type="rect", x0=lo, x1=hi, y0=y - SEL_BAR_H / 2, y1=y + SEL_BAR_H / 2, fillcolor=colours[g],
                           opacity=0.9, line=dict(width=0)))
        left = math.log10(xmax) - math.log10(hi) > 2
        annotations.append(dict(x=math.log10(hi) + ROW_LABEL_PAD_DEC if left else math.log10(lo) - ROW_LABEL_PAD_DEC, y=y,
                                text=g, showarrow=False, xanchor="right" if left else "left",
                                font=dict(size=11, color="#333333")))
        if chosen:
            fig.add_trace(go.Scatter(x=[label_x(chosen)], y=[y], mode="markers", showlegend=False, hovertemplate=HOVER_CAT,
                                     customdata=[custom(chosen) + [g, "yes" if chosen["printed"] else "no"]],
                                     marker=dict(size=13, color="white", line=dict(color=INK, width=1.5))))
            annotations.append(dict(x=math.log10(label_x(chosen)), y=y - SEL_BAR_H / 2, yanchor="bottom",
                                    text=f"<b>{chosen['label']}</b>", showarrow=False, font=dict(size=11, color="#333333")))
    for r in refs:
        main = r["label"].lower() in REF_EMPHASIS
        fig.add_vline(x=r["lo"], line=dict(color=INK, dash="dash", width=1.5 if main else 1), opacity=0.8 if main else 0.4,
                      annotation_text=r["label"], annotation_position="top")
    decades = range(math.ceil(math.log10(xmin)), math.floor(math.log10(xmax)) + 1)
    fig.update_layout(
        title=dict(text=SEL_TITLE, x=0.5, xanchor="center", font=dict(size=TITLE_SIZE + 5)), template="plotly_white",
        shapes=shapes, annotations=annotations, height=70 * len(order) + 220, margin=dict(l=40, r=40, t=90, b=60),
        xaxis=dict(type="log", range=[math.log10(xmax), math.log10(xmin)], title="Electrical conductivity σ (S/m)",
                   tickvals=[10 ** d for d in decades], ticktext=[f"10<sup>{-d}</sup>" for d in decades]),
        yaxis=dict(tickvals=[], range=[len(order) - 0.5, -0.6], showgrid=False),
    )
    return save_html(fig, SEL_NAME)


# ---------- state-of-the-art ranking, built up one criterion at a time (03e) ----------
RANK_BUILD_DIR = OUT_DIR / "03e_ranking_build"
RANK_TITLE = "Ranking of the conductor categories"
CRITERIA_NOTE = SOTA_DIR / "State-of-the-art evaluation criteria.md"
SINTER_PROP = "Sintering required"   # frame 2 shows the answer per category; "Yes" rows are removed from frame 3
SINTER_YES = "#d03b3b"               # colour of a "Yes" in frame 2 (the reason the row drops out)
SURFACE, MUTED, GRID = "#fcfcfb", "#898781", "#e1e0d9"


def ranking_criteria():
    """[(criterion, weight)] from the criteria note's `W <name>` properties, highest weight first
    (equal weights keep the note's order). Weight 0 or empty is left out, as in the base."""
    fm = frontmatter(CRITERIA_NOTE)
    crit = [(k[2:], parse_value(v)) for k, v in fm.items() if isinstance(k, str) and k.startswith("W ")
            and parse_value(v)]
    return sorted(crit, key=lambda c: -c[1])


def check_matrix_base(criteria):
    """Warn when the matrix base's total counts other criteria than the criteria note weights (the base
    formula is written by hand, so a criterion added to the note must also be added there)."""
    try:
        base = yaml.safe_load(MATRIX_BASE.read_text(encoding="utf-8")) or {}
    except OSError:
        warnings.append(f"03e: {MATRIX_BASE.name} not found, base total not checked")
        return
    total = str((base.get("formulas") or {}).get("total", ""))
    in_base = set(re.findall(r'"W ([^"]+)"', total))
    in_note = {c for c, _ in criteria}
    for c in sorted(in_note - in_base):
        warnings.append(f"03e: '{c}' has a weight in the criteria note but is not in the total of {MATRIX_BASE.name}")
    for c in sorted(in_base - in_note):
        warnings.append(f"03e: {MATRIX_BASE.name} counts '{c}', which has no (non-zero) weight in the criteria note")


MATRIX_BASE = CRITERIA_NOTE.parent / "State-of-the-art category evaluation matrix.base"
# one fill pattern per criterion, in introduction order; more criteria than patterns repeat (with a warning)
CRITERION_HATCHES = ["..", "//", "xx", "--", "oo", "\\\\", "++", "||", "**", "OO"]
HATCH_INK = (0, 0, 0, 0.45)       # pattern lines, readable on every category colour
HATCH_LEGEND_FILL = "#c9c7c0"     # legend swatches: neutral grey, so the pattern is what identifies a criterion


def plot_ranking_png(rows, criteria, shown, slots, name, cat_colours, removed=(), highlight=True, out_dir=None,
                     show_total=False, sinter_answers=None):
    """rows: [(category, {criterion: score or None})] in drawing order, top first; slots = number of row
    positions in the frame (the same in every frame, so the bars stay put). shown = how many criteria
    are stacked. removed: categories whose row is left empty. Bars are in the category's 03d colour;
    each criterion has its own fill pattern. With highlight, the newest criterion is bold in the legend and
    its band score is written after each bar in grey as "+score × weight" ("× 1" left out); show_total writes each
    bar's total there instead, in bold. sinter_answers {category: "Yes"/"No"/None}: writes the answer to
    "Requires sintering?" on each row instead of bars."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    max_total = sum(w * 5 for _, w in criteria)
    plt.rcParams["hatch.linewidth"] = 1.1
    fig, ax = plt.subplots(figsize=(11, 0.62 * slots + 2.2), dpi=200)
    fig.patch.set_facecolor(SURFACE); ax.set_facecolor(SURFACE)
    if sinter_answers is not None:
        ax.text(max_total * 0.02, -0.55, "Requires sintering?", ha="left", va="bottom", fontsize=10.5,
                fontweight="bold", color=INK)
    labels = []
    for y, (cat, sc) in enumerate(rows):
        labels.append("" if cat in removed else cat)
        if cat in removed:
            continue
        if sinter_answers is not None:
            ans = sinter_answers.get(cat)
            ax.text(max_total * 0.02, y, ans or "not set", ha="left", va="center", fontsize=12,
                    fontweight="bold" if ans == "Yes" else "normal",
                    color=SINTER_YES if ans == "Yes" else (INK if ans else MUTED))
        left, missing = 0.0, 0
        for k, (c, w) in enumerate(criteria[:shown]):
            s = sc.get(c)
            if s is None:
                missing += 1
                continue
            ax.barh(y, w * s, left=left, height=0.62, color=cat_colours.get(cat, GREY), edgecolor=HATCH_INK,
                    linewidth=0, hatch=CRITERION_HATCHES[k % len(CRITERION_HATCHES)])
            ax.barh(y, w * s, left=left, height=0.62, facecolor="none", edgecolor=SURFACE, linewidth=1.6)
            left += w * s
        added = None
        if highlight and shown:  # the criterion just introduced: the points it added, outside the bar
            c, w = criteria[shown - 1]
            if sc.get(c) is not None:  # the band score large, then the weight small when it isn't 1
                added = (f"+{sc[c]:g}", f"× {w:g}" if w != 1 else None)
        end = None
        if show_total:
            end = ax.text(left + max_total * 0.01, y, f"{left:.2f}".rstrip("0").rstrip("."), va="center",
                          fontsize=10, fontweight="bold", color=INK)
        elif added:
            end = ax.text(left + max_total * 0.01, y, added[0], va="center", fontsize=11, color=MUTED)
            if added[1]:
                end = ax.annotate(added[1], xy=(1, 0.5), xycoords=end, xytext=(3, 0), textcoords="offset points",
                                  va="center", fontsize=7.5, color=MUTED)
        if missing:  # never silent about a score that isn't on the note
            ax.annotate(f"({missing} missing)", xy=(1, 0.5) if end else (left, y), xycoords=end or "data",
                        xytext=(6, 0), textcoords="offset points", va="center", fontsize=7.5, color=MUTED)
    ax.set_yticks(range(len(rows))); ax.set_yticklabels(labels, fontsize=10, color=INK)
    ax.set_ylim(slots - 0.5, -0.6)
    ax.set_xlim(0, max_total * 1.08)
    ax.axvline(max_total, color=MUTED, lw=0.9, ls=(0, (3, 3)))
    ax.annotate(f"max {max_total:g}", xy=(max_total, 1.0), xycoords=("data", "axes fraction"), xytext=(0, 3),
                textcoords="offset points", ha="center", va="bottom", fontsize=7.5, color=MUTED)
    ax.set_xlabel("Weighted score  (criterion weight × score, summed)", fontsize=8.5, color=MUTED, labelpad=6)
    ax.tick_params(axis="x", colors=MUTED, labelsize=8, length=0); ax.tick_params(axis="y", length=0, pad=6)
    ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    handles = [Patch(facecolor=HATCH_LEGEND_FILL, edgecolor=HATCH_INK, linewidth=0,
                     hatch=CRITERION_HATCHES[k % len(CRITERION_HATCHES)], label=f"{c}  (×{w:g})")
               for k, (c, w) in enumerate(criteria[:shown])]
    if handles:
        leg = ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8.5,
                        frameon=False, title="Criteria (weight)", title_fontsize=9, alignment="left",
                        handlelength=4.5, handleheight=2.6, labelspacing=1.1)
        if highlight:
            leg.get_texts()[-1].set_fontweight("bold")  # the criterion just introduced
    ax.set_title(RANK_TITLE, fontsize=TITLE_SIZE, pad=22, fontweight="bold")
    # fixed margins (legend space reserved from frame 1), so every frame has the same plot area
    fig.subplots_adjust(left=0.19, right=0.74, top=0.84, bottom=0.14)
    out = vp.save_matplotlib(fig, out_dir or RANK_BUILD_DIR, name, bbox_inches=None, facecolor=SURFACE)[0]
    plt.close(fig)
    return out


def plot_ranking_build(entries):
    """03e_ranking_build/: 1 all categories, empty; 2 each category's answer to "Requires sintering?";
    3 sintering categories removed; then one criterion added per frame (highest weight first) in 03d's row
    order; last frame sorted by total."""
    _, order, colours = category_layout(entries)   # same row order and category colours as 03d
    criteria = ranking_criteria()
    check_matrix_base(criteria)
    if len(criteria) > len(CRITERION_HATCHES):
        warnings.append(f"03e: {len(criteria)} criteria but only {len(CRITERION_HATCHES)} fill patterns; patterns repeat")
    # frame names follow the criteria, so clear the old frames first (a renamed or removed criterion
    # would otherwise leave its frame behind)
    for old in RANK_BUILD_DIR.glob("03e_*.png"):
        old.unlink()
    rows, sinter, answers = [], set(), {}
    for cat in order:
        fm = frontmatter(category_note(cat))
        sc = {c: parse_value(fm.get(c)) for c, _ in criteria}
        raw = str(fm.get(SINTER_PROP) if fm.get(SINTER_PROP) is not None else "").strip().lower()
        answers[cat] = "Yes" if raw in ("yes", "true") else "No" if raw in ("no", "false") else None
        if answers[cat] is None:
            warnings.append(f"03e: '{cat}' has no '{SINTER_PROP}' (Yes/No); shown as 'not set' and kept in")
        if answers[cat] == "Yes":
            sinter.add(cat)
        rows.append((cat, sc))
    for cat, sc in rows:
        if cat not in sinter:
            for c, s in sc.items():
                if s is None:
                    warnings.append(f"03e: '{cat}' has no '{c}' score (counted as 0)")
    slots = len(rows)
    outs = [plot_ranking_png(rows, criteria, 0, slots, "03e_1_all_categories", colours),
            plot_ranking_png(rows, criteria, 0, slots, "03e_2_requires_sintering", colours, sinter_answers=answers),
            plot_ranking_png(rows, criteria, 0, slots, "03e_3_no_sintering", colours, removed=sinter)]
    for k, (c, _) in enumerate(criteria, start=1):
        outs.append(plot_ranking_png(rows, criteria, k, slots, f"03e_{k + 3}_{slug(c)}", colours,
                                     removed=sinter))
    kept = [r for r in rows if r[0] not in sinter]
    total = lambda sc: sum(w * (sc.get(c) or 0) for c, w in criteria)
    ranked = sorted(kept, key=lambda r: -round(total(r[1]), 6))  # stable: ties keep the 03d order
    outs.append(plot_ranking_png(ranked, criteria, len(criteria), slots, f"03e_{len(criteria) + 4}_sorted",
                                 colours, highlight=False, show_total=True))
    print("Ranking (03e): " + ", ".join(f"{c} {total(sc):g}" for c, sc in ranked)
          + (f"   removed for sintering: {', '.join(sorted(sinter))}" if sinter else ""))
    return outs


# ---------- one category's entries, introduced one at a time (03f) ----------
FOCUS_GROUP = "Low-melt alloy hybrids"   # the 03c category this build-up is about
FOCUS_BUILD_DIR = OUT_DIR / "03f_hybrids_build"
FOCUS_TITLE = "The most conductive hybrids are not for sale"
# Section order (top first) for the notes' `Plot group` property; entries without a group are left out,
# a group not listed here is warned about. Within a section: most conductive first.
FOCUS_SECTIONS = ["Not commercialised", "Commercialised", "Inquiry pending", "Not contacted yet"]
FOCUS_OPEN = {"Commercialised", "Inquiry pending", "Not contacted yet"}  # drawn in the category colour; other groups grey
FOCUS_DEAD = "#b9b7b0"
FOCUS_REFS = {"copper", "tin"}  # bulk-metal lines drawn in 03f
TAG_PROP = "Plot tag"   # short grey note after an entry's name (contact status, discontinued, ...)


def plot_focus_png(items, sections, show, xmin, xmax, refs, colour, name):
    """items: [(section, entry)] in row order; show = how many are drawn (the rest keep their row empty, so
    every frame lines up). Rows grouped under section headings; one dot at the conductivity, in the category
    colour for open options (FOCUS_OPEN) and grey for dead ends. No legend: the headings carry the meaning."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.transforms import blended_transform_factory

    # y positions: one row per entry, a heading row before each section
    ys, heads, y = [], [], 0.0
    for sec in sections:
        members = [i for i, (s, _) in enumerate(items) if s == sec]
        if not members:
            continue
        heads.append((sec, y)); y += 0.8
        for _ in members:
            ys.append(y); y += 1.0
        y += 0.3
    n_y = y
    fig, ax = plt.subplots(figsize=(11, 0.42 * n_y + 2.4), dpi=200)
    setup_axes(ax, xmin, xmax, [], 0, FOCUS_TITLE, top_axis="iacs", xlabel="Electrical conductivity σ (S/m)")
    ax.set_ylim(n_y - 0.3, -0.6)
    ax.set_yticks([])
    for r in sorted(refs, key=lambda r: -r["lo"]):
        main = r["label"].lower() in REF_EMPHASIS
        ax.axvline(r["lo"], color=INK, linestyle="--", linewidth=1.1 if main else 0.7, alpha=0.8 if main else 0.4, zorder=1)
        ax.text(r["lo"], -0.55, f"{r['label']} ", rotation=90, ha="right", va="top", fontsize=7, color=INK,
                alpha=1 if main else 0.65)
    left = 0.25
    for sec, hy in heads:  # headings start at the figure's left edge, entry names are right-aligned to the axis
        ax.text(0.015, hy, sec, transform=blended_transform_factory(fig.transFigure, ax.transData), ha="left",
                va="center", fontsize=10, fontweight="bold", color=INK if sec in FOCUS_OPEN else MUTED)
        ax.axhline(hy + 0.35, color=GRID, lw=0.8, zorder=0)
    for i, ((sec, e), yy) in enumerate(zip(items, ys)):
        if i >= show:
            continue
        is_open = sec in FOCUS_OPEN
        col = colour if is_open else FOCUS_DEAD
        x = label_x(e)
        ax.plot([xmin, xmax], [yy, yy], color="#e4e3dd", lw=0.8, ls=(0, (1, 3)), zorder=2)  # faint row guide
        if e["hi"]:
            ax.plot([e["lo"], e["hi"]], [yy, yy], color=col, linewidth=1.6, zorder=8)
        ax.scatter([x], [yy], s=110, color=col, edgecolors="white", linewidths=1.2, zorder=20)
        ax.text(-0.01, yy, e["label"], transform=ax.get_yaxis_transform(), ha="right", va="center",
                fontsize=10.5, color="#333333" if is_open else "#7d7b74")
        if e["tag"]:
            # tag right of the dot; if it would run past the axis, put it left of the dot (over the stem)
            frac = ax.transAxes.inverted().transform(ax.transData.transform((x, yy)))[0]
            room_pt = (1 - frac) * fig.get_figwidth() * 72 * (0.97 - left) - 12
            right = len(e["tag"]) * 8.5 * 0.55 < room_pt
            ax.annotate(e["tag"], xy=(x, yy), xytext=(12 if right else -12, 0), textcoords="offset points",
                        ha="left" if right else "right", va="center",
                        fontsize=8.5, color=MUTED, zorder=25,
                        bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    # fixed margins, so every frame has the same plot area
    fig.subplots_adjust(left=left, right=0.97, top=0.84, bottom=0.12)
    out = vp.save_matplotlib(fig, FOCUS_BUILD_DIR, name, bbox_inches=None)[0]
    plt.close(fig)
    return out


def plot_focus_build(entries, refs):
    """03f_hybrids_build/: frame 0 empty (axes and section headings), then one entry per frame, section by
    section (FOCUS_SECTIONS, from each note's `Plot group`), most conductive first within a section.
    Values, labels, groups and tags come from the notes."""
    _, _, colours = category_layout(entries)
    group = [e for e in entries if e["category"] == FOCUS_GROUP and not e["context"]]
    if not group:
        warnings.append(f"03f: no entries in '{FOCUS_GROUP}'")
        return []
    secs = FOCUS_SECTIONS
    for e in group:
        if e["group"] and e["group"] not in secs:
            warnings.append(f"03f: '{e['label']}' has Plot group '{e['group']}', not in FOCUS_SECTIONS (left out)")
    left_out = sorted(e["label"] for e in group if e["group"] not in secs)
    group = [e for e in group if e["group"] in secs]
    items = [(s, e) for s in secs for e in sorted((e for e in group if e["group"] == s), key=label_x)]
    refs = [r for r in refs if r["label"].lower() in FOCUS_REFS]
    vals = [v for e in group for v in (e["lo"], e["hi"]) if v] + [r["lo"] for r in refs]
    xmin, xmax = min(vals) / 10 ** 0.3, max(vals) * 10 ** 0.6
    refs = [r for r in refs if xmin <= r["lo"] <= xmax]
    for old in FOCUS_BUILD_DIR.glob("03f_*.png"):  # names follow the entries, so clear the old frames
        old.unlink()
    outs = [plot_focus_png(items, secs, 0, xmin, xmax, refs, colours[FOCUS_GROUP], "03f_00_empty")]
    for k, (_, e) in enumerate(items, start=1):
        outs.append(plot_focus_png(items, secs, k, xmin, xmax, refs, colours[FOCUS_GROUP], f"03f_{k:02d}_{slug(e['label'])}"))
    print(f"Focus (03f, {FOCUS_GROUP}): " + ", ".join(e["label"] for _, e in items)
          + (f"   left out (group not shown): {', '.join(left_out)}" if left_out else ""))
    return outs


# ---------- main ----------
def main():
    rows, skipped, unresolved, view = collect()
    print(f"Base: {BASE_FILE.relative_to(VAULT).as_posix()}  (view: {view})")
    for w in warnings:
        print(f"  WARNING: {w}")
    if not rows:
        sys.exit("No plottable entries found.")

    def pick(plot):
        return [r for r in rows if plot in r["plots"]]

    ov_all, zm_all = pick("Overview"), pick("Zoom")
    # The metal-side groups feed the overview from all their entries, so the two metal rows match the 03c groups
    ov_all += [r for r in zm_all if r["category"] in OVERVIEW_ROW_OF and r not in ov_all]
    # Paper and patent entries in the overview only extend their row's span (drawn lighter), never drawn on their own
    # Bulk metals are not an overview row: the overview has a single copper reference line instead (2026-11-30)
    ov = overview_areas([{**r, "category": OVERVIEW_ROW_OF.get(r["category"], r["category"])}
                         for r in ov_all if r["type"] != "Band" and r["status"] != "Reference"
                         and r["category"] != "Bulk metals (reference)"])
    ov_bands = []  # background bands (insulative / ESD / EMI / ...) removed from the overview on 2026-11-26
    zm = [r for r in zm_all if r["type"] != "Band"
          and (r["hi"] or r["lo"]) >= ZOOM_WINDOW[0] * 0.5 and r["lo"] <= ZOOM_WINDOW[1] * 2]
    outside = sorted(r["note"] for r in zm_all if r["type"] != "Band" and r not in zm)
    zm_bands = [dict(r) for r in zm_all if r["type"] == "Band"]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    outs = []
    if ov:
        outs += [plot_overview_png(ov, ov_bands), plot_html(ov, ov_bands, "overview")]
    def zoom_rows():
        """Copies regrouped for the state-of-the-art plot: row = availability, family = the original category."""
        return [{**r, "family": r["category"], "category": ZOOM_ROWS.get(r["status"], r["status"])} for r in zm]

    no_row = sorted(f"{r['note']} ('{r['status']}')" for r in zm if r["status"] not in ZOOM_ROWS)
    if zm:
        outs += [plot_zoom_png(zoom_rows(), zm_bands), plot_html(zoom_rows(), zm_bands, "zoom")]
    if no_row:
        print(f"WARNING: Commercial status without a state-of-the-art row (drawn in its own row): {', '.join(no_row)}")

    n_warn = len(warnings)
    cat = category_entries(zm)
    for w in warnings[n_warn:]:
        print(f"  WARNING: {w}")
    if cat:
        cat_refs = [r for r in zm if r["status"] == "Reference"]
        outs += [plot_categories_png(cat, cat_refs), plot_categories_html(cat, cat_refs)]
        n_warn = len(warnings)
        outs += [plot_selected_png(cat, cat_refs), plot_selected_html(cat, cat_refs)]
        outs += plot_selected_build(cat, cat_refs)
        outs += plot_ranking_build(cat)
        outs += plot_focus_build(cat, cat_refs)
        for w in dict.fromkeys(warnings[n_warn:]):
            print(f"  WARNING: {w}")
    print(f"Categories (03c): {len(cat)} entries in {len({e['category'] for e in cat})} groups.")

    print(f"Overview: {len(ov)} entries + {len(ov_bands)} bands.  Zoom: {len(zm)} entries + {len(zm_bands)} bands.")
    print(f"Skipped (no value): {len(skipped)}  {', '.join(sorted(skipped))}")
    if unresolved:
        print(f"Unresolved Source note links: {', '.join(sorted(unresolved))}")
    if outside:
        print(f"Zoom entries outside the window (not drawn): {', '.join(outside)}")
    print(f"Still 'To validate': {sum(r['to_validate'] for r in rows)} of {len(rows)} plotted-capable entries")
    print("Wrote: " + "\n       ".join(o.relative_to(VAULT).as_posix() for o in outs))


if __name__ == "__main__":
    main()
