"""
Retriever hybride : Dense (pgvector HNSW) + Sparse (BM25) + RRF Fusion + Reranker BGE.
GraphRAG (Neo4j) sera branché en Phase 2.
"""
from typing import List, Dict, Optional, Tuple
from loguru import logger

from retrieval.vector_search import vector_search
from retrieval.bm25_search import BM25Search
from retrieval.reranker import BGEReranker
from config.settings import TOP_K_RETRIEVAL, TOP_N_RERANK, USE_RERANKER



class HybridRetriever:
    """
    Combine recherche dense (pgvector) et sparse (BM25) via Reciprocal Rank Fusion,
    puis applique un reranker BGE cross-encoder pour le classement final.

    Args:
        langue:       Restreint la recherche a une langue ('fr' | 'ar' | None = bilingue).
        use_reranker: Active/desactive le reranker (defaut : valeur de USE_RERANKER dans .env).
    """

    def __init__(self, langue: Optional[str] = None, use_reranker: bool = USE_RERANKER):
        logger.info("Initialisation du HybridRetriever (pgvector + BM25 + reranker)...")
        self.langue = langue
        self.bm25 = BM25Search(langue=langue)
        self.reranker: Optional[BGEReranker] = BGEReranker() if use_reranker else None
        logger.success(
            f"HybridRetriever pret  "
            f"(corpus BM25 : {self.bm25.corpus_size} chunks, "
            f"reranker : {'on' if self.reranker else 'off'})"
        )

    # ── Pipeline principal ────────────────────────────────────────────────────

    def retrieve(
        self,
        query: str,
        top_k: int = TOP_K_RETRIEVAL,
        top_n: int = TOP_N_RERANK,
        doc_type: Optional[str] = None,
        source_file: Optional[str] = None,
        exclude_abroge: bool = False,
        theme: Optional[str] = None,
    ) -> List[Dict]:
        """
        Pipeline complet : Dense -> BM25 -> RRF Fusion -> [Reranker BGE] -> top_n chunks.

        Args:
            query:          Requete en langage naturel.
            top_k:          Nombre de candidats par moteur (dense + BM25).
            top_n:          Nombre de chunks finaux retournes.
            doc_type:       Filtre dense par type de document.
            source_file:    Filtre dense par fichier source.
            exclude_abroge: Exclut les chunks abroges des deux moteurs.
            theme:          Filtre par thème/domaine (ex: 'enregistrement'). None = tout le corpus.

        Returns:
            Liste de dicts enrichis de 'rrf_score' et, si reranker actif, 'rerank_score'.
        """
        # 1. Recherche dense pgvector
        dense_results = vector_search(
            query=query,
            top_k=top_k,
            langue=self.langue,
            doc_type=doc_type,
            source_file=source_file,
            exclude_abroge=exclude_abroge,
            theme=theme,
        )

        # 2. Recherche BM25
        bm25_results = self.bm25.search(
            query=query,
            top_k=top_k,
            exclude_abroge=exclude_abroge,
            theme=theme,
        )

        # 3. RRF Fusion sur chunk_id
        dense_ranked: List[Tuple[str, float]] = [(r["chunk_id"], r["score"]) for r in dense_results]
        bm25_ranked: List[Tuple[str, float]] = [(r["chunk_id"], r["score"]) for r in bm25_results]
        fused = self._reciprocal_rank_fusion(dense_ranked, bm25_ranked)

        # 4. Index chunk_id -> donnees completes (dense > BM25 pour les doublons)
        chunk_by_id: Dict[str, Dict] = {}
        for r in bm25_results:
            chunk_by_id[r["chunk_id"]] = r
        for r in dense_results:
            chunk_by_id[r["chunk_id"]] = r  # dense a priorite (contient le score cosine)

        # 5. Abroges en fin de liste, puis tri par score RRF decroissant
        fused = sorted(
            fused,
            key=lambda x: (chunk_by_id.get(x[0], {}).get("est_abroge", False), -x[1]),
        )

        # 6. Construire le pool de candidats avec score RRF
        # Reranker actif : envoie tous les candidats uniques jusqu'à top_k (meilleur rappel)
        pool_size = min(len(fused), top_k) if self.reranker else top_n
        candidates: List[Dict] = []
        for chunk_id, rrf_score in fused[:pool_size]:
            chunk = chunk_by_id.get(chunk_id)
            if chunk:
                candidates.append({**chunk, "rrf_score": rrf_score})

        # 7. Reranking BGE (si active)
        if self.reranker and candidates:
            results = self.reranker.rerank(query, candidates, top_n=top_n)
        else:
            results = candidates[:top_n]

        logger.info(
            f"Retrieval '{query[:50]}' -> {len(results)} chunks "
            f"(dense={len(dense_results)}, bm25={len(bm25_results)}, "
            f"pool={len(candidates)}, reranker={'on' if self.reranker else 'off'})"
        )
        return results

    # ── RRF ──────────────────────────────────────────────────────────────────

    def _reciprocal_rank_fusion(
        self,
        *ranked_lists: List[Tuple[str, float]],
        k: int = 10,
    ) -> List[Tuple[str, float]]:
        """
        Reciprocal Rank Fusion : score = Σ 1 / (k + rank + 1) sur toutes les listes.

        Args:
            *ranked_lists: Listes de (chunk_id, score) triées par score décroissant.
            k:             Constante RRF. k=10 donne un écart 5x entre rang 0 et rang 20,
                           vs k=60 (valeur originale pour listes de 1000+) qui donne seulement 1.3x.

        Returns:
            Liste de (chunk_id, rrf_score) triée par score décroissant.
        """
        rrf_scores: Dict[str, float] = {}
        for ranked in ranked_lists:
            for rank, (chunk_id, _) in enumerate(ranked):
                rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + 1.0 / (k + rank + 1)
        return sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)

    # ── Maintenance ──────────────────────────────────────────────────────────

    def refresh_bm25(self):
        """Reconstruit l'index BM25 après ingestion de nouveaux documents."""
        self.bm25.refresh()
