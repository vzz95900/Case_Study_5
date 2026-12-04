"""FastAPI demo app for the Strictly Grounded Pre-Task Safety Warning System."""

from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rag.retriever import (
    DEFAULT_CORPUS_CSV,
    DEFAULT_INDEX_DIR,
    HybridAccidentRetriever,
    build_and_save_index,
)
from src.rag.warning_generator import GroundedWarningGenerator

_STATE: dict[str, Any] = {"retriever": None, "generator": None}


def get_retriever() -> HybridAccidentRetriever:
    if _STATE["retriever"] is None:
        index_dir = Path(os.environ.get("RAG_INDEX_DIR", str(DEFAULT_INDEX_DIR)))
        if (index_dir / "corpus.json").exists():
            _STATE["retriever"] = HybridAccidentRetriever.load(index_dir)
        elif DEFAULT_CORPUS_CSV.exists():
            _STATE["retriever"] = build_and_save_index(
                corpus_csv=DEFAULT_CORPUS_CSV,
                index_dir=index_dir,
            )
        else:
            raise RuntimeError(
                "RAG index not found. Run `python scripts/prepare_data.py` and "
                "`python src/extraction/baseline_extractor.py` first."
            )
    return _STATE["retriever"]


def get_generator() -> GroundedWarningGenerator:
    if _STATE["generator"] is None:
        _STATE["generator"] = GroundedWarningGenerator()
    return _STATE["generator"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        get_retriever()
        get_generator()
    except Exception as exc:
        print(f"[app] Startup lazy-load warning: {exc}")
    yield


app = FastAPI(
    title="OSHA Pre-Task Safety Warning System",
    description="Strictly grounded Hybrid RAG (BM25 + Dense + Cross-Encoder + Local Open-Weight LLM).",
    version="1.0.0",
    lifespan=lifespan,
)


class WarnRequest(BaseModel):
    planned_activity: str = Field(..., min_length=5, max_length=500)
    top_k: int = Field(default=3, ge=1, le=5)


@app.get("/api/health")
def health() -> dict[str, Any]:
    retriever = get_retriever()
    return {
        "status": "ok",
        "indexed_records": len(retriever.records),
        "retriever_backend": retriever.backend_mode,
        "embed_model": retriever.embed_model_name,
        "rerank_model": retriever.rerank_model_name,
    }


@app.post("/api/warn")
def pre_task_warn(req: WarnRequest) -> dict[str, Any]:
    try:
        retriever = get_retriever()
        generator = get_generator()
        hits = retriever.retrieve(req.planned_activity.strip(), top_k=req.top_k)
        gen = generator.generate(req.planned_activity.strip(), hits)
        return {
            "planned_activity": req.planned_activity.strip(),
            "retriever_backend": retriever.backend_mode,
            "retrieved_accidents": [asdict(h) for h in hits],
            "briefing": gen["response"],
            "grounding_audit": gen["grounding_audit"],
            "generation_backend": gen["generation_backend"],
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Site Safety Pre-Task Warning System (OSHA Grounded RAG)</title>
  <style>
    :root {
      --bg: #0f172a;
      --surface: #1e293b;
      --card: #111827;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #f59e0b;
      --accent-dark: #d97706;
      --green: #10b981;
      --red: #ef4444;
      --blue: #38bdf8;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.55;
    }
    .container {
      max-width: 1080px;
      margin: 0 auto;
      padding: 28px 20px 60px;
    }
    header {
      border-bottom: 1px solid var(--border);
      padding-bottom: 18px;
      margin-bottom: 24px;
    }
    .eyebrow {
      color: var(--accent);
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }
    h1 {
      margin: 6px 0 8px;
      font-size: 26px;
      font-weight: 700;
    }
    .subtitle {
      color: var(--muted);
      font-size: 14px;
      margin: 0;
    }
    .query-box {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px;
      margin-bottom: 24px;
    }
    label {
      display: block;
      font-size: 13px;
      font-weight: 600;
      margin-bottom: 8px;
      color: #e2e8f0;
    }
    .input-row {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }
    input[type="text"] {
      flex: 1;
      min-width: 260px;
      padding: 12px 14px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: #0b1220;
      color: var(--text);
      font-size: 15px;
    }
    input[type="text"]:focus {
      outline: 2px solid var(--accent);
      border-color: transparent;
    }
    button.primary {
      background: var(--accent);
      color: #0f172a;
      font-weight: 700;
      border: none;
      border-radius: 8px;
      padding: 12px 22px;
      font-size: 14px;
      cursor: pointer;
      transition: background 0.15s ease;
    }
    button.primary:hover { background: var(--accent-dark); }
    button.primary:disabled { opacity: 0.6; cursor: wait; }
    .chips {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 12px;
    }
    .chip {
      background: #0b1220;
      border: 1px solid var(--border);
      color: var(--muted);
      border-radius: 999px;
      padding: 5px 12px;
      font-size: 12px;
      cursor: pointer;
    }
    .chip:hover {
      color: var(--text);
      border-color: var(--accent);
    }
    .status-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 18px;
      padding: 12px 16px;
      background: var(--surface);
      border-radius: 10px;
      border: 1px solid var(--border);
      font-size: 13px;
    }
    .badge {
      display: inline-block;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 700;
    }
    .badge-pass { background: rgba(16,185,129,0.18); color: #34d399; border: 1px solid #059669; }
    .badge-fail { background: rgba(239,68,68,0.18); color: #f87171; border: 1px solid #dc2626; }
    .badge-tag { background: rgba(56,189,248,0.14); color: #7dd3fc; border: 1px solid #0284c7; }
    .badge-warn { background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid #d97706; }
    .grid {
      display: grid;
      grid-template-columns: 1fr;
      gap: 18px;
    }
    @media (min-width: 860px) {
      .grid { grid-template-columns: 1fr 1fr; }
    }
    .panel {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px;
    }
    .panel h2 {
      margin: 0 0 14px;
      font-size: 17px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 10px;
    }
    .item-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
      margin-bottom: 12px;
    }
    .item-card:last-child { margin-bottom: 0; }
    .item-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
      flex-wrap: wrap;
    }
    .rec-id {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-weight: 700;
      color: var(--accent);
      font-size: 13px;
    }
    .quote {
      border-left: 3px solid var(--accent);
      background: rgba(245, 158, 11, 0.08);
      padding: 8px 12px;
      margin: 8px 0;
      font-size: 13px;
      color: #fde68a;
      border-radius: 0 6px 6px 0;
    }
    .metrics-row {
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      font-size: 11.5px;
      color: var(--muted);
      margin-top: 8px;
    }
    .control-text {
      color: #a7f3d0;
      font-size: 13.5px;
      margin-top: 6px;
    }
    .hidden { display: none; }
    .error-box {
      background: rgba(239,68,68,0.15);
      border: 1px solid #ef4444;
      color: #fecaca;
      padding: 12px 16px;
      border-radius: 8px;
      margin-bottom: 16px;
    }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="eyebrow">OSHA 2015–2017 · Local Open-Weight Hybrid RAG</div>
      <h1>Pre-Task Construction Safety Warning System</h1>
      <p class="subtitle">
        Enter tomorrow's planned site activity. Retrieves Top 3 historical OSHA precedents (BM25 + Dense Vector + RRF + Cross-Encoder) and generates controls strictly grounded in cited Record IDs & verbatim quotes.
      </p>
    </header>

    <section class="query-box">
      <label for="activityInput">Planned Construction Activity (One Sentence)</label>
      <div class="input-row">
        <input
          id="activityInput"
          type="text"
          value="Shuttering for a bridge pier at 8 m height with a crane working nearby"
          placeholder="e.g., Laying PVC sewer pipe in an 8 ft deep trench after rain"
        />
        <button id="submitBtn" class="primary" onclick="runQuery()">Analyze Pre-Task Risk</button>
      </div>
      <div class="chips">
        <span class="chip" onclick="pickExample(this)">Shuttering for a bridge pier at 8 m height with a crane working nearby</span>
        <span class="chip" onclick="pickExample(this)">Laying PVC sewer pipe inside a 9 ft deep trench after rain</span>
        <span class="chip" onclick="pickExample(this)">Terminating feeder cables inside an energized 480V panel</span>
        <span class="chip" onclick="pickExample(this)">Tearing off flat warehouse roof membrane near skylights</span>
      </div>
    </section>

    <div id="errorBox" class="error-box hidden"></div>

    <div id="resultsArea" class="hidden">
      <div class="status-bar">
        <div>
          <strong>Grounding Audit:</strong>
          <span id="groundingBadge" class="badge"></span>
          <span id="overallNote" style="margin-left: 8px; color: #cbd5e1;"></span>
        </div>
        <div style="color: var(--muted); font-size: 12px;" id="backendMeta"></div>
      </div>

      <div class="grid">
        <section class="panel">
          <h2>Grounded Preventive Controls (Cited to Record IDs)</h2>
          <div id="warningsList"></div>
        </section>

        <section class="panel">
          <h2>Top 3 Similar Past OSHA Accidents</h2>
          <div id="retrievedList"></div>
        </section>
      </div>
    </div>
  </div>

  <script>
    function pickExample(el) {
      document.getElementById("activityInput").value = el.textContent.trim();
      runQuery();
    }

    async function runQuery() {
      const input = document.getElementById("activityInput").value.trim();
      const btn = document.getElementById("submitBtn");
      const errBox = document.getElementById("errorBox");
      const resArea = document.getElementById("resultsArea");

      errBox.classList.add("hidden");
      if (input.length < 5) {
        errBox.textContent = "Please enter at least 5 characters describing the planned activity.";
        errBox.classList.remove("hidden");
        return;
      }

      btn.disabled = true;
      btn.textContent = "Retrieving & Verifying...";

      try {
        const resp = await fetch("/api/warn", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ planned_activity: input, top_k: 3 })
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || "Request failed");

        const audit = data.grounding_audit;
        const badge = document.getElementById("groundingBadge");
        badge.textContent = audit.passed
          ? `PASS (${audit.n_verified}/${audit.n_warnings} verified)`
          : `FAIL (${audit.failures.join("; ")})`;
        badge.className = "badge " + (audit.passed ? "badge-pass" : "badge-fail");

        document.getElementById("overallNote").textContent = data.briefing.overall_risk_note;
        document.getElementById("backendMeta").textContent =
          `Retriever: ${data.retriever_backend} | Generator: ${data.generation_backend}`;

        const warningsEl = document.getElementById("warningsList");
        warningsEl.innerHTML = "";
        data.briefing.warnings.forEach((w, idx) => {
          const ids = w.cited_record_ids.map(id => `<span class="rec-id">[${id}]</span>`).join(" ");
          warningsEl.innerHTML += `
            <div class="item-card">
              <div class="item-head">
                <strong>Warning #${idx + 1}</strong>
                <div>${ids}</div>
              </div>
              <div style="font-size:13.5px; color:#e2e8f0;">${w.hazard_summary}</div>
              <div class="control-text"><strong>Control:</strong> ${w.preventive_control}</div>
              <div class="quote">"${w.verbatim_quote}"</div>
            </div>
          `;
        });

        const retrievedEl = document.getElementById("retrievedList");
        retrievedEl.innerHTML = "";
        data.retrieved_accidents.forEach((r, idx) => {
          retrievedEl.innerHTML += `
            <div class="item-card">
              <div class="item-head">
                <span class="rec-id">#${idx + 1} · Record ${r.record_id}</span>
                <span class="badge badge-warn">Confidence ${r.confidence_pct}%</span>
              </div>
              <div style="margin-bottom:6px; display:flex; gap:6px; flex-wrap:wrap;">
                <span class="badge badge-tag">${r.activity}</span>
                <span class="badge badge-tag">${r.cause}</span>
                <span class="badge badge-tag">${r.equipment_involved}</span>
                <span class="badge badge-fail">Missing: ${r.missing_control}</span>
              </div>
              <div style="font-size:13px; color:#cbd5e1;">${r.narrative}</div>
              <div class="quote"><strong>Evidence:</strong> "${r.evidence_span}"</div>
              <div class="metrics-row">
                <span>Rerank: ${r.rerank_score}</span>
                <span>RRF: ${r.rrf_score}</span>
                <span>Dense: ${r.dense_score}</span>
                <span>BM25: ${r.bm25_score}</span>
              </div>
            </div>
          `;
        });

        resArea.classList.remove("hidden");
      } catch (err) {
        errBox.textContent = "Error: " + err.message;
        errBox.classList.remove("hidden");
      } finally {
        btn.disabled = false;
        btn.textContent = "Analyze Pre-Task Risk";
      }
    }
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(content=HTML_PAGE)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
