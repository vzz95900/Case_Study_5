"""Prepare OSHA 2015-2017 dataset, deterministic 150-record test split, and optional sample data."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_utils import (
    load_osha_csv,
    load_test_ids,
    normalize_osha_columns,
    save_test_ids,
    split_train_test,
    strip_coded_fields,
)

# Realistic templates mirroring OSHA 2015-2017 construction abstract style
_SCENARIOS = [
    {
        "cause": "Fall from height",
        "activity": "Shuttering/formwork",
        "equipment": "formwork",
        "control": "Fall protection/harness",
        "degree": ["Fatal", "Hospitalized injury", "Hospitalized injury"],
        "body": "Multiple body parts",
        "nature": "Fracture",
        "end_use": ["Highway, street, bridge", "Commercial building"],
        "templates": [
            "Employee was stripping wooden {equip} panels on a bridge pier cap at {h} ft height without tying off his harness. A panel shifted and the worker fell onto the concrete footing below.",
            "Carpenter was erecting vertical concrete {equip} at the {f}th floor deck. Although wearing a body harness, he unhooked his lanyard to reposition and fell {h} ft to the slab.",
            "Worker climbed exterior wall {equip} braces to adjust tie rods {h} ft above grade with no personal fall arrest system attached and fell onto rebar.",
        ],
    },
    {
        "cause": "Fall from height",
        "activity": "Scaffolding",
        "equipment": "scaffold",
        "control": "Guardrails/edge protection",
        "degree": ["Hospitalized injury", "Hospitalized injury", "Fatal"],
        "body": "Head",
        "nature": "Concussion / Fracture",
        "end_use": ["Commercial building", "Multi-family dwelling"],
        "templates": [
            "Mason was laying block from a three-tier tubular welded {equip} {h} ft high where top rails and midrails had been removed to pass materials. He stepped backward off the unguarded platform.",
            "Plasterer was working on a rolling {equip} {h} ft above the lobby floor without guardrails or locked casters; the unit rolled and he fell to the concrete.",
            "Worker fell {h} ft from an incomplete {equip} plank section that lacked perimeter edge protection and toeboards while carrying stucco buckets.",
        ],
    },
    {
        "cause": "Fall from height",
        "activity": "Roofing",
        "equipment": "skylight",
        "control": "Guardrails/edge protection",
        "degree": ["Fatal", "Fatal", "Hospitalized injury"],
        "body": "Multiple body parts",
        "nature": "Internal injuries",
        "end_use": ["Industrial building", "Commercial building"],
        "templates": [
            "Roofer was sweeping debris on a flat warehouse roof and stepped backwards through an unguarded acrylic {equip}, falling {h} ft onto the concrete warehouse floor.",
            "Crew member installing TPO membrane near an uncovered roof {equip} lost balance and fell {h} ft to the interior mezzanine without skylight screens or guardrails.",
            "Worker tearing off old roof decking fell {h} ft through a fragile corrugated {equip} panel that lacked covers or perimeter warning lines.",
        ],
    },
    {
        "cause": "Fall from height",
        "activity": "Roofing",
        "equipment": "extension ladder",
        "control": "Guardrails/edge protection",
        "degree": ["Hospitalized injury", "Hospitalized injury", "Nonhospitalized injury"],
        "body": "Lower extremities",
        "nature": "Fracture",
        "end_use": ["Single family or duplex dwelling", "Commercial building"],
        "templates": [
            "Roofer climbed an unsecured aluminum {equip} that was not tied off at the eave; the base kicked out on wet pavement and he fell {h} ft.",
            "Technician descending a {equip} carrying a bundle of shingles instead of maintaining three-point contact slipped and fell {h} ft onto the driveway.",
        ],
    },
    {
        "cause": "Struck by object",
        "activity": "Lifting/rigging",
        "equipment": "mobile crane",
        "control": "Crane exclusion zone",
        "degree": ["Fatal", "Hospitalized injury", "Hospitalized injury"],
        "body": "Chest / Torso",
        "nature": "Crushing",
        "end_use": ["Commercial building", "Highway, street, bridge"],
        "templates": [
            "While a {equip} was hoisting a bundle of steel decking, a synthetic sling parted and the load fell, striking a laborer standing inside the unbarricaded hoist area.",
            "Ironworker was struck in the chest by a swinging precast panel suspended from a {equip} because no tag line or crane exclusion zone barricades were established.",
            "A {equip} outrigger sank into soft soil during a pick, causing the boom to swing unexpectedly and strike a rigger working without a spotter.",
        ],
    },
    {
        "cause": "Struck by object",
        "activity": "Concreting",
        "equipment": "concrete pump",
        "control": "Inspection/supervision",
        "degree": ["Hospitalized injury", "Nonhospitalized injury", "Hospitalized injury"],
        "body": "Head",
        "nature": "Laceration / Fracture",
        "end_use": ["Commercial building", "Highway, street, bridge"],
        "templates": [
            "During a slab pour, a clogged {equip} hose whipped violently after pressure built up at an improperly latched coupling, striking the hose operator in the face.",
            "Finisher was struck on the shoulder by a falling clamp from an overhead {equip} boom pipe that had not undergone pre-pour inspection.",
        ],
    },
    {
        "cause": "Struck by object",
        "activity": "Other",
        "equipment": "dump truck",
        "control": "Crane exclusion zone",
        "degree": ["Fatal", "Hospitalized injury"],
        "body": "Multiple body parts",
        "nature": "Crushing",
        "end_use": ["Highway, street, bridge", "Commercial building"],
        "templates": [
            "Grade checker was struck and run over by a reversing {equip} in a paving lane where no spotter was assigned and the backup alarm was inoperable.",
            "Laborer picking up cones behind a {equip} was hit as the driver backed toward the paver without ground guide visibility.",
        ],
    },
    {
        "cause": "Trench/cave-in",
        "activity": "Excavation",
        "equipment": "trench wall",
        "control": "Trench shoring",
        "degree": ["Fatal", "Fatal", "Hospitalized injury"],
        "body": "Chest / Torso",
        "nature": "Asphyxiation / Crushing",
        "end_use": ["Sewer/water utility", "Highway, street, bridge"],
        "templates": [
            "Pipe layer was inside an {h}-ft deep vertical-walled utility ditch laying PVC sewer line when the saturated {equip} collapsed without a trench box or sloping.",
            "Two workers entered an unshored {h}-ft foundation cut after overnight rain; the unsupported {equip} sloughed off and buried one worker to the chest.",
            "Operator exited the backhoe to check grade in an {h}-ft deep excavation with no hydraulic shoring or benching; the west {equip} caved in.",
        ],
    },
    {
        "cause": "Electrocution",
        "activity": "Electrical work",
        "equipment": "electrical panel",
        "control": "LOTO/de-energization",
        "degree": ["Fatal", "Hospitalized injury", "Hospitalized injury"],
        "body": "Upper extremities",
        "nature": "Electrical burn / Electrocution",
        "end_use": ["Commercial building", "Industrial building"],
        "templates": [
            "Electrician reached into an energized 480V {equip} to terminate a feeder cable without applying lockout/tagout or verifying zero energy, causing an arc flash and shock.",
            "Apprentice was stripping conductors inside a live {equip} that had not been de-energized or locked out and contacted an exposed busbar.",
        ],
    },
    {
        "cause": "Electrocution",
        "activity": "Lifting/rigging",
        "equipment": "overhead power line",
        "control": "LOTO/de-energization",
        "degree": ["Fatal", "Fatal", "Hospitalized injury"],
        "body": "Multiple body parts",
        "nature": "Electrocution",
        "end_use": ["Highway, street, bridge", "Single family or duplex dwelling"],
        "templates": [
            "Boom truck crane operator swung steel trusses into a 13.8 kV {equip} without maintaining minimum clearance or requesting utility line de-energization; the ground rigger was electrocuted.",
            "Excavator bucket lifting trench plates contacted an energized {equip} above the roadway because no spotter or line clearance barrier was used.",
        ],
    },
    {
        "cause": "Caught in/between",
        "activity": "Other",
        "equipment": "scissor lift",
        "control": "Inspection/supervision",
        "degree": ["Fatal", "Hospitalized injury"],
        "body": "Neck / Head",
        "nature": "Crushing",
        "end_use": ["Commercial building", "Industrial building"],
        "templates": [
            "Glazier elevated a {equip} between ceiling joists and was pinned between the upper guardrail and a steel beam while looking down at the controls.",
            "Worker operating an elevated {equip} without a pre-shift overhead obstruction check became caught between the lift rail and an HVAC duct.",
        ],
    },
    {
        "cause": "Caught in/between",
        "activity": "Concreting",
        "equipment": "rebar",
        "control": "Inspection/supervision",
        "degree": ["Hospitalized injury", "Amputation", "Hospitalized injury"],
        "body": "Hands / Fingers",
        "nature": "Amputation / Crushing",
        "end_use": ["Commercial building", "Multi-family dwelling"],
        "templates": [
            "Ironworker's gloved hand was pulled into an unguarded motorized {equip} bending machine when he reached to clear a jammed bar.",
            "Worker guiding pre-tied {equip} cages had his fingers crushed between the steel mat and formwork edge during placement.",
        ],
    },
    {
        "cause": "Chemical/burn",
        "activity": "Welding/cutting",
        "equipment": "welding torch",
        "control": "PPE",
        "degree": ["Hospitalized injury", "Nonhospitalized injury"],
        "body": "Eyes / Face",
        "nature": "Thermal burn",
        "end_use": ["Industrial building", "Commercial building"],
        "templates": [
            "Pipefitter cutting structural steel with an oxy-acetylene {equip} suffered severe facial and arm burns when molten slag ignited his shirt; he was not wearing flame-resistant clothing or a face shield.",
            "Welder grinding a galvanized bracket with an {equip} nearby suffered flash burns and eye injury after working without safety goggles and welding curtains.",
        ],
    },
    {
        "cause": "Chemical/burn",
        "activity": "Concreting",
        "equipment": "concrete pump",
        "control": "PPE",
        "degree": ["Hospitalized injury", "Nonhospitalized injury"],
        "body": "Lower extremities",
        "nature": "Chemical burn",
        "end_use": ["Commercial building", "Single family or duplex dwelling"],
        "templates": [
            "Concrete laborer kneeling in wet ready-mix discharged from a {equip} for four hours suffered third-degree alkali chemical burns to both knees because he wore denim jeans instead of waterproof boots and knee PPE.",
        ],
    },
    {
        "cause": "Slip/trip",
        "activity": "Shuttering/formwork",
        "equipment": "formwork",
        "control": "Inspection/supervision",
        "degree": ["Nonhospitalized injury", "Hospitalized injury"],
        "body": "Lower extremities",
        "nature": "Sprain / Fracture",
        "end_use": ["Commercial building", "Multi-family dwelling"],
        "templates": [
            "Carpenter carrying {equip} ply sheets tripped on loose snap-ties and coiled air hoses left across the walkway due to poor housekeeping, fracturing his ankle.",
            "Helper slipped on form-release oil spilled beside stacked {equip} panels on the ground slab and dislocated his shoulder.",
        ],
    },
    {
        "cause": "Other",
        "activity": "Other",
        "equipment": "none / not specified",
        "control": "None stated",
        "degree": ["Hospitalized injury", "Nonhospitalized injury"],
        "body": "Whole body",
        "nature": "Heat exhaustion / Strain",
        "end_use": ["Highway, street, bridge", "Single family or duplex dwelling"],
        "templates": [
            "Laborer performing general site cleanup in 102 degree F ambient heat collapsed from heat exhaustion and was hospitalized overnight for IV fluids.",
            "Worker suffered acute lower back strain while manually lifting heavy material bundles from a flatbed trailer; no additional details were reported.",
        ],
    },
]


def generate_sample_osha_dataset(n_records: int = 600, seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate a realistic 600-record OSHA 2015-2017 schema dataset + ground-truth narrative labels."""
    rng = random.Random(seed)
    rows: list[dict] = []
    narrative_labels: list[dict] = []

    for idx in range(n_records):
        scen = _SCENARIOS[idx % len(_SCENARIOS)]
        # Add realistic stochastic variety across heights, floors, dates, and phrasing
        h = rng.choice([6, 8, 10, 12, 14, 18, 22, 26, 30])
        f = rng.choice([2, 3, 4, 5, 6])
        tmpl = rng.choice(scen["templates"])
        narrative = tmpl.format(equip=scen["equipment"], h=h, f=f)

        # Occasionally append realistic OSHA contextual details
        if rng.random() < 0.35:
            narrative += rng.choice(
                [
                    " Emergency medical services transported the employee to a regional hospital.",
                    " No prior job hazard analysis was documented for the shift.",
                    " Coworkers called 911 immediately after the incident.",
                    " OSHA opened an inspection later that afternoon.",
                ]
            )

        record_id = f"201{rng.choice([5, 6, 7])}{10000 + idx}"
        year = record_id[:4]
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)

        rows.append(
            {
                "Summary Nr": record_id,
                "Event Date": f"{year}-{month:02d}-{day:02d}",
                "Abstract Text": narrative,
                "Event Description": f"Construction incident during {scen['activity'].lower()}",
                "Degree of Injury": rng.choice(scen["degree"]),
                "Part of Body": scen["body"],
                "Nature of Injury": scen["nature"],
                "Construction End Use": rng.choice(scen["end_use"]),
                "Building Stories": rng.randint(1, 10),
                "Event Type": scen["cause"],
            }
        )

        # Store underlying narrative-level labels ONLY for sample bootstrap convenience
        evidence = narrative.split(".")[0].strip()
        narrative_labels.append(
            {
                "record_id": record_id,
                "narrative": narrative,
                "cause": scen["cause"],
                "activity": scen["activity"],
                "equipment_involved": scen["equipment"],
                "missing_control": scen["control"],
                "evidence_span": evidence,
            }
        )

    raw_df = pd.DataFrame(rows)
    gt_df = pd.DataFrame(narrative_labels)
    return raw_df, gt_df


def create_demo_iaa_split(
    labeled_150: pd.DataFrame,
    seed: int = 42,
) -> pd.DataFrame:
    """Create a realistic 50-record second-annotator file (~88-94% realistic agreement)."""
    rng = random.Random(seed + 99)
    sample_50 = labeled_150.sample(n=min(50, len(labeled_150)), random_state=seed).copy()

    cause_confusions = {
        "Fall from height": "Slip/trip",
        "Slip/trip": "Fall from height",
        "Struck by object": "Caught in/between",
        "Caught in/between": "Struck by object",
        "Trench/cave-in": "Caught in/between",
    }
    control_confusions = {
        "Fall protection/harness": "Guardrails/edge protection",
        "Guardrails/edge protection": "Inspection/supervision",
        "Inspection/supervision": "None stated",
        "Crane exclusion zone": "Inspection/supervision",
    }

    for idx in sample_50.index:
        # Simulate natural boundary-case disagreements on ~8% of records
        if rng.random() < 0.08:
            c = sample_50.at[idx, "cause"]
            sample_50.at[idx, "cause"] = cause_confusions.get(c, c)
        if rng.random() < 0.10:
            mc = sample_50.at[idx, "missing_control"]
            sample_50.at[idx, "missing_control"] = control_confusions.get(mc, mc)
        if rng.random() < 0.06:
            sample_50.at[idx, "activity"] = "Other"

    return sample_50.reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare OSHA dataset and deterministic 150-record held-out test split."
    )
    parser.add_argument(
        "--csv-path",
        type=str,
        default="",
        help="Path to Kaggle OSHA 2015-2017 CSV. If omitted and data/osha_raw.csv is absent, generates a realistic 600-record sample dataset.",
    )
    parser.add_argument(
        "--test-ids-path",
        type=str,
        default="",
        help="Optional CSV containing 150 held-out test IDs. If omitted, creates deterministic data/test_ids.csv.",
    )
    parser.add_argument(
        "--test-size",
        type=int,
        default=150,
        help="Number of held-out test records (default: 150).",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed for deterministic split.")
    parser.add_argument(
        "--bootstrap-demo-labels",
        action="store_true",
        help="When using the generated sample dataset, also create starter data/labeled_150.csv and data/labeled_50_annotator2.csv.",
    )
    args = parser.parse_args()

    data_dir = ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    using_sample = False
    sample_gt_df: pd.DataFrame | None = None

    if args.csv_path:
        df = load_osha_csv(args.csv_path)
    elif (data_dir / "osha_raw.csv").exists():
        df = load_osha_csv(data_dir / "osha_raw.csv")
    else:
        using_sample = True
        raw_sample, sample_gt_df = generate_sample_osha_dataset(n_records=600, seed=args.seed)
        raw_sample_path = data_dir / "osha_sample.csv"
        raw_sample.to_csv(raw_sample_path, index=False)
        df = normalize_osha_columns(raw_sample)
        print(
            f"[prepare_data] No Kaggle CSV supplied. Generated 600-record OSHA-schema sample at {raw_sample_path}"
        )

    # Save full normalized dataset (includes coded fields for post-hoc eval & Task 3 ONLY)
    clean_path = data_dir / "osha_clean.csv"
    df.to_csv(clean_path, index=False)

    # Determine held-out 150 test IDs
    test_ids_out = data_dir / "test_ids.csv"
    if args.test_ids_path:
        test_ids = load_test_ids(args.test_ids_path)
        save_test_ids(test_ids, test_ids_out)
        print(f"[prepare_data] Loaded {len(test_ids)} provided test IDs -> {test_ids_out}")
    else:
        n_test = min(args.test_size, len(df))
        sampled = df.sample(n=n_test, random_state=args.seed)
        test_ids = sampled["record_id"].tolist()
        save_test_ids(test_ids, test_ids_out)
        print(
            f"[prepare_data] Created deterministic {len(test_ids)}-record placeholder split (seed={args.seed}) -> {test_ids_out}"
        )

    train_df, test_df = split_train_test(df, test_ids)

    # Save strictly isolated corpus (coded fields stripped, test IDs excluded)
    train_corpus_path = data_dir / "osha_train_corpus.csv"
    strip_coded_fields(train_df).to_csv(train_corpus_path, index=False)

    # Save blind test narratives (NO coded fields!) for annotation
    test_blind_path = data_dir / "osha_test_blind.csv"
    strip_coded_fields(test_df).to_csv(test_blind_path, index=False)

    print(
        f"[prepare_data] Split complete: {len(train_df)} train/corpus records -> {train_corpus_path}; "
        f"{len(test_df)} blind test records -> {test_blind_path}"
    )

    if using_sample and args.bootstrap_demo_labels and sample_gt_df is not None:
        test_id_set = set(test_ids)
        labeled_150 = sample_gt_df[sample_gt_df["record_id"].isin(test_id_set)].copy()
        # Preserve exact test_ids order
        order_map = {rid: i for i, rid in enumerate(test_ids)}
        labeled_150["_ord"] = labeled_150["record_id"].map(order_map)
        labeled_150 = labeled_150.sort_values("_ord").drop(columns=["_ord"]).reset_index(drop=True)
        labeled_150_path = data_dir / "labeled_150.csv"
        labeled_150.to_csv(labeled_150_path, index=False)

        labeled_50 = create_demo_iaa_split(labeled_150, seed=args.seed)
        labeled_50_path = data_dir / "labeled_50_annotator2.csv"
        labeled_50.to_csv(labeled_50_path, index=False)
        print(
            f"[prepare_data] Bootstrapped demo annotations: {labeled_150_path} ({len(labeled_150)}) "
            f"& {labeled_50_path} ({len(labeled_50)})"
        )


if __name__ == "__main__":
    main()
