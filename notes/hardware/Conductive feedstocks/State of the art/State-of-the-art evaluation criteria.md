---
W Bonding to polymers: 0.5
W Deposition physics: 1
W Material availability: 1
W Conductivity: 1
W Hardware readiness: 0.75
---
## Matrix
![[State-of-the-art category evaluation matrix.base]]

## Papers
https://advanced.onlinelibrary.wiley.com/doi/10.1002/adem.202101476
# State-of-the-art evaluation criteria

The weights are the properties above, named exactly like the score properties on the category notes. [[State-of-the-art category evaluation matrix.base]] reads them from this note, so change a weight here and every total updates. A criterion with no weight here (or weight 0) is left out of the total.

**Total** = Σ(weight × score), counting only criteria that have a score. 

# Scoring
### Conductivity
Ranked by in order of their relative positions on the conductivity scale.
- **5:** The best
- **4:** 
- **3:** 
- **2:** 
- **1:** The worst
### Bonding to polymers
Can the category, by how it bonds, attach to polymers?
- **5:** The polymer matrix can be matched with other polymers, so it fuses.
- **3:** Needs mechanical interlock or an adhesive layer.
- **1:** Doesn’t wet or bond, needs encapsulation.

### Deposition physics
Describes the deposition physics, the lower the score the harder the processing.
- **5:** Thermoplastic melt
- **4:** Thermoplastic with a metal phase that melts (hybrid)
- **3:** Paste or ink with a low-temperature cure
- **2:** Molten metal alone
- **1:** Liquid at room temperature, needs channels or encapsulation

### Material availability
Are there materials in the category that have the following attributes:
- **5:** Commercial product you can buy now
- **4:** Available on request (samples, custom compound from a compounder, small supplier)
- **2:** Published recipe detailed enough to reproduce (filler, loading, matrix, process)
- **1:** Patent or a single report with no usable recipe

### Hardware readiness
What is the readiness of the hardware needed to print the category.
- **5:** Runs on the in-house FDM or the Mahor FGF as they are.
- **3:** Custom hardware would need to be implemented.
- **1:** Hardware does not exist and would need to be developed.