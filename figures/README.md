# Figures

One folder per figure: `NN_short_title/`, holding the script that makes it (`make.py`) and everything it writes.

- **NN is an ID, not the order in a paper or talk.** New figures take the next free number. Never renumber, or embeds and `\includegraphics` paths break.
- **Variants are letters**: `01a`, `01b`, `01c`. File names always start with the figure ID, so they stay unique across folders.
- **Each output comes in two formats**: `.png` for Obsidian and LaTeX, `.html` to explore (hover shows the note behind each point).
- **`_shared/vaultplot.py`** holds the code all figures share: reading bases and frontmatter, parsing values, the colour palette, saving.
- `images/` (outside this folder) is only for pasted or external images.

**Update everything** (polymer notes, then every figure) from the vault root, after adding or editing compounds:

```bash
uv run tools/update_all.py
```

It runs each step as its own script, prints what ran (OK / FAILED / SKIP) and lists every file it created or changed. Steps are listed in `STEPS` at the top of `tools/update_all.py`; add a new figure there, or it shows up as "NOT IN STEPS".

Run a single figure from the vault root:

```bash
uv run figures/01_soft_magnetic_bsat_vs_mu/make.py
```

In LaTeX, point to this folder once and include by ID:

```latex
\graphicspath{{../figures/}}
\includegraphics[width=\linewidth]{01_soft_magnetic_bsat_vs_mu/01b_bsat_vs_mu_coloured}
```

| ID | Figure | Variants |
|---|---|---|
| 01 | Soft magnetic materials: saturation vs permeability | a: matrix colours + ordered x, b: matrix colours, c: one colour, d: permeability per compound (bars) over the permeability score bands, e: soft magnetic grades per matrix (bars) over the availability score bands, f: table of the PA12 compounds, g: table of the PA6 compounds (sorted by permeability, ordered in bold; PNG + SVG + HTML) |
| 02 | Soft magnetic compound search (Sankey) | |
| 03 | Conductive feedstocks resistivity map (`03_conductive_feedstocks/`) | a: overview, b: state of the art by availability, c: state of the art by category (see below), d: selected material per category (+ `03d_build/`), e: category ranking build (`03e_ranking_build/`), f: low-melt alloy hybrids build (`03f_hybrids_build/`) |
| 04 | Unfilled polymer scores | a: stacked bars, full assessment, b: stacked bars, printability vs references, c: top 3 as rows, criteria as columns grouped by category (green 5 → grey 3 → red 1, faded where all three score the same), d: top 3 "choose by priority" cards (wording in `CARDS` in the script; PNG + SVG) |

| 06 | Timeline: why solid low-melt alloy hybrids went quiet (lanes: hybrids, what replaced them, regulation, academic attention, pellet extrusion). Events, lanes and years come from `Conductive feedstocks/State of the art/Low-melt alloy hybrids timeline.md` | |

| 05 | Printability tree: categories (with category weight) and their criteria | a: overview, b–d: one category highlighted each, for slides, e: overview with criterion weights, f: suitability tree (Printability + Application), g: f with criterion weights (PNG + SVG) |

**Note on 04:** nothing about the scoring is written in the script. Criteria and weights come from the criteria note (`C` = category weight, `W` = share within the category, effective weight C × W; totals in points), the bands from its bullet lists, which criteria count and which polymers show from the two bases, and the values from the polymer notes. If a band in a base differs from the criteria note, the script prints a warning.

**Note on 03:** `make.py` writes 03a, 03b, 03c and 03d (one bar and the selected material per group, styled like 03a). 03c was rebuilt on 2026-11-26 from the spec in `AM feedstock map.md`, now `Conductive feedstocks.md` (the 2026-11-20 version of the script was lost). Its rows come from the category notes, `Conductive feedstocks/State of the art/<category>/<category>.md`: an entry only appears in 03c once it is linked in its group's `## Material selection` table. The ring marks the group's `Selected material`; while that property is empty, it marks the table row whose reasoning starts with "Selected" or "Chosen" (or a group's only member).
