# Construction Accident Labeling Guide & Cause Taxonomy (OSHA 2015–2017)

This guide defines the standardized 4-field annotation schema used to extract structured safety knowledge from OSHA construction accident narrative abstracts (`Abstract Text`). It is designed for high inter-annotator reliability (Cohen's $\kappa \ge 0.75$) and direct mapping to pre-task hazard controls.

---

## General Annotation Rules

1. **Source of Truth — Narrative Only:** Annotate strictly from the free-text narrative (`Abstract Text` / `Event Description`). **Never** look at OSHA's coded fields (`Degree of Injury`, `Part of Body`, `Nature of Injury`, `Construction End Use`) while labeling.
2. **Primary / Immediate Mechanism:** When a chain of events occurs (e.g., a worker trips on rebar and falls 4 m off an unguarded slab edge), code the **primary injury-producing mechanism** (`Fall from height`) and the control that would have prevented the severe outcome (`Guardrails/edge protection`).
3. **No Speculation:** Only assign a specific `missing_control` or `equipment_involved` if it is explicitly stated or directly implied by standard construction mechanics in the text. Otherwise use `None stated` (for `missing_control`) or `None / not specified` (for `equipment_involved`).
4. **Evidence Span:** Always highlight/quote the shortest verbatim substring from the narrative that justifies the `cause` and `missing_control`.

---

## Field 1: `cause` (Closed Set — 8 Labels)

Select **exactly one** primary proximate hazard mechanism.

| Label | Definition | Inclusion Rules | Exclusion Rules | Example Snippet |
| :--- | :--- | :--- | :--- | :--- |
| `Fall from height` | Worker falls to a lower level ($\ge 1.2\text{ m}$ / 4 ft, or through an opening/roof/scaffold/ladder). | Falls from roofs, scaffolds, ladders, aerial lifts, formwork, steel beams, floor openings, or into trenches/shafts. | Same-level slips/trips without elevation drop (`Slip/trip`); object falling onto a worker (`Struck by object`). | *"Employee fell 18 ft from an unguarded scaffold platform to the concrete slab below."* |
| `Struck by object` | Worker is hit by a moving, falling, flying, or swinging object or vehicle. | Falling tools/materials, swinging crane loads, reversing dump trucks/excavators, nail-gun discharges, flying debris, collapsing walls/structures (non-trench). | Worker pinned/crushed between two objects (`Caught in/between`); soil wall collapse in trench (`Trench/cave-in`). | *"A bundle of steel rebar slipped from crane rigging and struck the laborer on the shoulder."* |
| `Caught in/between` | Worker is crushed, pinched, caught, or compressed between objects or inside machinery. | Trench-box pinch points, rotating shafts/gears, rollers, scissor lift pinch, crushed between backing truck and wall, pinned under overturned equipment. | Hit by a free-falling object without sustained entrapment (`Struck by object`); earthen trench collapse (`Trench/cave-in`). | *"Worker's hand was pulled into the unguarded conveyor pulley while clearing gravel."* |
| `Electrocution` | Injury caused by contact with energized electrical conductors, arc flash, or induced current. | Overhead power line contact (by crane/ladder/boom), live panel work, faulty temporary wiring/GFCI absence, underground cable strike. | Thermal burns from welding/torches without electrical source (`Chemical/burn`). | *"Aluminum ladder contacted a 13.8 kV overhead power line, electrocuting the painter."* |
| `Trench/cave-in` | Collapse or sloughing of soil/earth walls inside an excavation, trench, or utility ditch. | Partial or full burial by soil/rock inside trenches, sewer/pipe excavations, foundation cuts. | Worker falling into an open trench from surface (`Fall from height`); struck by excavator bucket (`Struck by object`). | *"The 9-foot unshored sewer trench wall collapsed, burying the pipe layer to his chest."* |
| `Slip/trip` | Loss of balance on the same level due to slippery surfaces, debris, hoses, or uneven ground. | Wet concrete, oil spills, tripping over extension cords/rebar on floor, twisted ankle on uneven grade. | Any fall resulting in dropping to a lower level (`Fall from height`). | *"Carpenter tripped over coiled air hoses on the ground floor and fractured his wrist."* |
| `Chemical/burn` | Thermal, chemical, or inhalation injury from hazardous substances, fire, steam, or hot work. | Welding/cutting flash burns, concrete/acid chemical burns, solvent vapors/CO poisoning in confined space, tar/asphalt burns, dust/silica acute exposure. | Electrical arc/shock burns (`Electrocution`). | *"Worker suffered second-degree burns when hot asphalt splashed from the kettle."* |
| `Other` | Clear occupational injury mechanism not fitting the 7 categories above. | Heat stroke/dehydration, overexertion/back strain from lifting, animal/insect stings, sudden medical event triggered by exertion. | Anything matching the 7 primary causes above. | *"Laborer collapsed with heat stroke after working 6 hours in 104°F ambient heat."* |

---

## Field 2: `activity` (Closed Set — 9 Labels)

Select **exactly one** standardized construction task the worker (or crew directly affecting the worker) was performing at the moment of the incident.

| Label | Definition & Scope | Typical Keywords |
| :--- | :--- | :--- |
| `Shuttering/formwork` | Erecting, stripping, bracing, or adjusting concrete forms, falsework, or shoring. | *formwork, shuttering, form panels, stripping forms, reshoring, falsework* |
| `Scaffolding` | Erecting, modifying, dismantling, climbing, or working from supported or suspended scaffolds. | *scaffold, tubular frame, plank, outrigger, swing stage, mast climber* |
| `Excavation` | Digging trenches, pits, utility ditches, grading, laying underground pipe in trenches, or backfilling. | *trench, excavation, ditch, backhoe, shoring box, sewer pipe, grading* |
| `Lifting/rigging` | Operating or signaling cranes, hoists, rigging loads, slinging, or moving heavy materials by mechanical lift. | *crane, rigging, sling, hoist, choker, load, signalperson, forklift, boom truck* |
| `Electrical work` | Installing, troubleshooting, testing, or connecting wiring, panels, breakers, transformers, or temporary power. | *panel, breaker, wiring, conduit, energized, circuit, junction box, transformer* |
| `Welding/cutting` | Arc welding, torch cutting, grinding, brazing, or hot work on steel or piping. | *welding, torch, oxy-acetylene, grinding, slag, hot work, cutting steel* |
| `Roofing` | Installing, repairing, tearing off, or waterproofing pitched or flat roofs, skylights, or roof decking. | *roof, shingle, skylight, roof deck, flashing, membrane, parapet* |
| `Concreting` | Pouring, pumping, screeding, finishing, vibrating, or cutting concrete slabs, piers, or columns. | *concrete pour, pump truck, trowel, vibrator, slab, ready-mix, rebar placement* |
| `Other` | Construction tasks not covered above (e.g., painting, masonry, drywall, demolition, ironwork/steel erection not on roof/scaffold, paving, general site cleanup/transport). | *demolition, painting, drywall, masonry, steel erection, driving truck, cleanup* |

**Tie-breaking rule for `activity`:**
- If a worker is **erecting/working on a scaffold to weld**, code `Scaffolding` if the incident is scaffold-related (e.g., plank broke, fell off scaffold), or `Welding/cutting` if the hazard came from the welding process (e.g., slag fire, arc burn).
- If a worker is **setting roof trusses with a crane**, code `Lifting/rigging` if a rigging/crane failure occurred, or `Roofing` if the worker fell from roof framing.

---

## Field 3: `equipment_involved` (Normalized Short Phrase)

Identify the **single primary piece of equipment, tool, or structure** directly involved in the event. Use lowercase normalized phrases from the preferred canonical list below whenever applicable; otherwise use a concise 1–3 word lowercase noun phrase.

**Preferred Canonical Phrases:**
- Access & Elevated Work: `scaffold`, `extension ladder`, `step ladder`, `aerial lift`, `scissor lift`, `roof edge`, `skylight`, `floor opening`
- Heavy Machinery & Vehicles: `mobile crane`, `tower crane`, `excavator`, `backhoe`, `forklift`, `dump truck`, `bulldozer`, `skid steer`, `concrete pump`
- Formwork & Structural: `formwork`, `rebar`, `steel beam`, `trench wall`, `trench box`
- Power Tools & Electrical: `overhead power line`, `electrical panel`, `circular saw`, `nail gun`, `angle grinder`, `welding torch`, `air compressor`
- Fallback: `none / not specified` (if no equipment/tool/structure is mentioned).

**Normalization Rules:**
- Remove brand names, dimensions, and adjectives unless essential to safety class (e.g., `"24-foot Werner aluminum extension ladder"` $\rightarrow$ `extension ladder`).
- Distinguish `mobile crane` vs `tower crane` if stated; use `crane` only if type is unspecified.
- Distinguish `extension ladder` vs `step ladder` vs `fixed ladder` if stated; use `ladder` if unspecified.

---

## Field 4: `missing_control` (Closed Set — 8 Labels)

Select the **single highest-priority engineering or administrative control** whose absence or failure directly enabled the accident (per hierarchy of controls).

| Label | Definition | When to Use |
| :--- | :--- | :--- |
| `Fall protection/harness` | Personal Fall Arrest System (PFAS), body harness, lanyard, lifeline, or tie-off anchor. | Worker working at height ($\ge 6\text{ ft}$ / 1.8 m) without harness, unhooked lanyard, or missing tie-off point. |
| `Guardrails/edge protection` | Standard guardrails, midrails, toeboards, skylight screens, hole covers, or ladder securing/3-point contact. | Unguarded floor/roof openings, missing scaffold guardrails, uncovered skylights, unsecured ladder slipping. |
| `LOTO/de-energization` | Lockout/Tagout, de-energizing circuits, clearance from overhead lines, or utility locate before digging. | Live electrical work, working within minimum approach distance of overhead lines, energized machinery maintenance. |
| `Trench shoring` | Trench box/shield, sloping, benching, or hydraulic shoring for excavations $\ge 5\text{ ft}$ (1.5 m). | Unshored, unsloped, or unbenched trench collapse; failure to inspect soil/water accumulation. |
| `Crane exclusion zone` | Swing-radius barricades, spotter/ground guide, load-limit/outrigger setup, or proper rigging inspection. | Struck by swinging load, crane tip-over, rigging failure, backing heavy vehicle without spotter/alarm. |
| `PPE` | Hard hat, safety glasses/face shield, FR clothing, arc-flash suit, respirator, hearing/hand protection. | Eye/face struck by debris, chemical splash without goggles, welding without shield, hot work without FR gear. |
| `Inspection/supervision` | Pre-task JSA/inspection, equipment maintenance, machine guarding, housekeeping, competent-person oversight. | Defective scaffold plank, missing machine guard on saw/conveyor, housekeeping trip hazards, lack of competent person. |
| `None stated` | Narrative does not mention or clearly imply a missing/failed safety control. | Insufficient detail in abstract (e.g., *"Employee suffered back strain while lifting box."*). |

---

## Worked Annotation Examples

1. **Narrative:** *"At 10:15 a.m., a carpenter was stripping wooden shuttering from a second-floor bridge pier cap 22 feet above grade. He was wearing a harness but was not tied off when a form panel gave way, causing him to fall to the concrete deck."*
   - `cause`: `Fall from height`
   - `activity`: `Shuttering/formwork`
   - `equipment_involved`: `formwork`
   - `missing_control`: `Fall protection/harness`
   - `evidence_span`: `"wearing a harness but was not tied off when a form panel gave way, causing him to fall"`

2. **Narrative:** *"A laborer was inside an 8-foot deep trench installing PVC sewer pipe without a trench box or sloping when the east wall caved in and trapped him to the waist."*
   - `cause`: `Trench/cave-in`
   - `activity`: `Excavation`
   - `equipment_involved`: `trench wall`
   - `missing_control`: `Trench shoring`
   - `evidence_span`: `"8-foot deep trench installing PVC sewer pipe without a trench box or sloping when the east wall caved in"`

3. **Narrative:** *"An electrician reached into an energized 480V distribution panel to tighten a loose lug without locking out the main breaker, triggering an arc flash that burned his hands and face."*
   - `cause`: `Electrocution`
   - `activity`: `Electrical work`
   - `equipment_involved`: `electrical panel`
   - `missing_control`: `LOTO/de-energization`
   - `evidence_span`: `"energized 480V distribution panel to tighten a loose lug without locking out the main breaker"`

4. **Narrative:** *"While a mobile crane was hoisting a bundle of decking over the south bay, a worn nylon sling snapped and the load fell, striking an ironworker standing directly beneath the hoist path."*
   - `cause`: `Struck by object`
   - `activity`: `Lifting/rigging`
   - `equipment_involved`: `mobile crane`
   - `missing_control`: `Crane exclusion zone`
   - `evidence_span`: `"worn nylon sling snapped and the load fell, striking an ironworker standing directly beneath"`
