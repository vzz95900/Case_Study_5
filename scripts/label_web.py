"""Fast 1-click local browser annotation app for OSHA blind test narratives.

Strictly reads ONLY record_id and narrative from data/osha_test_blind.csv
(never touches OSHA coded fields). Saves after every click to
data/labeled_150.csv or data/labeled_50_annotator2.csv.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.schemas import (
    ACTIVITY_LABELS,
    CANONICAL_EQUIPMENT,
    CAUSE_LABELS,
    MISSING_CONTROL_LABELS,
    normalize_equipment,
)

BLIND_CSV = ROOT / "data" / "osha_test_blind.csv"
LABELED_150_CSV = ROOT / "data" / "labeled_150.csv"
LABELED_50_CSV = ROOT / "data" / "labeled_50_annotator2.csv"
LABEL_COLUMNS = [
    "record_id",
    "narrative",
    "cause",
    "activity",
    "equipment_involved",
    "missing_control",
    "evidence_span",
]

app = FastAPI(title="OSHA Blind Annotation Studio", version="1.0.0")


def _split_sentences(narrative: str) -> list[str]:
    # Protect common abbreviations like a.m., p.m., approx., in., ft. before splitting
    protected = re.sub(r"\b(a\.m\.|p\.m\.|approx\.|in\.|ft\.|no\.|st\.|mr\.|ms\.)", lambda m: m.group(0).replace(".", "<DOT>"), narrative or "", flags=re.IGNORECASE)
    parts = [p.replace("<DOT>", ".").strip() for p in re.split(r"(?<=[.!?])\s+", protected) if p.strip()]
    return parts if parts else [narrative[:200].strip()]


def _load_source(mode: Literal["a1", "a2"]) -> tuple[pd.DataFrame, Path]:
    if not BLIND_CSV.exists():
        raise FileNotFoundError(f"Blind test CSV not found at {BLIND_CSV}")
    df = pd.read_csv(BLIND_CSV)[["record_id", "narrative"]].copy()
    df["record_id"] = df["record_id"].astype(str).str.strip()
    if mode == "a2":
        df = df.sample(n=min(50, len(df)), random_state=42).reset_index(drop=True)
        return df, LABELED_50_CSV
    return df, LABELED_150_CSV


def _load_existing(out_path: Path) -> dict[str, dict]:
    if not out_path.exists():
        return {}
    df = pd.read_csv(out_path)
    df["record_id"] = df["record_id"].astype(str).str.strip()
    return {str(r["record_id"]): r for r in df.to_dict(orient="records")}


class SaveLabelRequest(BaseModel):
    mode: Literal["a1", "a2"] = "a1"
    record_id: str
    cause: str
    activity: str
    equipment_involved: str = ""
    missing_control: str
    evidence_span: str


@app.get("/api/state")
def get_state(mode: Literal["a1", "a2"] = "a1", index: int | None = None) -> dict:
    src_df, out_path = _load_source(mode)
    existing = _load_existing(out_path)
    total = len(src_df)
    done_count = sum(1 for rid in src_df["record_id"] if rid in existing)

    if index is None:
        # Jump to first unlabeled record
        target_idx = next(
            (i for i, rid in enumerate(src_df["record_id"]) if rid not in existing),
            0,
        )
    else:
        target_idx = max(0, min(index, total - 1))

    row = src_df.iloc[target_idx]
    rid = str(row["record_id"])
    narrative = str(row["narrative"])
    saved = existing.get(rid)

    return {
        "mode": mode,
        "output_file": str(out_path.relative_to(ROOT)),
        "index": target_idx,
        "total": total,
        "done_count": done_count,
        "record_id": rid,
        "narrative": narrative,
        "sentences": _split_sentences(narrative),
        "saved": saved,
        "options": {
            "cause": list(CAUSE_LABELS),
            "activity": list(ACTIVITY_LABELS),
            "missing_control": list(MISSING_CONTROL_LABELS),
            "equipment": list(CANONICAL_EQUIPMENT),
        },
    }


@app.post("/api/save")
def save_label(req: SaveLabelRequest) -> dict:
    if req.cause not in CAUSE_LABELS:
        raise HTTPException(status_code=400, detail=f"Invalid cause: {req.cause}")
    if req.activity not in ACTIVITY_LABELS:
        raise HTTPException(status_code=400, detail=f"Invalid activity: {req.activity}")
    if req.missing_control not in MISSING_CONTROL_LABELS:
        raise HTTPException(status_code=400, detail=f"Invalid missing_control: {req.missing_control}")

    src_df, out_path = _load_source(req.mode)
    narr_map = dict(zip(src_df["record_id"], src_df["narrative"]))
    rid = req.record_id.strip()
    if rid not in narr_map:
        raise HTTPException(status_code=404, detail=f"Unknown record_id: {rid}")

    existing = _load_existing(out_path)
    existing[rid] = {
        "record_id": rid,
        "narrative": narr_map[rid],
        "cause": req.cause,
        "activity": req.activity,
        "equipment_involved": normalize_equipment(req.equipment_involved),
        "missing_control": req.missing_control,
        "evidence_span": " ".join(req.evidence_span.strip().split()) or narr_map[rid][:120],
    }

    ordered = [existing[r] for r in src_df["record_id"] if r in existing]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(ordered, columns=LABEL_COLUMNS).to_csv(out_path, index=False)
    return {"ok": True, "done_count": len(ordered), "total": len(src_df)}


HTML_UI = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>OSHA 1-Click Blind Annotation Studio</title>
  <style>
    :root {
      --bg: #0f172a; --panel: #1e293b; --card: #111827; --border: #334155;
      --text: #f1f5f9; --muted: #94a3b8; --accent: #f59e0b; --green: #10b981; --blue: #38bdf8;
    }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: Inter, system-ui, sans-serif; background: var(--bg); color: var(--text); }
    .wrap { max-width: 1100px; margin: 0 auto; padding: 18px 20px 50px; }
    .topbar {
      display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
      background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; margin-bottom: 16px;
    }
    .mode-btn {
      background: #0b1220; color: var(--muted); border: 1px solid var(--border);
      padding: 7px 14px; border-radius: 8px; cursor: pointer; font-weight: 600; font-size: 13px;
    }
    .mode-btn.active { background: var(--accent); color: #0f172a; border-color: var(--accent); }
    .progress-wrap { flex: 1; min-width: 220px; }
    .bar-bg { height: 8px; background: #0b1220; border-radius: 999px; overflow: hidden; margin-top: 5px; }
    .bar-fill { height: 100%; background: var(--green); width: 0%; transition: width 0.2s; }
    .narrative-box {
      background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
      padding: 18px; margin-bottom: 16px;
    }
    .narrative-text { font-size: 16px; line-height: 1.6; color: #f8fafc; margin-top: 8px; }
    .grid { display: grid; grid-template-columns: 1fr; gap: 14px; }
    @media (min-width: 860px) { .grid { grid-template-columns: 1fr 1fr; } }
    .section { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 14px; }
    .section h3 { margin: 0 0 10px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--accent); }
    .pills { display: flex; flex-wrap: wrap; gap: 7px; }
    .pill {
      background: var(--card); color: #cbd5e1; border: 1px solid var(--border);
      padding: 7px 12px; border-radius: 8px; cursor: pointer; font-size: 13px; font-weight: 500;
    }
    .pill:hover { border-color: var(--blue); }
    .pill.selected { background: rgba(56,189,248,0.2); color: #7dd3fc; border-color: var(--blue); font-weight: 700; }
    .sent-btn {
      display: block; width: 100%; text-align: left; background: var(--card); color: #cbd5e1;
      border: 1px solid var(--border); padding: 9px 12px; border-radius: 8px; cursor: pointer;
      margin-bottom: 7px; font-size: 13.5px; line-height: 1.45;
    }
    .sent-btn.selected { background: rgba(16,185,129,0.16); color: #a7f3d0; border-color: var(--green); }
    input[type="text"] {
      width: 100%; padding: 9px 12px; border-radius: 8px; border: 1px solid var(--border);
      background: #0b1220; color: var(--text); font-size: 14px; margin-bottom: 9px;
    }
    .actions {
      display: flex; justify-content: space-between; align-items: center; margin-top: 16px; gap: 10px; flex-wrap: wrap;
    }
    .btn { padding: 10px 18px; border-radius: 8px; border: 1px solid var(--border); background: var(--panel); color: var(--text); cursor: pointer; font-weight: 600; }
    .btn-save { background: var(--green); color: #052e16; border: none; padding: 12px 26px; font-size: 15px; font-weight: 700; }
    .btn-save:hover { filter: brightness(1.08); }
    .tag-saved { background: rgba(16,185,129,0.2); color: #34d399; padding: 3px 9px; border-radius: 999px; font-size: 12px; font-weight: 700; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="topbar">
      <div style="display:flex; gap:8px;">
        <button id="btnA1" class="mode-btn active" onclick="switchMode('a1')">Annotator 1 (150)</button>
        <button id="btnA2" class="mode-btn" onclick="switchMode('a2')">Annotator 2 (50 IAA)</button>
      </div>
      <div class="progress-wrap">
        <div style="display:flex; justify-content:space-between; font-size:13px;">
          <span id="progressText">Loading...</span>
          <span id="outFile" style="color:var(--muted);"></span>
        </div>
        <div class="bar-bg"><div id="barFill" class="bar-fill"></div></div>
      </div>
    </div>

    <div class="narrative-box">
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <strong id="recHeader" style="color:var(--accent); font-family:monospace;">Record</strong>
        <span id="savedBadge" class="tag-saved" style="display:none;">ALREADY LABELED</span>
      </div>
      <div id="narrativeText" class="narrative-text"></div>
    </div>

    <div class="grid">
      <div class="section">
        <h3>1. Primary Cause (Required)</h3>
        <div id="causePills" class="pills"></div>
      </div>

      <div class="section">
        <h3>2. Standardized Activity (Required)</h3>
        <div id="activityPills" class="pills"></div>
      </div>

      <div class="section">
        <h3>3. Missing Control (Required)</h3>
        <div id="controlPills" class="pills"></div>
      </div>

      <div class="section">
        <h3>4. Equipment Involved (Click chip or type)</h3>
        <input id="equipInput" type="text" placeholder="e.g., scaffold, skylight, mobile crane (blank = none / not specified)" />
        <div id="equipPills" class="pills" style="max-height:130px; overflow-y:auto;"></div>
      </div>
    </div>

    <div class="section" style="margin-top:14px;">
      <h3>5. Evidence Span (Click sentence or edit below)</h3>
      <div id="sentenceList"></div>
      <input id="evidenceInput" type="text" placeholder="Or paste exact verbatim substring..." />
    </div>

    <div class="actions">
      <div style="display:flex; gap:8px;">
        <button class="btn" onclick="nav(-1)">← Previous</button>
        <button class="btn" onclick="nav(1)">Skip / Next →</button>
        <button class="btn" onclick="jumpNextUnlabeled()">Next Unlabeled ⏭</button>
      </div>
      <button class="btn btn-save" onclick="saveAndNext()">Save & Next (Ctrl+Enter)</button>
    </div>
  </div>

  <script>
    let state = null;
    let mode = "a1";
    let sel = { cause: "", activity: "", missing_control: "", equipment_involved: "", evidence_span: "" };

    async function load(idx = null) {
      const url = idx === null ? `/api/state?mode=${mode}` : `/api/state?mode=${mode}&index=${idx}`;
      const res = await fetch(url);
      state = await res.json();
      render();
    }

    function switchMode(m) {
      mode = m;
      document.getElementById("btnA1").classList.toggle("active", m === "a1");
      document.getElementById("btnA2").classList.toggle("active", m === "a2");
      load(null);
    }

    function renderPills(containerId, items, key) {
      const el = document.getElementById(containerId);
      el.innerHTML = "";
      items.forEach(item => {
        const b = document.createElement("button");
        b.className = "pill" + (sel[key] === item ? " selected" : "");
        b.textContent = item;
        b.onclick = () => {
          sel[key] = item;
          if (key === "equipment_involved") document.getElementById("equipInput").value = item;
          renderPills(containerId, items, key);
        };
        el.appendChild(b);
      });
    }

    function render() {
      document.getElementById("progressText").textContent =
        `${state.done_count} / ${state.total} labeled (viewing #${state.index + 1})`;
      document.getElementById("outFile").textContent = state.output_file;
      document.getElementById("barFill").style.width = `${(100 * state.done_count / Math.max(state.total, 1)).toFixed(1)}%`;
      document.getElementById("recHeader").textContent = `Record ${state.index + 1}/${state.total} · ID: ${state.record_id}`;
      document.getElementById("narrativeText").textContent = state.narrative;
      document.getElementById("savedBadge").style.display = state.saved ? "inline-block" : "none";

      sel = {
        cause: state.saved?.cause || "",
        activity: state.saved?.activity || "",
        missing_control: state.saved?.missing_control || "",
        equipment_involved: state.saved?.equipment_involved || "",
        evidence_span: state.saved?.evidence_span || state.sentences[0] || "",
      };
      document.getElementById("equipInput").value = sel.equipment_involved;
      document.getElementById("evidenceInput").value = sel.evidence_span;

      renderPills("causePills", state.options.cause, "cause");
      renderPills("activityPills", state.options.activity, "activity");
      renderPills("controlPills", state.options.missing_control, "missing_control");
      renderPills("equipPills", state.options.equipment, "equipment_involved");

      const sl = document.getElementById("sentenceList");
      sl.innerHTML = "";
      state.sentences.forEach((s, i) => {
        const btn = document.createElement("button");
        btn.className = "sent-btn" + (sel.evidence_span === s ? " selected" : "");
        btn.textContent = `[${i + 1}] ${s}`;
        btn.onclick = () => {
          sel.evidence_span = s;
          document.getElementById("evidenceInput").value = s;
          Array.from(sl.children).forEach(c => c.classList.remove("selected"));
          btn.classList.add("selected");
        };
        sl.appendChild(btn);
      });
    }

    function nav(delta) {
      load(Math.max(0, Math.min(state.total - 1, state.index + delta)));
    }

    function jumpNextUnlabeled() { load(null); }

    async function saveAndNext() {
      if (!sel.cause || !sel.activity || !sel.missing_control) {
        alert("Please click Cause, Activity, and Missing Control first.");
        return;
      }
      const payload = {
        mode,
        record_id: state.record_id,
        cause: sel.cause,
        activity: sel.activity,
        equipment_involved: document.getElementById("equipInput").value.trim(),
        missing_control: sel.missing_control,
        evidence_span: document.getElementById("evidenceInput").value.trim(),
      };
      const res = await fetch("/api/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json();
        alert("Save error: " + (err.detail || "unknown"));
        return;
      }
      if (state.index + 1 < state.total) {
        load(null);
      } else {
        load(state.index);
      }
    }

    document.addEventListener("keydown", e => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") saveAndNext();
    });

    load(null);
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(content=HTML_UI)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)
