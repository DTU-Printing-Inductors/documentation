# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "matplotlib"]
# ///
"""
Figure 06: timeline of solid low-melt alloy hybrids and what happened around them, in parallel lanes.

Everything drawn comes from the note
    notes/hardware/Conductive feedstocks/State of the art/Low-melt alloy hybrids timeline.md
frontmatter: Title, Lanes (top to bottom), Highlight lane, Quiet from, Start year, End year;
body: a table | Year | Lane | Event | Source |. Year is `2010`, `2016–2019`, `2002–` (to the end of the axis)
or `…–` (from the start). An event starting with ★ is drawn as the closing star.

Run from anywhere:   uv run figures/06_hybrids_timeline/make.py
Writes 06_hybrids_timeline.png next to this script.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_shared"))
import vaultplot as vp  # noqa: E402

# ---------- settings ----------
NOTE = vp.VAULT / "notes" / "hardware" / "Conductive feedstocks" / "State of the art" / "Low-melt alloy hybrids timeline.md"
OUT_DIR = Path(__file__).resolve().parent
NAME = "06_hybrids_timeline"
HIGHLIGHT = "#e8a317"      # the low-melt alloy hybrid colour of figure 03
LANE_COLOURS = ["#5f87a6", "#8a8880", "#8c6fae", "#3f8a73", "#b5694f"]  # the other lanes, in lane order
QUIET = "#b9b7b0"
INK, MUTED, GRID = "#2b2b2b", "#6f6d66", "#e6e5df"
FONT = 8.5                 # event label size, pt
SLOTS = [0.24, -0.24, 0.44, -0.44]  # label offsets from the lane line (lane units), tried in this order
FIG_W = 13.0               # inches
LEFT, RIGHT = 0.16, 0.975  # axes position in figure fractions (lane names sit left of LEFT)

warnings = vp.warnings


def read_note():
    fm = vp.frontmatter(NOTE) or {}
    text = NOTE.read_text(encoding="utf-8")
    events = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.strip().startswith("|") or len(cells) < 3 or cells[0] in ("Year", "") or set(cells[0]) <= set("-:"):
            continue
        year, lane, label = cells[0], cells[1], cells[2]
        m = re.fullmatch(r"(…|\d{4})?\s*[–-]\s*(\d{4})?", year)
        if re.fullmatch(r"\d{4}", year):
            start = end = int(year)
        elif m:
            start = None if m.group(1) in (None, "…") else int(m.group(1))
            end = int(m.group(2)) if m.group(2) else None
            if start is None and end is None and m.group(1) != "…":
                warnings.append(f"{NOTE.name}: can't read year '{year}' ({label})")
                continue
        else:
            warnings.append(f"{NOTE.name}: can't read year '{year}' ({label})")
            continue
        span = start != end or (start is None and end is None)  # `…–` = the whole axis
        events.append({"start": start, "end": end, "span": span, "lane": lane, "label": label,
                       "star": label.startswith("★")})
    return fm, events


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.transforms import blended_transform_factory

    fm, events = read_note()
    lanes = list(fm.get("Lanes") or dict.fromkeys(e["lane"] for e in events))
    for e in events:
        if e["lane"] not in lanes:
            warnings.append(f"{NOTE.name}: lane '{e['lane']}' of '{e['label']}' is not in Lanes (appended)")
            lanes.append(e["lane"])
    hl = fm.get("Highlight lane")
    x0, x1 = int(fm.get("Start year") or 1995), int(fm.get("End year") or 2028)
    quiet = fm.get("Quiet from")
    others = iter(LANE_COLOURS * 3)
    colour = {ln: HIGHLIGHT if ln == hl else next(others) for ln in lanes}

    fig_h = 1.15 * len(lanes) + 1.3
    fig, ax = plt.subplots(figsize=(FIG_W, fig_h), dpi=200)
    fig.subplots_adjust(left=LEFT, right=RIGHT, top=1 - 0.75 / fig_h, bottom=0.55 / fig_h)
    ax.set_xlim(x0, x1)
    ax.set_ylim(len(lanes) - 0.4, -0.6)
    ax.set_yticks([])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#cfcdc6")
    decades = range((x0 // 5 + 1) * 5, x1 + 1, 5)
    ax.set_xticks(list(decades))
    ax.tick_params(axis="x", length=0, labelsize=10, colors=INK, pad=6)
    for xv in decades:
        ax.axvline(xv, color=GRID, lw=0.8, zorder=0)
    fig.suptitle(fm.get("Title") or "", x=(LEFT + RIGHT) / 2, y=1 - 0.28 / fig_h, fontsize=15, fontweight="bold",
                 color=INK)

    years_per_pt = (x1 - x0) / (FIG_W * 72 * (RIGHT - LEFT))
    width = lambda s: len(s) * FONT * 0.55 * years_per_pt  # label width in years (estimate)

    for li, ln in enumerate(lanes):
        y, col = li, colour[ln]
        ax.text(0.012, y, ln, transform=blended_transform_factory(fig.transFigure, ax.transData), fontsize=10.5,
                fontweight="bold", color=col if ln == hl else INK, ha="left", va="center")
        # lane line: highlight lane coloured until `Quiet from`, then grey and dashed
        if ln == hl and quiet:
            ax.plot([x0, quiet], [y, y], color=col, lw=2.2, alpha=0.55, zorder=2, solid_capstyle="butt")
            ax.plot([quiet, x1], [y, y], color=QUIET, lw=2.0, ls=(0, (3, 2)), zorder=2)
            ax.text((quiet + x1) / 2, y + 0.24, "quiet", ha="center", va="center", fontsize=9, style="italic",
                    color=MUTED)
        else:
            ax.plot([x0, x1], [y, y], color=GRID, lw=1.6, zorder=1)
        occupied = {s: [] for s in SLOTS}
        span_rows = []  # (start, end, offset) of the spans drawn so far; overlapping spans are stacked
        lane_events = sorted((e for e in events if e["lane"] == ln),
                             key=lambda e: (x0 if e["start"] is None else e["start"]))
        for e in lane_events:
            s = x0 if e["start"] is None else e["start"]
            t = x1 if e["end"] is None else e["end"]
            dead = ln == hl and quiet and s >= quiet
            ecol = QUIET if dead else col
            off = 0.0
            if e["span"]:
                off = next(o for o in (0.0, 0.1, -0.1, 0.2, -0.2)
                           if all(t <= a or s >= b or o != oo for a, b, oo in span_rows))
                span_rows.append((s, t, off))
                ax.plot([s, t], [y + off, y + off], color=ecol, lw=5, alpha=0.85, zorder=4, solid_capstyle="butt")
            elif e["star"]:
                ax.scatter([s], [y], s=420, marker="*", color=HIGHLIGHT, edgecolors=INK, linewidths=0.8, zorder=6)
            else:
                ax.scatter([s], [y], s=60, color=ecol, edgecolors="white", linewidths=1.0, zorder=5)
            label = e["label"].lstrip("★").strip() if e["star"] else e["label"]
            lab = f"{label} ({e['start']}–{e['end'] or ''})" if e["span"] and e["start"] else label
            # first slot where the label doesn't overlap one already placed; labels start at the event, or end
            # at it when they would run past the axis
            w = width(lab)
            anchor_right = s + w > x1
            lo, hi = (s - w, s) if anchor_right else (s, s + w)
            slot = next((sl for sl in SLOTS if all(hi < a - 0.4 or lo > b + 0.4 for a, b in occupied[sl])), SLOTS[-1])
            occupied[slot].append((lo, hi))
            ax.plot([s, s], [y + off, y - slot * 0.8], color=ecol, lw=0.7, alpha=0.6, zorder=3)
            ax.text(s, y - slot, lab, ha="right" if anchor_right else "left", va="center", fontsize=FONT,
                    fontweight="bold" if e["star"] else "normal",
                    color=INK if e["star"] else (MUTED if dead else "#3a3a3a"), zorder=7,
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.8))

    out = vp.save_matplotlib(fig, OUT_DIR, NAME, bbox_inches=None)[0]
    plt.close(fig)
    print(f"Timeline (06): {len(events)} events in {len(lanes)} lanes from {vp.rel(NOTE)}")
    print(f"       {vp.rel(out)}")
    vp.print_warnings()


if __name__ == "__main__":
    main()
