"""Hybrid Retrieval Engine: Okapi BM25 + Dense Semantic (LSA/TF-IDF or optional FAISS) + RRF + MMR."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from athenaprep.schemas import (
    CATSection,
    DifficultyLevel,
    ReferenceDocument,
    RetrievedReference,
)


def tokenize_cat_text(text: str) -> List[str]:
    """CAT-aware tokenizer preserving math/domain tokens (e.g., 40%, x^2, gcd)."""
    tokens = re.findall(r"[a-zA-Z0-9_%^]+", text.lower())
    stopwords = {
        "the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "of",
        "to", "for", "and", "or", "by", "with", "that", "this", "it", "as",
        "from", "be", "can", "if", "then", "into", "their", "its",
    }
    return [t for t in tokens if len(t) > 1 and t not in stopwords]


class OkapiBM25:
    """Clean Okapi BM25 sparse retriever."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._doc_tokens: List[List[str]] = []
        self._doc_freqs: List[Counter] = []
        self._idf: Dict[str, float] = {}
        self._avgdl: float = 0.0

    def fit(self, corpus: Sequence[str]) -> None:
        self._doc_tokens = [tokenize_cat_text(doc) for doc in corpus]
        self._doc_freqs = [Counter(toks) for toks in self._doc_tokens]
        n_docs = len(corpus)
        self._avgdl = sum(len(t) for t in self._doc_tokens) / max(n_docs, 1)

        df: Counter = Counter()
        for freqs in self._doc_freqs:
            for term in freqs:
                df[term] += 1

        self._idf = {
            term: math.log((n_docs - freq + 0.5) / (freq + 0.5) + 1.0)
            for term, freq in df.items()
        }

    def score_all(self, query: str) -> np.ndarray:
        q_tokens = tokenize_cat_text(query)
        scores = np.zeros(len(self._doc_tokens), dtype=np.float64)
        if not q_tokens or not self._doc_tokens:
            return scores

        for idx, freqs in enumerate(self._doc_freqs):
            dl = len(self._doc_tokens[idx])
            denom_norm = self.k1 * (1.0 - self.b + self.b * (dl / max(self._avgdl, 1e-9)))
            s = 0.0
            for term in q_tokens:
                if term not in freqs:
                    continue
                tf = freqs[term]
                idf = self._idf.get(term, 0.0)
                s += idf * (tf * (self.k1 + 1.0)) / (tf + denom_norm)
            scores[idx] = s
        return scores


class DenseSemanticIndex:
    """
    Dense semantic retriever using TF-IDF + TruncatedSVD (Latent Semantic Analysis)
    normalized embeddings. Automatically uses FAISS IndexFlatIP if faiss is installed,
    otherwise uses fast NumPy matrix multiplication with identical cosine scores.
    """

    def __init__(self, n_components: int = 16) -> None:
        self.n_components = n_components
        self._vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=1,
            stop_words="english",
        )
        self._svd: Optional[TruncatedSVD] = None
        self._doc_embeddings: Optional[np.ndarray] = None
        self._faiss_index = None
        self.backend_name = "numpy_lsa_cosine"

    def fit(self, corpus: Sequence[str]) -> None:
        tfidf = self._vectorizer.fit_transform(corpus)
        max_dim = min(self.n_components, tfidf.shape[0] - 1, tfidf.shape[1] - 1)
        if max_dim >= 2:
            self._svd = TruncatedSVD(n_components=max_dim, random_state=42)
            dense = self._svd.fit_transform(tfidf)
        else:
            self._svd = None
            dense = tfidf.toarray()
        self._doc_embeddings = normalize(dense.astype(np.float32), norm="l2")

        # Optional FAISS acceleration if installed
        try:
            import faiss  # type: ignore

            dim = self._doc_embeddings.shape[1]
            index = faiss.IndexFlatIP(dim)
            index.add(np.ascontiguousarray(self._doc_embeddings))
            self._faiss_index = index
            self.backend_name = "faiss_lsa_cosine"
        except Exception:
            self._faiss_index = None
            self.backend_name = "numpy_lsa_cosine"

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        tfidf = self._vectorizer.transform(texts)
        if self._svd is not None:
            dense = self._svd.transform(tfidf)
        else:
            dense = tfidf.toarray()
        return normalize(dense.astype(np.float32), norm="l2")

    def score_all(self, query: str) -> np.ndarray:
        if self._doc_embeddings is None or len(self._doc_embeddings) == 0:
            return np.array([], dtype=np.float64)
        q_vec = self.encode([query])
        if self._faiss_index is not None:
            scores, indices = self._faiss_index.search(
                np.ascontiguousarray(q_vec), len(self._doc_embeddings)
            )
            out = np.zeros(len(self._doc_embeddings), dtype=np.float64)
            for sc, idx in zip(scores[0], indices[0]):
                if idx >= 0:
                    out[idx] = float(sc)
            return out
        return (self._doc_embeddings @ q_vec[0]).astype(np.float64)

    @property
    def doc_embeddings(self) -> np.ndarray:
        assert self._doc_embeddings is not None
        return self._doc_embeddings


class HybridCATRetriever:
    """
    Hybrid RAG retriever combining:
      1. Okapi BM25 lexical matching
      2. Dense LSA/TF-IDF semantic cosine similarity (FAISS or NumPy)
      3. Reciprocal Rank Fusion (RRF) with optional metadata filtering
      4. Maximal Marginal Relevance (MMR) re-ranking for reference diversity
    """

    def __init__(self, documents: Sequence[ReferenceDocument], rrf_k: int = 60) -> None:
        self.documents: List[ReferenceDocument] = list(documents)
        self.rrf_k = rrf_k
        self._bm25 = OkapiBM25()
        self._dense = DenseSemanticIndex(n_components=min(16, max(2, len(documents) - 1)))
        self._corpus_texts = [self._doc_to_text(d) for d in self.documents]
        if self._corpus_texts:
            self._bm25.fit(self._corpus_texts)
            self._dense.fit(self._corpus_texts)

    @classmethod
    def from_json(cls, path: Path) -> "HybridCATRetriever":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        docs = [ReferenceDocument.model_validate(item) for item in raw]
        return cls(docs)

    @staticmethod
    def _doc_to_text(doc: ReferenceDocument) -> str:
        subtopics = " ".join(doc.metadata.get("subtopics", []))
        return f"{doc.section.value} {doc.topic} {doc.title} {subtopics} {doc.content}"

    @property
    def dense_backend(self) -> str:
        return self._dense.backend_name

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        section: Optional[CATSection] = None,
        difficulty: Optional[DifficultyLevel] = None,
        use_mmr: bool = True,
        mmr_lambda: float = 0.85,
    ) -> List[RetrievedReference]:
        if not self.documents:
            return []

        bm25_scores = self._bm25.score_all(query)
        dense_scores = self._dense.score_all(query)

        # Candidate filtering: allow matching section OR global rubric/distractor docs
        candidate_indices = []
        for idx, doc in enumerate(self.documents):
            if section is not None:
                is_global_guide = doc.doc_type in ("difficulty_rubric", "distractor_pattern")
                if doc.section != section and not is_global_guide:
                    continue
            candidate_indices.append(idx)

        if not candidate_indices:
            candidate_indices = list(range(len(self.documents)))

        # Compute ranks within candidates
        bm25_order = sorted(candidate_indices, key=lambda i: bm25_scores[i], reverse=True)
        dense_order = sorted(candidate_indices, key=lambda i: dense_scores[i], reverse=True)

        bm25_rank = {idx: rank + 1 for rank, idx in enumerate(bm25_order)}
        dense_rank = {idx: rank + 1 for rank, idx in enumerate(dense_order)}

        rrf_scores: Dict[int, float] = {}
        for idx in candidate_indices:
            score = (1.0 / (self.rrf_k + bm25_rank[idx])) + (1.0 / (self.rrf_k + dense_rank[idx]))
            # Mild metadata boost if exact difficulty matches
            if difficulty is not None and self.documents[idx].difficulty == difficulty:
                score *= 1.08
            rrf_scores[idx] = score

        ranked_indices = sorted(candidate_indices, key=lambda i: rrf_scores[i], reverse=True)

        if use_mmr and len(ranked_indices) > top_k:
            selected = self._mmr_select(ranked_indices, rrf_scores, top_k=top_k, lam=mmr_lambda)
        else:
            selected = ranked_indices[:top_k]

        return [
            RetrievedReference(
                doc=self.documents[idx],
                bm25_score=round(float(bm25_scores[idx]), 4),
                dense_score=round(float(dense_scores[idx]), 4),
                rrf_score=round(float(rrf_scores[idx]), 6),
            )
            for idx in selected
        ]

    def _mmr_select(
        self,
        ranked_indices: List[int],
        relevance_scores: Dict[int, float],
        top_k: int,
        lam: float,
    ) -> List[int]:
        embs = self._dense.doc_embeddings
        max_rel = max(relevance_scores.values()) or 1.0
        norm_rel = {i: relevance_scores[i] / max_rel for i in ranked_indices}

        selected: List[int] = [ranked_indices[0]]
        remaining = ranked_indices[1:]

        while len(selected) < top_k and remaining:
            best_idx = remaining[0]
            best_mmr = -1e9
            for cand in remaining:
                max_sim = max(float(embs[cand] @ embs[s]) for s in selected)
                mmr = lam * norm_rel[cand] - (1.0 - lam) * max_sim
                if mmr > best_mmr:
                    best_mmr = mmr
                    best_idx = cand
            selected.append(best_idx)
            remaining.remove(best_idx)
        return selected
