"""Hybrid Retriever: BM25 + Dense Vector Search (FAISS) + RRF + Cross-Encoder Reranking."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_utils import assert_no_test_leakage, load_test_ids

DEFAULT_EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
DEFAULT_CORPUS_CSV = ROOT / "data" / "osha_train_enriched.csv"
DEFAULT_INDEX_DIR = ROOT / "outputs" / "rag_index"


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, x))))


@dataclass
class RetrievedAccident:
    """Single retrieved past accident with full multi-stage scoring breakdown."""

    record_id: str
    narrative: str
    cause: str
    activity: str
    equipment_involved: str
    missing_control: str
    evidence_span: str
    bm25_score: float
    dense_score: float
    rrf_score: float
    rerank_score: float
    confidence_pct: float


class HybridAccidentRetriever:
    """Hybrid BM25 + FAISS Dense + RRF + Cross-Encoder Reranker over non-test OSHA records."""

    def __init__(
        self,
        embed_model_name: str = DEFAULT_EMBED_MODEL,
        rerank_model_name: str = DEFAULT_RERANK_MODEL,
        use_neural_models: bool = True,
    ) -> None:
        self.embed_model_name = embed_model_name
        self.rerank_model_name = rerank_model_name
        self.use_neural_models = use_neural_models

        self.records: list[dict[str, str]] = []
        self.bm25: BM25Okapi | None = None
        self.dense_embeddings: np.ndarray | None = None
        self.faiss_index: Any = None
        self.tfidf_vectorizer: TfidfVectorizer | None = None
        self.tfidf_matrix: Any = None

        self._embedder: Any = None
        self._reranker: Any = None
        self.backend_mode: str = "neural" if use_neural_models else "tfidf_offline"

    def _get_embedder(self) -> Any:
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer

            self._embedder = SentenceTransformer(self.embed_model_name)
        return self._embedder

    def _get_reranker(self) -> Any:
        if self._reranker is None:
            from sentence_transformers import CrossEncoder

            self._reranker = CrossEncoder(self.rerank_model_name)
        return self._reranker

    @staticmethod
    def _format_doc_text(rec: dict[str, str]) -> str:
        return (
            f"{rec['narrative']} "
            f"[Activity: {rec['activity']}; Cause: {rec['cause']}; "
            f"Equipment: {rec['equipment_involved']}; Missing control: {rec['missing_control']}]"
        )

    def build_index(
        self,
        corpus_df: pd.DataFrame,
        test_ids: list[str] | None = None,
    ) -> None:
        """Build BM25 + Dense index strictly excluding held-out test IDs."""
        df = corpus_df.copy()
        df["record_id"] = df["record_id"].astype(str).str.strip()

        if test_ids:
            # Filter defensively first, then assert zero leakage
            test_set = set(str(x).strip() for x in test_ids)
            df = df[~df["record_id"].isin(test_set)].reset_index(drop=True)
            assert_no_test_leakage(
                df["record_id"].tolist(),
                test_ids,
                context="HybridAccidentRetriever.build_index",
            )

        self.records = []
        for row in df.itertuples(index=False):
            self.records.append(
                {
                    "record_id": str(row.record_id),
                    "narrative": str(row.narrative),
                    "cause": str(getattr(row, "cause", "Other")),
                    "activity": str(getattr(row, "activity", "Other")),
                    "equipment_involved": str(
                        getattr(row, "equipment_involved", "none / not specified")
                    ),
                    "missing_control": str(getattr(row, "missing_control", "None stated")),
                    "evidence_span": str(getattr(row, "evidence_span", str(row.narrative)[:140])),
                }
            )

        doc_texts = [self._format_doc_text(r) for r in self.records]
        tokenized = [_tokenize(t) for t in doc_texts]
        self.bm25 = BM25Okapi(tokenized)

        if self.use_neural_models:
            try:
                embedder = self._get_embedder()
                vecs = embedder.encode(
                    doc_texts,
                    batch_size=64,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
                self.dense_embeddings = np.asarray(vecs, dtype="float32")
                self._build_faiss_index(self.dense_embeddings)
                self.backend_mode = "neural"
                return
            except Exception as exc:
                print(
                    f"[retriever] Neural encoder unavailable ({exc}); falling back to TF-IDF dense mode."
                )
                self.use_neural_models = False

        self.backend_mode = "tfidf_offline"
        self.tfidf_vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.tfidf_matrix = self.tfidf_vectorizer.fit_transform(doc_texts)

    def _build_faiss_index(self, embeddings: np.ndarray) -> None:
        try:
            import faiss

            dim = embeddings.shape[1]
            index = faiss.IndexFlatIP(dim)
            index.add(embeddings)
            self.faiss_index = index
        except ImportError:
            self.faiss_index = None

    def save(self, index_dir: Path = DEFAULT_INDEX_DIR) -> None:
        """Persist corpus metadata and dense embeddings to disk for fast startup."""
        index_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "embed_model_name": self.embed_model_name,
            "rerank_model_name": self.rerank_model_name,
            "backend_mode": self.backend_mode,
            "records": self.records,
        }
        (index_dir / "corpus.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if self.dense_embeddings is not None:
            np.save(index_dir / "dense_embeddings.npy", self.dense_embeddings)

    @classmethod
    def load(cls, index_dir: Path = DEFAULT_INDEX_DIR) -> "HybridAccidentRetriever":
        """Load cached index from disk (rebuilding lightweight BM25 / FAISS in memory)."""
        meta_path = index_dir / "corpus.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"Saved RAG index not found at {index_dir}")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        use_neural = meta.get("backend_mode", "neural") == "neural"
        obj = cls(
            embed_model_name=meta.get("embed_model_name", DEFAULT_EMBED_MODEL),
            rerank_model_name=meta.get("rerank_model_name", DEFAULT_RERANK_MODEL),
            use_neural_models=use_neural,
        )
        obj.records = meta["records"]
        doc_texts = [obj._format_doc_text(r) for r in obj.records]
        obj.bm25 = BM25Okapi([_tokenize(t) for t in doc_texts])

        emb_path = index_dir / "dense_embeddings.npy"
        if use_neural and emb_path.exists():
            obj.dense_embeddings = np.load(emb_path).astype("float32")
            obj._build_faiss_index(obj.dense_embeddings)
            obj.backend_mode = "neural"
        else:
            obj.backend_mode = "tfidf_offline"
            obj.use_neural_models = False
            obj.tfidf_vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
            obj.tfidf_matrix = obj.tfidf_vectorizer.fit_transform(doc_texts)
        return obj

    def _dense_search(self, query: str, top_n: int) -> tuple[np.ndarray, np.ndarray]:
        if self.backend_mode == "neural" and self.dense_embeddings is not None:
            embedder = self._get_embedder()
            q_vec = embedder.encode(
                [query], normalize_embeddings=True, show_progress_bar=False
            )
            q_arr = np.asarray(q_vec, dtype="float32")
            if self.faiss_index is not None:
                scores, indices = self.faiss_index.search(q_arr, top_n)
                return indices[0], scores[0]
            sims = (self.dense_embeddings @ q_arr[0]).astype(float)
            top_idx = np.argsort(-sims)[:top_n]
            return top_idx, sims[top_idx]

        # TF-IDF cosine fallback
        assert self.tfidf_vectorizer is not None and self.tfidf_matrix is not None
        q_tfidf = self.tfidf_vectorizer.transform([query])
        sims = cosine_similarity(q_tfidf, self.tfidf_matrix)[0]
        top_idx = np.argsort(-sims)[:top_n]
        return top_idx, sims[top_idx]

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        rrf_candidates: int = 20,
        rrf_k: int = 60,
    ) -> list[RetrievedAccident]:
        """Run BM25 + Dense -> RRF (top 20) -> Cross-Encoder rerank -> Top 3."""
        if not self.records or self.bm25 is None:
            raise RuntimeError("Retriever index has not been built or loaded.")

        n_docs = len(self.records)
        pool_n = min(max(rrf_candidates, top_k), n_docs)

        # 1. BM25 scores & ranks
        bm25_scores = np.asarray(self.bm25.get_scores(_tokenize(query)), dtype=float)
        bm25_order = np.argsort(-bm25_scores)[:pool_n]
        bm25_ranks = {int(idx): rank + 1 for rank, idx in enumerate(bm25_order)}

        # 2. Dense vector search scores & ranks
        dense_idx, dense_vals = self._dense_search(query, pool_n)
        dense_score_map = {int(i): float(s) for i, s in zip(dense_idx, dense_vals) if int(i) >= 0}
        dense_ranks = {int(idx): rank + 1 for rank, idx in enumerate(dense_idx) if int(idx) >= 0}

        # 3. Reciprocal Rank Fusion over union of top candidates
        candidate_ids = list(dict.fromkeys(list(bm25_ranks.keys()) + list(dense_ranks.keys())))
        rrf_scores: dict[int, float] = {}
        for doc_idx in candidate_ids:
            r_bm25 = bm25_ranks.get(doc_idx, pool_n + 50)
            r_dense = dense_ranks.get(doc_idx, pool_n + 50)
            rrf_scores[doc_idx] = (1.0 / (rrf_k + r_bm25)) + (1.0 / (rrf_k + r_dense))

        top_rrf = sorted(candidate_ids, key=lambda i: rrf_scores[i], reverse=True)[:rrf_candidates]

        # 4. Cross-Encoder Reranking of top-20 RRF candidates
        if self.use_neural_models:
            try:
                reranker = self._get_reranker()
                pairs = [(query, self.records[i]["narrative"]) for i in top_rrf]
                raw_rerank = reranker.predict(pairs, show_progress_bar=False)
                rerank_scores = {i: float(s) for i, s in zip(top_rrf, raw_rerank)}
                confs = {i: round(100.0 * _sigmoid(rerank_scores[i]), 1) for i in top_rrf}
            except Exception as exc:
                print(f"[retriever] Cross-Encoder unavailable ({exc}); using RRF+dense rank score.")
                rerank_scores = {i: rrf_scores[i] * 30.0 for i in top_rrf}
                max_rrf = max(rrf_scores.values()) or 1.0
                confs = {i: round(100.0 * (rrf_scores[i] / max_rrf), 1) for i in top_rrf}
        else:
            rerank_scores = {i: rrf_scores[i] * 30.0 for i in top_rrf}
            max_rrf = max(rrf_scores.values()) or 1.0
            confs = {i: round(100.0 * (rrf_scores[i] / max_rrf), 1) for i in top_rrf}

        final_order = sorted(top_rrf, key=lambda i: rerank_scores[i], reverse=True)[:top_k]

        results: list[RetrievedAccident] = []
        for idx in final_order:
            rec = self.records[idx]
            results.append(
                RetrievedAccident(
                    record_id=rec["record_id"],
                    narrative=rec["narrative"],
                    cause=rec["cause"],
                    activity=rec["activity"],
                    equipment_involved=rec["equipment_involved"],
                    missing_control=rec["missing_control"],
                    evidence_span=rec["evidence_span"],
                    bm25_score=round(float(bm25_scores[idx]), 4),
                    dense_score=round(float(dense_score_map.get(idx, 0.0)), 4),
                    rrf_score=round(float(rrf_scores[idx]), 5),
                    rerank_score=round(float(rerank_scores[idx]), 4),
                    confidence_pct=confs[idx],
                )
            )
        return results

    def to_dict_list(self, results: list[RetrievedAccident]) -> list[dict[str, Any]]:
        return [asdict(r) for r in results]


def build_and_save_index(
    corpus_csv: Path = DEFAULT_CORPUS_CSV,
    test_ids_csv: Path = ROOT / "data" / "test_ids.csv",
    index_dir: Path = DEFAULT_INDEX_DIR,
    embed_model: str = DEFAULT_EMBED_MODEL,
    rerank_model: str = DEFAULT_RERANK_MODEL,
    use_neural_models: bool = True,
) -> HybridAccidentRetriever:
    """Build hybrid RAG index from non-test enriched corpus and save to disk."""
    corpus_df = pd.read_csv(corpus_csv)
    test_ids = load_test_ids(test_ids_csv) if test_ids_csv.exists() else []
    retriever = HybridAccidentRetriever(
        embed_model_name=embed_model,
        rerank_model_name=rerank_model,
        use_neural_models=use_neural_models,
    )
    retriever.build_index(corpus_df, test_ids=test_ids)
    retriever.save(index_dir)
    print(
        f"[retriever] Built & saved index ({len(retriever.records)} non-test records, "
        f"backend={retriever.backend_mode}) -> {index_dir}"
    )
    return retriever


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or query the Hybrid OSHA RAG Retriever.")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS_CSV)
    parser.add_argument("--test-ids", type=Path, default=ROOT / "data" / "test_ids.csv")
    parser.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument("--embed-model", type=str, default=DEFAULT_EMBED_MODEL)
    parser.add_argument("--rerank-model", type=str, default=DEFAULT_RERANK_MODEL)
    parser.add_argument("--offline-tfidf", action="store_true")
    parser.add_argument(
        "--query",
        type=str,
        default="Shuttering for a bridge pier at 8 m height with a crane working nearby",
    )
    args = parser.parse_args()

    retriever = build_and_save_index(
        corpus_csv=args.corpus,
        test_ids_csv=args.test_ids,
        index_dir=args.index_dir,
        embed_model=args.embed_model,
        rerank_model=args.rerank_model,
        use_neural_models=not args.offline_tfidf,
    )
    hits = retriever.retrieve(args.query, top_k=3)
    print(f"\nQuery: {args.query}\nTop 3 Retrieved Records:")
    for rank, h in enumerate(hits, start=1):
        print(
            f"  #{rank} [{h.record_id}] conf={h.confidence_pct}% (rerank={h.rerank_score}, "
            f"dense={h.dense_score}, bm25={h.bm25_score}) | {h.activity} / {h.cause} / {h.missing_control}\n"
            f"     Narrative: {h.narrative}"
        )


if __name__ == "__main__":
    main()
