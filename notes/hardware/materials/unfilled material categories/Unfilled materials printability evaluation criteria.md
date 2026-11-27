---
C Warpage & adhesion: 1
C Adoption: 0.5
C Equipment: 0.75
C Application: 1
W Thermal expansion: 0.3
W Crystallinity: 0.3
W Surface energy: 0.2
W Shrinkage: 0.2
W Printing evidence: 0.6
W Processing temperature: 0.4
W Chamber: 0.5
W Fumes: 0.3
W Moisture: 0.2
W Permeability: 0.4
W Soft magnetic availability: 0.4
W Heat deflection temperature: 0.2
---
## Matrix
![[Unfilled polymer evaluation matrix.base]]

Full assessment of the candidates only. For printability against the reference materials (ABS, PET-G, PLA), without permeability and availability, see [[Unfilled polymer printability comparison]].

## Source
Good paper for justifying the criteria - https://onlinelibrary.wiley.com/doi/epdf/10.1002/mame.202200197
# Unfilled polymer printability evaluation criteria

Scores the unfilled polymer matrices of the soft magnetic compounds for pellet extrusion on the Mahor V5. One note per polymer in `notes/`, created by `uv run tools/sync_polymer_notes.py --write` (rerun it after adding compounds; it never overwrites what you wrote).

**Weights come in two levels**, both in the properties above, so the categories stay balanced however many criteria each has:
- `C <category>`: how much the category counts.
- `W <criterion>`: the criterion's share of its category. The shares in one category add up to 1 (figure 04 warns if they don't).

A criterion's effective weight is C × W (e.g. Thermal expansion: 1 × 0.35 = 0.35). The `W` names match the score properties on the polymer notes; adding a `W <name>` weight and rerunning the sync script adds an empty `<name>` property to every polymer note. A criterion with no weight (or 0) is left out. The bases read the weights from this note, so change one here and every total updates; a new criterion also has to be added to the `total` formula of the bases, with its category's `C`.

**Total** = Σ(C × W × score) in points, counting only criteria that have a score. The maximum is 5 × ΣC over the categories counted (16.25 for the full assessment, 11.25 for the printability comparison). Figure 04 shows each criterion's weight W (its share of the category) and each category's weight C in grey next to the category name.

Category weights: Warpage & adhesion 1 (the main way printing fails); Application 1 (the reason for the matrix); Equipment 0.75 (real cost and effort with the open-frame Mahor: enclosure or heated chamber, dryer, extraction); Adoption 0.5 (the Mahor reaches 400 °C+, so processing temperature rarely blocks a polymer, and printing evidence partly overlaps with commercial availability).

Shares: Warpage & adhesion: Thermal expansion 0.35 (largest single material effect on warpage, Fitzharris 2018), Crystallinity 0.3 (crystallisation shrinkage, not covered by CTE), Surface energy 0.2 (adhesion resists warping), Shrinkage 0.15 (moulding-specific and overlaps the other two). Adoption: Printing evidence 0.6, Processing temperature 0.4. Equipment: Chamber 0.5 (means building hardware), Fumes 0.3 (health, extraction), Moisture 0.2 (a dryer is cheap and common). Application: Permeability 0.4, Soft magnetic availability 0.4, Heat deflection temperature 0.2.

**Categories:** each criterion below has a `Category:` line. Figure 04 colours by it: one colour per category, shades within it (darkest = highest weight). Change or add a category here (with a `C` weight) and the figure follows.
- **Warpage & adhesion** (Shrinkage, Crystallinity, Thermal expansion, Surface energy): a part warps when its shrinkage stress beats its adhesion to the bed and between layers; low surface energy polymers (PE, PP) are the classic warpers.
- **Equipment** (Fumes, Moisture, Chamber): what extra equipment the material needs: extraction (Fumes), a dryer (Moisture), an enclosure or heated chamber (Chamber).
- **Adoption** (Printing evidence, Processing temperature): how established printing it is, and how ordinary a printer it needs.
- **Application** (Permeability, Soft magnetic availability, Heat deflection temperature): how well it serves as a core matrix; not in the printability comparison.

Every score is read from one value property on the polymer note (named under each criterion), and that value's source goes in the note's `## Sources` section, so each score can be traced back.

**Numerical ranges**: when a materials temperature for example has a range, the midpoint is taken.

**Calculated scores:** Processing temperature, Shrinkage, Moisture, Surface energy, Crystallinity, Heat deflection temperature and Thermal expansion are calculated by the base from their value property; you only enter the number. Chamber is scored on the note from a print guide; Mould temperature is kept for reference only. A value exactly on a band limit gets the better score (exactly 300 °C scores 4, exactly 1.2 % shrinkage scores 4, exactly 42 mN/m surface energy scores 5). Fumes and Printing evidence are scored on the note; Soft magnetic availability and Max permeability are filled in by the script (the base scores Max permeability).

## Pass/fail
**Max processing temperature ≤ 500 °C** (the Mahor's rating). A polymer above it is not scored.

# Scoring
### Processing temperature
Category: Adoption
Value: `Max processing temperature (°C)`, the highest recommended melt temperature on the datasheet. Hotter is harder to print.
- **5:** ≤ 250 °C
- **4:** 250–300 °C
- **3:** 300–350 °C
- **2:** 350–400 °C
- **1:** 400–500 °C

### Shrinkage
Category: Warpage & adhesion
Value: `Mould shrinkage (%)`, from the datasheet (ISO 294-4 or ASTM D955, flow direction, unfilled grade). Got the range from https://www.specialchem.com/plastics/guide/shrinkage, arbritary scale. Also the values for this is taken from here. 
- **5:** ≤ 0.7 %
- **4:** 0.7–1.2 %
- **3:** 1.2–1.8 %
- **2:** 1.8–2.5 %
- **1:** > 2.5 %

### Crystallinity
Category: Warpage & adhesion
Value: `Crystallinity (%)`, the degree of crystallinity Xc of the unfilled polymer, either as reported in a paper or calculated by you as Xc = (ΔHm − ΔHc) / ΔH°m × 100 %, with ΔHm the melting enthalpy and ΔHc the cold crystallisation enthalpy (first DSC heating), and ΔH°m the reference enthalpy of a 100 % crystalline sample. Take ΔHm, ΔHc and ΔH°m from the same paper, and note in `## Sources` the paper, the sample type (printed, moulded) and the ΔH°m used. More crystallinity means more volume shrinkage on solidifying, so more warping; it overlaps with mould shrinkage, hence the lower weight. Amorphous polymers (no melting peak) get ΔHm = 0. Scale is arbitrary (spread over typical values: amorphous 0 %, polyamides ~20–35 %, polyolefins and POM ~40–80 %).
- **5:** ≤ 10 %
- **4:** 10–25 %
- **3:** 25–40 %
- **2:** 40–55 %
- **1:** > 55 %

### Fumes
Category: Equipment
Scored directly on the note (`Fumes`); the reason goes in `## Sources`, from the safety data sheet (section 10, hazardous decomposition products) or a published emissions study. The values are acquired from a google search.
- **5:** No notable emissions at processing temperature
- **3:** Fumes that need ventilation (e.g. ABS → styrene): the manufacturer recommends extraction, or an emissions study measures them
- **1:** Harmful gases at processing temperature, listed on the safety data sheet (e.g. PVC → HCl, POM → formaldehyde)

### Moisture
Category: Equipment
Value: `Water absorption (%)`The data is acquired from https://www.specialchem.com/plastics/guide/water-absorption-24-hours.
- **5:** ≤ 0.1 %
- **4:** 0.1–0.5 %
- **3:** 0.5–1.0 %
- **2:** 1.0–1.5 %
- **1:** > 1.5 %

### Printing evidence
Category: Adoption
Scored directly on the note (`Printing evidence`), the highest level found, with the link in `## Sources`. The material is searched on scholar with addition of 3d printing
- **5:** Commercial filament (or printing pellets) for extrusion printing exists
- **3:** Printed in ≥ 2 peer-reviewed papers
- **2:** Printed in 1 paper
- **1:** No printing reports found

### Thermal expansion
Category: Warpage & adhesion
Value: `CTE (×10⁻⁵ /°C)`, the coefficient of linear thermal expansion of the unfilled polymer, from https://www.specialchem.com/plastics/guide/coefficient-of-linear-thermal-expansion. The table gives a range across grades; the upper end is entered, as a cautious value. A printed part has no mould or packing pressure to hold it, so as each layer cools and contracts against the layers below, stress builds up and the part warps (Sola 2022, section 6.6: https://doi.org/10.1002/mame.202200197). In finite-element simulations of printed parts, CTE had the largest effect of all material properties on warpage, and lowering it lowered warpage by the same factor (Fitzharris et al. 2018: https://doi.org/10.1007/s00170-017-1340-8). CTE covers thermal contraction only; the extra shrinkage from crystallising is covered by Crystallinity. 

Bands: since warpage scales in proportion to CTE (Fitzharris), the bands are equal steps of 3 × 10⁻⁵ /°C, so each step down adds about the same warpage. They span the unfilled polymers in the table (about 3–20 × 10⁻⁵ /°C) and are anchored on the reference materials: PLA and PET-G (8–8.5) print warp-free in an open printer and score 4; ABS (up to 15) is known to warp without an enclosure and scores 2; 5 is for polymers clearly below PLA (≤ 6, e.g. PPS, PPA); 1 is for the high-expansion polymers above ABS (> 15, e.g. PP, PVC, LDPE).
- **5:** ≤ 6
- **4:** 6–9
- **3:** 9–12
- **2:** 12–15
- **1:** > 15

### Chamber
Category: Equipment
Scored directly on the note (`Chamber`) from the print guide of a filament maker for that polymer (unfilled grade), with the guide linked in `## Sources`. The guide says what the print needs around it: an open printer with a heated bed, an enclosure, or a heated chamber. A filled (e.g. carbon fibre) filament is not used, since fillers reduce warping and so the hardware needed. The Mahor V5 is open-frame, so 5 prints as it is, 3 needs an enclosure to be built and 1 needs a heated chamber
- **5:** open printer with a heated bed, no enclosure needed
- **3:** enclosure needed (including guides that recommend one against warping)
- **1:** heated chamber needed (including for larger or thick parts)

### Surface energy
Category: Warpage & adhesion
Value: `Surface energy (mN/m)`, the critical surface tension (Zisman method, mN/m = dyn/cm) from the https://www.accudynetest.com/polytable_03.html. I also used this website to get the values for the polymers. A proxy for how well the polymer bonds to other materials. For example, low-energy polymers (PE, PP) wet and bond poorly. Scale: I looked at low energy plastics here (https://kolorguide.com/surface-energy-chart-by-material/) and below 30 seems too low, and high energy was above 42, from the same source, and the middle was just filled in. 
- **5:** ≥ 42 mN/m
- **4:** 38–42 mN/m
- **3:** 34–38 mN/m
- **2:** 30–34 mN/m
- **1:** < 30 mN/m

### Soft magnetic availability
Category: Application
Value: `Soft magnetic grades`, the number of soft magnetic compounds in the vault with this matrix. Filled in by the script, score included.
- **5:** 3 or more grades
- **3:** 2 grades
- **1:** 1 grade

### Permeability
Category: Application
Value: `Max permeability`, the highest `Permeability` of any soft magnetic compound in the vault with this matrix (for a range, its upper end), with the compound it comes from in `Max permeability compound`. Both are filled in by the script on every run, so they follow the soft magnetic list; the base calculates the score. The best grade is used rather than an average, because the best grade is the one that would be picked, and weaker grades in the same matrix shouldn't pull it down. Permeability depends mostly on the filler and its loading; the matrix sets how much filler can be loaded, so the best value reached in a matrix stands in for that. Bands roughly double, since permeability is not linear in usefulness. A matrix with no permeability data gets no score.
- **5:** ≥ 80
- **4:** 50–80
- **3:** 30–50
- **2:** 15–30
- **1:** < 15

### Heat deflection temperature
Category: Application
Value: `HDT at 0.46 MPa (°C)`, the heat deflection temperature at 0.46 MPa (ISO 75 method B / ASTM D648) of the unfilled polymer, from https://www.specialchem.com/plastics/guide/heat-deflection-temperature-of-plastics. A core heats up from its own losses, so the matrix must keep its shape at the operating temperature. HDT is used instead of Tg because semicrystalline polymers (PA, PP, POM, PPS) stay stiff well above their Tg, so Tg would understate them. The 0.46 MPa value is used because a core carries little mechanical load (1.8 MPa is meant for high loads). The table gives a range across grades (each grade has one HDT); the minimum is entered, i.e. the weakest grade of that polymer, as a cautious value. Not part of the printability comparison, since it is about use, not printing.

Bands are set by how hot cores run: usually the operating range is 80-100 so it's a 3, so above 100 is great, and below 80 would be not ideal 
- **5:** ≥ 100 °C
- **3:** 80–100 °C
- **1:** < 80 °C
