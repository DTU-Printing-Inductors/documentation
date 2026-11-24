# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "plotly", "matplotlib"]
# ///
"""
Figure 02: Sankey of the soft magnetic compound search:

  Magnetic compound suppliers searched
    -> offer soft magnetic compounds        / no soft magnetic compounds
    -> compounds identified (material notes) / offered, not identified yet
    -> compounds gathered (material notes)
    -> complete (permeability + saturation) / partial (one value) / no values

Companies come from notes/companies/** (Group == COMPANY_GROUP). Compounds are the notes that
notes/hardware/Soft magnetic materials.base shows (same filters, read from the base file).
Re-run after updating notes:   uv run figures/02_soft_magnetic_search_sankey/make.py
Writes 02_search_sankey.(png|html) next to this script.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_shared"))
import vaultplot as vp  # noqa: E402

# ---------- settings ----------
VAULT = vp.VAULT
BASE_FILE = VAULT / "notes" / "hardware" / "Soft magnetic materials.base"  # same base as figure 01
MU_KEY = "Permeability"
JS_KEY = "Magnetic saturation (T)"
COMPANY_DIR = VAULT / "notes" / "companies"
COMPANY_GROUP = "Magnetic compound supplier"
FOUND_TERMS = ["soft magnetic pellets"]  # a company "offers" if its Found list contains one of these (any case)
OUT_DIR = Path(__file__).resolve().parent
OUT_NAME = "02_search_sankey"

C_COMPANY = vp.PALETTE[0]   # company stages
C_COMPOUND = vp.PALETTE[2]  # compound stages
C_DROP = vp.GREY            # drop-offs
C_PARTIAL = "#eda100"


def draw_fig(labels, colors, col, unit, val, links):
    """Sankey drawn natively with matplotlib (not a screenshot of the HTML).
    links = (source, target, amount_in_source_units, amount_in_target_units). Company and compound
    stages get separate vertical scales (different units). Labels are moved apart until none overlap."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    n_cols = max(col) + 1
    gap, node_w, usable = 0.05, 0.016, 0.80
    totals = {u: max(sum(v for v, c, uu in zip(val, col, unit) if c == k and uu == u) for k in range(n_cols))
              for u in set(unit)}
    scale = {u: usable / t if t else 0 for u, t in totals.items()}
    height = [v * scale[u] for v, u in zip(val, unit)]
    # leave room on the left for the first column's labels and on the right for the last column's
    xs = [0.17 + c * (0.66 / (n_cols - 1)) for c in col]
    y_top = [0.0] * len(val)
    order = {3: 0, 4: 1, 2: 2}  # within the company-outcome column: identified, not yet, none (top to bottom)
    for k in range(n_cols):  # stack each column top-down, centred vertically
        idx = sorted((i for i in range(len(val)) if col[i] == k and val[i] > 0), key=lambda i: order.get(i, i))
        span = sum(height[i] for i in idx) + gap * (len(idx) - 1)
        y = 0.5 + span / 2
        if k > 0 and len(idx) == 1:  # a lone node lines up with the top of the previous column, so skip-links pass under it
            prev = [j for j in range(len(val)) if col[j] == k - 1 and val[j] > 0]
            if prev:
                y = max(y_top[j] for j in prev)
        for i in idx:
            y_top[i] = y
            y -= height[i] + gap

    import textwrap
    labels = ["\n".join(textwrap.fill(part, 18) for part in l.split("\n")) for l in labels]
    fig, ax = plt.subplots(figsize=(17, 8), dpi=150)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    out_off, in_off = [0.0] * len(val), [0.0] * len(val)
    t = [i / 80 for i in range(81)]
    ease = [3 * s * s - 2 * s * s * s for s in t]
    for s, d, a_src, a_dst in links:
        h0, h1 = a_src * scale[unit[s]], a_dst * scale[unit[d]]
        y0, y1 = y_top[s] - out_off[s], y_top[d] - in_off[d]
        out_off[s] += h0
        in_off[d] += h1
        x0, x1 = xs[s] + node_w, xs[d]
        bx = [x0 + (x1 - x0) * u for u in t]
        top = [y0 + (y1 - y0) * e for e in ease]
        bot = [(y0 - h0) + ((y1 - h1) - (y0 - h0)) * e for e in ease]
        ax.fill_between(bx, bot, top, color=colors[d], alpha=0.30, linewidth=0, zorder=1)

    texts = []
    for i in range(len(val)):
        if val[i] <= 0:
            continue
        ax.add_patch(Rectangle((xs[i], y_top[i] - height[i]), node_w, height[i], color=colors[i], linewidth=0, zorder=2))
        first, last = col[i] == 0, col[i] == n_cols - 1
        if first:
            x, ha = xs[i] - 0.008, "right"
        else:
            x, ha = xs[i] + node_w + 0.008, "left"
        txt = ax.text(x, y_top[i] - height[i] / 2, labels[i], ha=ha, va="center", fontsize=10.5, color="#0b0b0b",
                      zorder=3, bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="none", alpha=0.9))
        texts.append((txt, col[i]))

    # Resolve label overlaps: within each column, push labels apart vertically until boxes don't touch.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    to_data = ax.transData.inverted()
    for k in range(n_cols):
        group = sorted([tx for tx, c in texts if c == k], key=lambda tx: -tx.get_position()[1])
        for _ in range(50):
            moved = False
            for a, b in zip(group, group[1:]):
                ba = a.get_window_extent(renderer).transformed(to_data)
                bb = b.get_window_extent(renderer).transformed(to_data)
                overlap = bb.y1 + 0.012 - ba.y0
                if overlap > 0:
                    xa, ya = a.get_position()
                    xb, yb = b.get_position()
                    a.set_position((xa, ya + overlap / 2))
                    b.set_position((xb, yb - overlap / 2))
                    moved = True
            if not moved:
                break
    # Across columns: a label must not touch another label, any node bar, or the canvas edge.
    # If it does, shrink its font a little; anything still clashing is reported.
    fig.canvas.draw()
    bars = [p.get_window_extent(renderer).transformed(to_data) for p in ax.patches]
    for tx, c in texts:
        for _ in range(8):
            box = tx.get_window_extent(renderer).transformed(to_data)
            clash = any(box.overlaps(o.get_window_extent(renderer).transformed(to_data)) for o, _c in texts if o is not tx) \
                or any(box.overlaps(b) for b in bars) or box.x0 < 0 or box.x1 > 1
            if not clash:
                break
            tx.set_fontsize(tx.get_fontsize() - 0.5)
            fig.canvas.draw()
        else:
            print(f"WARNING: label still overlaps after shrinking: {tx.get_text()!r}")
    ax.set_title("Soft magnetic compound search", loc="center", fontsize=15)
    return fig


def link_name(v) -> str:
    """'[[Barlog Plastics]]' / ['[[X]]'] / 'X' -> 'Barlog Plastics'."""
    if isinstance(v, list):
        v = v[0] if v else ""
    s = str(v or "").strip()
    m = re.search(r"\[\[([^\]|#]+)", s)
    return (m.group(1) if m else s).split("/")[-1].strip()


def as_list(v):
    if v is None:
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def collect_companies():
    companies = {}
    for path in COMPANY_DIR.rglob("*.md"):
        fm = vp.frontmatter(path)
        if str(fm.get("Group") or "").strip().lower() != COMPANY_GROUP.lower():
            continue
        found = [x.lower() for x in as_list(fm.get("Found"))]
        companies[path.stem] = {"offers": any(t in found for t in FOUND_TERMS), "folder": path.parent.name}
    return companies


def collect_compounds():
    keep, _ = vp.load_base_filter(BASE_FILE)
    out = []
    for path, rel in vp.vault_notes():
        fm = vp.frontmatter(path)
        if not fm or not keep(fm, rel):
            continue
        mu, js = vp.parse_value(fm.get(MU_KEY)), vp.parse_value(fm.get(JS_KEY))
        state = "complete" if mu is not None and js is not None else ("none" if mu is None and js is None else "partial")
        out.append({"note": path.stem, "company": link_name(fm.get("Manufacturer")), "state": state})
    return out


def main():
    companies = collect_companies()
    compounds = collect_compounds()
    if not companies:
        sys.exit(f"No companies with Group = {COMPANY_GROUP!r} found.")

    with_notes = {c["company"] for c in compounds}
    searched = sorted(companies)
    offers = [c for c in searched if companies[c]["offers"] or c in with_notes]
    identified = [c for c in offers if c in with_notes]
    counted = [c for c in compounds if c["company"] in identified]
    outside = sorted({c["company"] for c in compounds if c["company"] not in identified})
    flagged = [c for c in identified if not companies[c]["offers"]]

    n_s, n_o, n_i = len(searched), len(offers), len(identified)
    n_c = len(counted)
    split = {k: sum(c["state"] == k for c in counted) for k in ("complete", "partial", "none")}
    per_co = {co: sum(c["company"] == co for c in counted) for co in identified}

    labels = [
        f"Magnetic compound suppliers searched<br><b>{n_s} companies</b>",
        f"Offer soft magnetic compounds<br><b>{n_o} companies</b>",
        f"No soft magnetic compounds<br><b>{n_s - n_o} companies</b>",
        f"Compounds identified<br><b>{n_i} companies</b>",
        f"Offered, not identified yet<br><b>{n_o - n_i} companies</b>",
        f"Compounds gathered<br><b>{n_c} compounds</b>",
        f"Permeability + saturation<br><b>{split['complete']} compounds</b>",
        f"One value only<br><b>{split['partial']} compounds</b>",
        f"No values<br><b>{split['none']} compounds</b>",
    ]
    colors = [C_COMPANY, C_COMPANY, C_DROP, C_COMPANY, C_DROP, C_COMPOUND, C_COMPOUND, C_PARTIAL, C_DROP]
    hovers = [
        ", ".join(searched),
        ", ".join(offers),
        ", ".join(c for c in searched if c not in offers) or "none",
        "<br>".join(f"{co}: {per_co[co]} compounds" for co in identified),
        ", ".join(c for c in offers if c not in identified) or "none",
        f"{n_c} soft magnetic material notes",
        f"{split['complete']} with both values",
        f"{split['partial']} with permeability or saturation only",
        f"{split['none']} with neither",
    ]
    # (source, target, value); zero-value links are dropped so empty branches disappear
    links = [(0, 1, n_o), (0, 2, n_s - n_o), (1, 3, n_i), (1, 4, n_o - n_i), (3, 5, n_c),
             (5, 6, split["complete"]), (5, 7, split["partial"]), (5, 8, split["none"])]
    links = [l for l in links if l[2] > 0]

    import plotly.graph_objects as go

    def rgba(hex_, a):
        h = hex_.lstrip("#")
        return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"

    fig = go.Figure(go.Sankey(
        arrangement="snap",
        node=dict(label=labels, color=colors, pad=22, thickness=18, line=dict(width=0),
                  customdata=hovers, hovertemplate="%{customdata}<extra></extra>"),
        link=dict(source=[l[0] for l in links], target=[l[1] for l in links], value=[l[2] for l in links],
                  color=[rgba(colors[l[1]], 0.35) for l in links], hovertemplate="%{value}<extra></extra>"),
    ))
    fig.update_layout(
        title=dict(text="Soft magnetic compound search", x=0.5, xanchor="center"),
        font=dict(family="system-ui, Segoe UI, sans-serif", size=13, color="#0b0b0b"),
        paper_bgcolor="#fcfcfb", margin=dict(l=20, r=20, t=60, b=60),
    )

    html = vp.save_plotly_html(fig, OUT_DIR, OUT_NAME)
    # Static PNG drawn with matplotlib (headless-browser export is blocked on this machine).
    node_col = [0, 1, 2, 2, 2, 3, 4, 4, 4]  # "No soft magnetic compounds" sits with the other company outcomes
    node_unit = ["co", "co", "co", "co", "co", "cpd", "cpd", "cpd", "cpd"]
    node_val = [n_s, n_o, n_s - n_o, n_i, n_o - n_i, n_c, split["complete"], split["partial"], split["none"]]
    amounts = {(0, 1): (n_o, n_o), (0, 2): (n_s - n_o, n_s - n_o), (1, 3): (n_i, n_i),
               (1, 4): (n_o - n_i, n_o - n_i), (3, 5): (n_i, n_c),
               (5, 6): (split["complete"],) * 2, (5, 7): (split["partial"],) * 2, (5, 8): (split["none"],) * 2}
    plain = [re.sub(r"<br>", "\n", re.sub(r"</?b>", "", l)) for l in labels]
    static = draw_fig(plain, colors, node_col, node_unit, node_val, [(s, t, *amounts[(s, t)]) for s, t, _ in links])
    statics = vp.save_matplotlib(static, OUT_DIR, OUT_NAME, facecolor="white")
    import matplotlib.pyplot as plt
    plt.close(static)

    print(f"Searched ({COMPANY_GROUP}): {n_s}")
    print(f"  offer soft magnetic compounds: {n_o}   none: {n_s - n_o}")
    print(f"  compounds identified (have material notes): {n_i}   not yet: {n_o - n_i}")
    print(f"Compounds: {n_c}  -> complete {split['complete']}, one value {split['partial']}, none {split['none']}")
    print("Per company: " + ", ".join(f"{co} {per_co[co]}" for co in identified))
    if outside:
        print(f"WARNING: soft magnetic notes whose Manufacturer isn't a '{COMPANY_GROUP}' company (not counted): {', '.join(outside)}")
    if flagged:
        print(f"Note: has material notes but 'Found' lacks {FOUND_TERMS}: {', '.join(flagged)} (counted as offering)")
    print("Wrote: " + "\n       ".join(vp.rel(p) for p in statics + [html]))


if __name__ == "__main__":
    main()
