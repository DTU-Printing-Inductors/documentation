# Conductive feedstocks

Figures of volume resistivity (Ω·m) for the review, generated from the entries in [[Conductive feedstocks.base]]:

1. **Overview**: commercial AM feedstocks from insulators to metals, kept general. One thick bar per category showing its commercial span only (research and patents are left to 03b/03c), plus a box marking the state-of-the-art window, labelled at its top. No background bands. No format or product detail: a row that has no `Area` entry gets one bar spanning its products.
2. **State of the art by availability** (`03b_feedstock_state_of_the_art`): the near-metal window, rows from `Commercial status` (Commercially available, Research, Patents); colour repeats the row, shape = feedstock format (filament ● / pellet ■ / ink ▲ / molded ◆), hollow = requires sintering, bars = ranges.
3. **State of the art by category** (`03c_feedstock_categories`): the same window (1e-8 to 1e-3 Ω·m) drawn as a ladder. This is where the detail goes.
   - **rows** = the category notes: every folder in `State of the art/` holding a note of its own name (`Low-melt alloy hybrids/Low-melt alloy hybrids.md`). Each group's row holds every material linked in its `## Material selection` table (links to a material note are matched to the plot entry whose `Source note` points at it). Rows are sorted by their members' median conductivity, lowest at the top. A new group note becomes a new row; the script warns about links that match no entry and about state-of-the-art entries that are in no group. The groups (how the conducting path forms):
     1. Metal-filled polymers: thermoplastic with solid metal filler; the particles only touch, so contact resistance caps conductivity
     2. Cured inks and pastes: metal flakes in a binder that is only cured or dried (≤150 °C), no sintering. Same mechanism as row 1, printed as an ink. An ink that needs sintering goes in row 6
     3. Low-melt alloy hybrids: a low-melt alloy melts during compounding and welds the Cu/Ni filler into a metal network (review: Amoabeng & Velankar 2018, [10.1002/pen.24774](https://doi.org/10.1002/pen.24774))
     4. Low-melt alloy filaments: dense Sn/Bi-based alloy, solid at room temperature; capped by the alloy itself (bulk tin is 8.7e6 S/m)
     5. Liquid metals: Ga alloys, liquid at room temperature; need a sealed channel (e.g. Lazarus 2019 filled printed channels with Galinstan)
     6. Sintered metals: particles fused at 250–1000 °C after printing (nanosilver paste, bound-metal Cu), too hot for a co-printed PA12 core (melts at ~178 °C). The plot shows only the row names; these descriptions live here
   - **filled / hollow** = `Printed`: printed by material extrusion in a paper or product, or not yet (molded or patent only). It says whether the material has been printed, not where the plotted value was measured
   - **grey** = `Context only`: shown for comparison only (no entry uses it at the moment)
   - **whisker** = the source gives a range (`"lo-hi"`); dashed when not printed yet
   - **faint band** = the row's span over its candidates (grey entries left out)
   - **ring + bold label** = the group's `Selected material`
   - **colour** repeats the row; groups take the reference palette's colours in alphabetical order, so a group keeps its colour when the row order changes. Bulk metals (`Reference`) are dashed vertical lines, copper darkest
   - **top axis** = conductivity relative to copper (% IACS)
   - **labels**: entries in the same row from the same manufacturer share one label (e.g. "Electrifi (3 grades)", "Siemens PA6/PPS"); a label pushed two slots out gets a leader line. Names, values and printed status for each entry are in the HTML hover

4. **Selected material per category** (`03d_feedstock_selected`): the same window and rows as 03c, styled like the overview (no legend, row name beside its bar, dashed row dividers). Each row shows one bar spanning all the group's entries (commercial, research and patents, the same span as 3c's band) and one white marker with a bold label for the group's `Selected material`. Bulk metals are dashed lines and % IACS is on the top axis. A group with no `Selected material` gets a warning and no marker. The subfolder `03d_build/` holds the same figure built up one category at a time in row order (`03d_1_metal-filled-polymers.png` … `03d_6_sintered-metals.png`). Every frame has the same axes and size, so the images line up when stepped through on slides.

**Gap claim (to re-check: Kupros Cu29 at ~1.2e-7 Ω·m and the Heraeus silver ink at 7e-7 Ω·m are commercial and sit inside this range; the gap strip was removed from the plot):** no commercial feedstock that works as printed, without sintering, sits between about 1e-7 and 1e-5 Ω·m. Only injection-molded research and molding compounds reach that range (Siemens/JST alloy hybrids, TinCo 50, silver-flake filaments). Sintered copper bound-metal/MIM gets below it, but only after ~1000 °C sintering, which a co-printed PA12-FeSiAl core can't survive.

![[03a_feedstock_overview.png]]

![[03b_feedstock_state_of_the_art.png]]

![[03c_feedstock_categories.png]]

![[03d_feedstock_selected.png]]

Run from the vault root:
```bash
uv run figures/03_conductive_feedstocks/make.py
```
Output in `figures/03_conductive_feedstocks/`: `03a_feedstock_overview`, `03b_feedstock_state_of_the_art`, `03c_feedstock_categories` and `03d_feedstock_selected` (each .png/.html), plus the slide builds `03d_build/`, `03e_ranking_build/` and `03f_hybrids_build/`.

## Rows (`Plot category`)
Order is set in the script (`ROW_ORDER`, `ZOOM_ROW_ORDER`). New categories are appended at the bottom.

Overview:
1. Unfilled thermoplastics (reference)
2. Antistatic (between insulating and ESD-safe; thin evidence, see its area note)
3. ESD / static dissipative
4. Carbon fibre-filled
5. Carbon black
6. Graphene / CNT
7. Metal-polymer: metal particles held in a polymer. Built from the *Metal-filled polymers*, *Low-melt alloy hybrids* and *Cured inks and pastes* groups (`OVERVIEW_ROW_OF`). Includes molding-only compounds (TinCo 50, RTP EMI 161).
8. Metals: no polymer in the conducting path. Built from the *Low-melt alloy filaments*, *Liquid metals* and *Sintered metals* groups plus the bound-metal/MIM area entry.
9. Bulk metals (reference)

The entries of the six groups feed the overview whether or not their `Plots` lists Overview, so the two metal rows always match 03c.

State of the art (category plot): rows come from the group notes, not from `Plot category`. `Plot category` still decides the overview row (via `OVERVIEW_ROW_OF`).

## Folders
```
Conductive feedstocks/
├── Conductive feedstocks.md / .base   this note and the base the script reads
├── Overview/                          ranges and products that only feed the overview (03a)
├── References/                        bulk metals (dashed lines in every plot)
└── State of the art/
    ├── State-of-the-art evaluation criteria.md, category evaluation matrix.base, Material choosing criteria.md
    └── <category>/                    <category>.md (scores, Material selection table) + its entries
        (Low-melt alloy hybrids keeps its entries in Entries/)
```
The base reads every note under `Conductive feedstocks/` that has an `Entry type`; `Plots` decides which figures draw it. The folder of an entry is for tidiness only: its 03c row comes from the `## Material selection` table of the category note that links it, and its overview row from `Plot category`.

## How to add an entry
Name the note after the material (no prefix), put it in its category folder (or `Overview/`, `References/`) and link it in the category note's `## Material selection` table. If the name is taken by another note (a company, a material note), add a word, e.g. `StackedCircuits filament`. One note per material: the datasheet values and the plot properties live in the same note.

| Entry type | Properties | Body |
|---|---|---|
| `Product` | Material template + plot properties. One value in `Volume resistivity (Ω·m)`, or `"lo-hi"` when the source gives a range | Source with the original unit |
| `Paper` | `Commercial status: Research` | Source with the original unit |
| `Patent` | `Commercial status: Patent` | Source with the original unit |
| `Range` | `Volume resistivity (Ω·m): "lo-hi"`, e.g. `"6.5e-2-4.8e-1"`. Ranges known only as surface resistance go in `Surface resistance (Ω)` and are drawn hatched | **`## Sources`** listing every paper/datasheet and the value it supports, plus a `## To validate` checklist |
| `Reference` | Bulk metals | |

- **`Source note: "[[material note]]"`** (optional): an entry can still read its value, manufacturer and format from another note instead of holding them itself. No entry uses this at the moment.

- **`Plots`:** `Overview`, `Zoom`, both, or empty (kept as a record, not drawn).
- **`Commercial status`:** `Commercial AM feedstock`, `Commercial molding-only`, `Research` (papers), `Patent`, `Reference` (bulk metals). Shown in the hover; `Reference` entries become the bulk-metal lines.
- **`Printed: true/false`** (state-of-the-art entries): filled if the material has been printed by material extrusion in a paper or product, hollow if not yet. The script warns about state-of-the-art entries without it and draws them as not printed.
- **`Context only: true`:** drawn grey in the state-of-the-art plot and left out of the row's band. For inks and liquid metals that aren't pellet or filament candidates.
- **`Requires sintering: true`:** recorded; in the state-of-the-art plot sintering shows as the *Sintered metals* row.
- **Ranges:** any entry can hold `"lo-hi"` in `Volume resistivity (Ω·m)`; the state-of-the-art plot draws it as a whisker. Say in the body what each end is.
- **Units:** convert everything to Ω·m (1 Ω·cm = 0.01 Ω·m; %IACS → 1.7241e-8 / fraction) and keep the original value and unit in the body.

## Sources to validate
- Areas:
  - [[Unfilled thermoplastics]]: PLA value in Dichtl et al. 2017 still to read; needs a textbook/peer-reviewed source
  - [[ESD static dissipative filaments]]: now plotted from vendor **volume** resistivity (1e4-1e9 Ω·cm); peer-reviewed leads (Mahmoodi 2012, Dorigato 2017) still to read
  - [[Antistatic filaments]]: one vendor grade plus the EIA-541 limit; needs a peer-reviewed source
  - [[Carbon fibre-filled]]: mixed molded/printed basis; confirm the J. Mater. Eng. Perform. 2021 details
  - [[Carbon black filaments]]: Nowka et al. 2024 (filament values); decide filament vs printed basis
  - [[Graphene and CNT filaments]]: Nowka et al. 2024
  - [[Sintered copper bound metal and MIM]]: Sakib-Uz-Zaman & Khondoker 2023 review
- [[Amolen Conductive PLA]]: the quoted 1.5 Ω·cm vs the measured 22.33 Ω·cm don't agree
- Every bulk-metal note: cite the primary standard / handbook

