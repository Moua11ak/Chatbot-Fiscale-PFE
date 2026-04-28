"""
Reranker cross-encoder BGE multilingue (fr + ar).
Modele : BAAI/bge-reranker-v2-m3 — multilingue, supporte fr + ar.

Le modele est charge en memoire au premier appel (lazy loading).
"""
from typing import List, Dict, Optional
from loguru import logger

from config.settings import RERANKER_MODEL, TOP_N_RERANK


class BGEReranker:
    """
    Reranker cross-encoder BGE multilingue.

    Prend les candidats issus de la fusion RRF et les re-score avec un
    cross-encoder (query, chunk_text) pour un classement de haute precision.
    Chargement du modele differe au premier appel de rerank().

    Args:
        model_name: Identifiant HuggingFace du modele cross-encoder.
    """

    def __init__(self, model_name: str = RERANKER_MODEL):
        self.model_name = model_name
        self._model = None  # lazy-loaded

    # ── Chargement ────────────────────────────────────────────────────────────

    def _load(self):
        if self._model is not None:
            return
        from sentence_transformers import CrossEncoder
        logger.info(f"Chargement reranker : {self.model_name}")
        self._model = CrossEncoder(self.model_name)
        logger.success(f"Reranker pret (cross-encoder BGE)")

    # ── Reranking ─────────────────────────────────────────────────────────────

    def rerank(
        self,
        query: str,
        chunks: List[Dict],
        top_n: int = TOP_N_RERANK,
    ) -> List[Dict]:
        """
        Re-score les chunks avec le cross-encoder et retourne les top_n meilleurs.

        Args:
            query:  Requete utilisateur.
            chunks: Candidats issus de la fusion RRF (avec champ 'text').
            top_n:  Nombre de chunks a retourner apres reranking.

        Returns:
            Liste de dicts enrichis d'un champ 'rerank_score', triee par score decroissant.
        """
        if not chunks:
            return []

        self._load()

        pairs = [(query, c["text"]) for c in chunks]
        scores = self._model.predict(pairs)

        reranked = sorted(
            zip(scores, chunks),
            key=lambda x: x[0],
            reverse=True,
        )

        results = []
        for score, chunk in reranked[:top_n]:
            results.append({**chunk, "rerank_score": float(score)})

        logger.debug(
            f"Reranker '{query[:50]}' : {len(chunks)} candidats -> {len(results)} retenus"
        )
        return results

    @property
    def is_loaded(self) -> bool:
        return self._model is not None
