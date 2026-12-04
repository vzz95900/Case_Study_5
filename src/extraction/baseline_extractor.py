"""Simple Baseline Extractor: TF-IDF + Logistic Regression (closed-set) + regex/keyword rules."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_utils import assert_no_test_leakage, load_test_ids
from src.schemas import (
    ACTIVITY_LABELS,
    CAUSE_LABELS,
    MISSING_CONTROL_LABELS,
    normalize_equipment,
)

# Keyword/regex patterns derived strictly from docs/LABELING_GUIDE.md (never from test coded fields)
EQUIPMENT_PATTERNS: list[tuple[str, str]] = [
    (r"\b(?:extension ladder)\b", "extension ladder"),
    (r"\b(?:step ladder|stepladder|a-frame ladder)\b", "step ladder"),
    (r"\b(?:ladder)\b", "ladder"),
    (r"\b(?:scaffold|scaffolding|tubular welded|swing stage)\b", "scaffold"),
    (r"\b(?:scissor lift)\b", "scissor lift"),
    (r"\b(?:aerial lift|boom lift|manlift|man lift)\b", "aerial lift"),
    (r"\b(?:skylight)\b", "skylight"),
    (r"\b(?:floor opening|floor hole|roof opening)\b", "floor opening"),
    (r"\b(?:roof edge|roof deck|roofing|shingles)\b", "roof edge"),
    (r"\b(?:mobile crane|boom truck crane|crawler crane)\b", "mobile crane"),
    (r"\b(?:tower crane)\b", "tower crane"),
    (r"\b(?:crane|hoist)\b", "crane"),
    (r"\b(?:excavator|trackhoe)\b", "excavator"),
    (r"\b(?:backhoe)\b", "backhoe"),
    (r"\b(?:forklift|telehandler|powered industrial truck)\b", "forklift"),
    (r"\b(?:dump truck|haul truck|flatbed)\b", "dump truck"),
    (r"\b(?:bulldozer|grader)\b", "bulldozer"),
    (r"\b(?:skid steer|bobcat)\b", "skid steer"),
    (r"\b(?:concrete pump|pump truck|pump hose)\b", "concrete pump"),
    (r"\b(?:formwork|shuttering|form panel|falsework)\b", "formwork"),
    (r"\b(?:rebar|reinforcing steel|bending machine)\b", "rebar"),
    (r"\b(?:steel beam|girder|truss|joist)\b", "steel beam"),
    (r"\b(?:trench box|trench shield|shoring box)\b", "trench box"),
    (r"\b(?:trench wall|trench|excavation wall|ditch)\b", "trench wall"),
    (r"\b(?:overhead power line|power line|powerline|13\.8 kv|high voltage)\b", "overhead power line"),
    (r"\b(?:electrical panel|distribution panel|breaker panel|switchgear)\b", "electrical panel"),
    (r"\b(?:circular saw|skill saw|miter saw)\b", "circular saw"),
    (r"\b(?:nail gun|pneumatic nailer)\b", "nail gun"),
    (r"\b(?:angle grinder|grinder)\b", "angle grinder"),
    (r"\b(?:welding torch|oxy-acetylene|welder|torch)\b", "welding torch"),
    (r"\b(?:air compressor|compressor)\b", "air compressor"),
]

CAUSE_RULES: list[tuple[str, str]] = [
    (r"\b(?:trench|cave[- ]?in|sloughed|soil collapse|excavation.*collapsed|buried.*soil)\b", "Trench/cave-in"),
    (r"\b(?:electrocut|electrocution|arc flash|live wire|power line|energized.*busbar|480v|high voltage|shock)\b", "Electrocution"),
    (r"\b(?:fell|fall from|falling \d+|stepped backward|dropped \d+ ft|through.*skylight|off the.*scaffold|off.*ladder|kicked out)\b", "Fall from height"),
    (r"\b(?:caught in|caught between|pinned between|pulled into|crushed between|jammed|entangled)\b", "Caught in/between"),
    (r"\b(?:struck by|hit by|sling parted|load fell|swinging|backed over|run over|whipped|flying debris)\b", "Struck by object"),
    (r"\b(?:chemical burn|alkali|thermal burn|molten slag|flash burn|asphalt splashed|ignited|inhalation|fumes)\b", "Chemical/burn"),
    (r"\b(?:tripped|slipped|same level|air hoses|uneven ground|oil spilled)\b", "Slip/trip"),
]

ACTIVITY_RULES: list[tuple[str, str]] = [
    (r"\b(?:shuttering|formwork|form panel|stripping.*form|tie rods|falsework)\b", "Shuttering/formwork"),
    (r"\b(?:scaffold|scaffolding|tubular welded|plank section)\b", "Scaffolding"),
    (r"\b(?:trench|excavat|sewer|pvc.*pipe|backhoe|foundation cut|ditch)\b", "Excavation"),
    (r"\b(?:crane|hoist|rigging|sling|outrigger|trusses|boom truck)\b", "Lifting/rigging"),
    (r"\b(?:electric|480v|breaker|feeder cable|busbar|conduit|junction box)\b", "Electrical work"),
    (r"\b(?:weld|oxy-acetylene|torch|grinding|slag|cutting structural steel)\b", "Welding/cutting"),
    (r"\b(?:roof|roofer|shingles|skylight|tpo membrane|parapet|eave)\b", "Roofing"),
    (r"\b(?:concrete|slab pour|ready-mix|concrete pump|rebar|screed|trowel)\b", "Concreting"),
]

CONTROL_RULES: list[tuple[str, str]] = [
    (r"\b(?:harness|lanyard|tie off|tying off|unhooked|fall arrest|lifeline)\b", "Fall protection/harness"),
    (r"\b(?:guardrail|midrail|toeboard|edge protection|skylight screen|uncovered|unsecured.*ladder|three-point)\b", "Guardrails/edge protection"),
    (r"\b(?:lockout|tagout|loto|de-energiz|zero energy|line clearance|minimum clearance|energized)\b", "LOTO/de-energization"),
    (r"\b(?:trench box|shoring|sloping|benching|unshored|unsupported)\b", "Trench shoring"),
    (r"\b(?:exclusion zone|barricad|spotter|ground guide|tag line|backup alarm|hoist area)\b", "Crane exclusion zone"),
    (r"\b(?:flame-resistant|face shield|goggles|ppe|waterproof boots|welding curtains)\b", "PPE"),
    (r"\b(?:inspection|unguarded.*machine|housekeeping|obstruction check|defective|improperly latched)\b", "Inspection/supervision"),
]


def extract_equipment_regex(narrative: str) -> str:
    """Extract normalized equipment phrase via regex rules."""
    text = (narrative or "").lower()
    for pattern, label in EQUIPMENT_PATTERNS:
        if re.search(pattern, text):
            return label
    return "none / not specified"


def _match_first_rule(text: str, rules: list[tuple[str, str]], default: str) -> str:
    low = (text or "").lower()
    for pattern, label in rules:
        if re.search(pattern, low):
            return label
    return default


def weak_label_narrative(narrative: str) -> dict[str, str]:
    """Derive narrative-only weak training labels (strictly never inspects coded fields)."""
    return {
        "cause": _match_first_rule(narrative, CAUSE_RULES, "Other"),
        "activity": _match_first_rule(narrative, ACTIVITY_RULES, "Other"),
        "equipment_involved": extract_equipment_regex(narrative),
        "missing_control": _match_first_rule(narrative, CONTROL_RULES, "None stated"),
    }


def extract_evidence_span_rule(narrative: str) -> str:
    """Select the single sentence with the highest safety-keyword density."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", narrative or "") if s.strip()]
    if not sentences:
        return (narrative or "")[:120]
    keywords = re.compile(
        r"\b(?:fell|struck|collapse|caved|electrocut|burn|caught|pinned|tripped|slipped|"
        r"without|no |unshored|unguarded|energized|harness|guardrail|spotter|loto|ppe)\b",
        re.IGNORECASE,
    )
    best = max(sentences, key=lambda s: (len(keywords.findall(s)), -abs(len(s) - 110)))
    return best[:350]


class BaselineExtractor:
    """TF-IDF + Logistic Regression for closed-set fields + regex rules for equipment/controls."""

    def __init__(self) -> None:
        self.models: dict[str, Pipeline] = {}
        self.fallback_classes: dict[str, str] = {}

    def _build_pipeline(self) -> Pipeline:
        return Pipeline(
            [
                (
                    "tfidf",
                    TfidfVectorizer(
                        ngram_range=(1, 2),
                        max_features=8000,
                        min_df=2,
                        sublinear_tf=True,
                    ),
                ),
                (
                    "clf",
                    LogisticRegression(
                        max_iter=1000,
                        class_weight="balanced",
                        C=2.0,
                        random_state=42,
                    ),
                ),
            ]
        )

    def fit(
        self,
        train_df: pd.DataFrame,
        test_ids: list[str] | None = None,
    ) -> "BaselineExtractor":
        """Fit TF-IDF + Logistic Regression models strictly on non-test training narratives."""
        if test_ids:
            assert_no_test_leakage(
                train_df["record_id"].tolist(),
                test_ids,
                context="BaselineExtractor.fit",
            )

        texts = train_df["narrative"].fillna("").astype(str).tolist()

        # Use provided human/silver labels if available in train_df; else weak narrative rules
        targets: dict[str, list[str]] = {
            "cause": [],
            "activity": [],
            "missing_control": [],
        }
        has_all_cols = all(c in train_df.columns for c in ("cause", "activity", "missing_control"))

        for idx, text in enumerate(texts):
            if has_all_cols:
                c = str(train_df.iloc[idx]["cause"])
                a = str(train_df.iloc[idx]["activity"])
                m = str(train_df.iloc[idx]["missing_control"])
                targets["cause"].append(c if c in CAUSE_LABELS else "Other")
                targets["activity"].append(a if a in ACTIVITY_LABELS else "Other")
                targets["missing_control"].append(
                    m if m in MISSING_CONTROL_LABELS else "None stated"
                )
            else:
                weak = weak_label_narrative(text)
                targets["cause"].append(weak["cause"])
                targets["activity"].append(weak["activity"])
                targets["missing_control"].append(weak["missing_control"])

        for field, y in targets.items():
            unique_classes = sorted(set(y))
            if len(unique_classes) < 2:
                self.fallback_classes[field] = unique_classes[0] if unique_classes else "Other"
                continue
            pipe = self._build_pipeline()
            pipe.fit(texts, y)
            self.models[field] = pipe

        return self

    def predict_df(self, df: pd.DataFrame) -> pd.DataFrame:
        """Predict structured fields for a DataFrame containing record_id and narrative."""
        texts = df["narrative"].fillna("").astype(str).tolist()
        preds: dict[str, list[str]] = {}

        for field in ("cause", "activity", "missing_control"):
            if field in self.models:
                raw_preds = self.models[field].predict(texts).tolist()
                # Apply regex safeguard when classifier confidence is low
                probs = self.models[field].predict_proba(texts).max(axis=1)
                refined: list[str] = []
                rules = (
                    CAUSE_RULES
                    if field == "cause"
                    else ACTIVITY_RULES
                    if field == "activity"
                    else CONTROL_RULES
                )
                for p, prob, txt in zip(raw_preds, probs, texts):
                    if prob < 0.35:
                        refined.append(_match_first_rule(txt, rules, p))
                    else:
                        refined.append(p)
                preds[field] = refined
            else:
                default = self.fallback_classes.get(field, "Other")
                preds[field] = [default] * len(texts)

        equipment = [normalize_equipment(extract_equipment_regex(t)) for t in texts]
        evidence = [extract_evidence_span_rule(t) for t in texts]

        return pd.DataFrame(
            {
                "record_id": df["record_id"].astype(str).str.strip().tolist(),
                "narrative": texts,
                "cause": preds["cause"],
                "activity": preds["activity"],
                "equipment_involved": equipment,
                "missing_control": preds["missing_control"],
                "evidence_span": evidence,
                "extractor_model": ["tfidf_logreg_rules_baseline"] * len(texts),
            }
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @classmethod
    def load(cls, path: Path) -> "BaselineExtractor":
        return joblib.load(path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train TF-IDF + Logistic Regression baseline on non-test corpus and predict on test narratives."
    )
    parser.add_argument(
        "--train-csv",
        type=Path,
        default=ROOT / "data" / "osha_train_corpus.csv",
    )
    parser.add_argument(
        "--test-ids",
        type=Path,
        default=ROOT / "data" / "test_ids.csv",
    )
    parser.add_argument(
        "--predict-csv",
        type=Path,
        default=ROOT / "data" / "osha_test_blind.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "extracted_baseline.csv",
    )
    parser.add_argument(
        "--enrich-train-output",
        type=Path,
        default=ROOT / "data" / "osha_train_enriched.csv",
        help="Also save baseline-structured predictions for the training corpus (for RAG & severity analysis).",
    )
    parser.add_argument(
        "--model-out",
        type=Path,
        default=ROOT / "outputs" / "baseline_extractor.joblib",
    )
    args = parser.parse_args()

    train_df = pd.read_csv(args.train_csv)
    test_ids = load_test_ids(args.test_ids)

    extractor = BaselineExtractor().fit(train_df, test_ids=test_ids)
    extractor.save(args.model_out)

    pred_df = pd.read_csv(args.predict_csv)
    out_df = extractor.predict_df(pred_df)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(args.output, index=False)
    print(f"[baseline_extractor] Predicted {len(out_df)} test records -> {args.output}")

    if args.enrich_train_output:
        train_enriched = extractor.predict_df(train_df)
        args.enrich_train_output.parent.mkdir(parents=True, exist_ok=True)
        train_enriched.to_csv(args.enrich_train_output, index=False)
        print(
            f"[baseline_extractor] Enriched {len(train_enriched)} training records -> {args.enrich_train_output}"
        )


if __name__ == "__main__":
    main()
