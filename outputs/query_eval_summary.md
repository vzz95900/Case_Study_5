# 20-Query Pre-Task Warning Evaluation Summary

- **Scored queries:** 20 / 20
- **Mean Relevance (1–5):** 4.25
- **Human Grounding/Faithfulness Pass:** 20/20 (100.0%)
- **Programmatic Grounding Audit:** 20/20 (100.0%)

| Query ID | Trade | Top-1 Record | Confidence | Relevance (1–5) | Faithfulness | Notes |
| :--- | :--- | :--- | ---: | ---: | :--- | :--- |
| `Q01` | Formwork / Carpentry | `220886956` | 6.6% | 2 | Pass | Lexical trap: matched bridge crane repair instead of bridge pier shuttering |
| `Q02` | Excavation / Utilities | `220874903` | 84.8% | 5 | Pass | Exact PVC sewer pipe trench cave-in matches across all 3 |
| `Q03` | Roofing | `220916662` | 96.1% | 5 | Pass | Exact roof membrane + unprotected skylight falls |
| `Q04` | Electrical | `220913990` | 4.8% | 5 | Pass | Exact 480V PDU / switchgear arc-flash & shock |
| `Q05` | Masonry / Scaffolding | `220922827` | 62.6% | 5 | Pass | Exact tubular welded frame scaffold falls |
| `Q06` | Steel Erection / Rigging | `220931307` | 89.5% | 5 | Pass | Exact crane / boom truck overhead power-line contacts |
| `Q07` | Concreting | `220897078` | 0.4% | 4 | Pass | #1 & #2 concrete pumping incidents; #3 4th-floor framing fall |
| `Q08` | Welding / Pipefitting | `220965164` | 28.7% | 4 | Pass | #1 & #2 oxy-acetylene torch cutting; #3 mezzanine section fall |
| `Q09` | Glazing / Aerial Lift | `220789960` | 98.1% | 4 | Pass | All 3 scissor-lift wall/duct panel work (#2 pinned at ceiling) |
| `Q10` | Highway / Paving | `220835144` | 89.2% | 4 | Pass | All 3 asphalt paving / dump truck incidents (#1 train strike) |
| `Q11` | Rebar / Ironwork | `220960082` | 7.7% | 5 | Pass | #1 tying rebar mat; #2 & #3 rebar bending machines |
| `Q12` | Residential Roofing | `220815617` | 75.3% | 5 | Pass | #1 roofer on 28-ft aluminum ladder; #2 & #3 roof ladder access |
| `Q13` | Interior Finish / Plastering | `220864953` | 69.6% | 5 | Pass | Exact rolling/baker interior scaffold falls |
| `Q14` | Concrete Finishing | `220815021` | 0.8% | 2 | Pass | #1 off-topic TPO skylight; #2 & #3 match wet concrete/mixing |
| `Q15` | Formwork Stripping | `220916480` | 12.1% | 5 | Pass | All 3 formwork stripping/installation falls |
| `Q16` | Earthmoving | `220922652` | 85.0% | 4 | Pass | #1 trench plate pin; #2 excavator/trench box; #3 utility pole |
| `Q17` | Crane Operations | `220809495` | 42.2% | 4 | Pass | All 3 precast wall/roof panel crane & rigging incidents |
| `Q18` | General Labor / Summer | `220877732` | 0.0% | 4 | Pass | #1 & #3 heat stress unloading steel/containers; #2 lawn mower |
| `Q19` | Mechanical / Grinding | `220936108` | 92.9% | 5 | Pass | All 3 angle grinder / welding steel incidents |
| `Q20` | Foundation / Trenching | `220788392` | 0.9% | 3 | Pass | #2 backhoe fell in excavation & #3 8-ft trench; #1 milling grade |
