"""
Retriever hybride : Dense (FAISS) + Sparse (BM25) + Reranking.
GraphRAG (Neo4j) sera branché en Phase 2.
"""
import numpy as np
from typing import List, Tuple
from loguru import logger
from rank_bm25 import BM25Okapi
from ingestion.metadata import ChunkMetadata
from ingestion.embedder import embed_query, load_index
from config.settings import TOP_K_RETRIEVAL, TOP_N_RERANK, FAISS_INDEX_PATH


class HybridRetriever:
    def __init__(self, index_path: str = FAISS_INDEX_PATH):
        logger.info("Initialisation du HybridRetriever...")
        self.index, self.chunks = load_index(index_path)
        self._build_bm25()
        logger.success("HybridRetriever prêt ✅")

    def _build_bm25(self):
        """Construit l'index BM25 depuis les chunks chargés."""
        tokenized = [c.text.lower().split() for c in self.chunks]
        self.bm25 = BM25Okapi(tokenized)
        logger.info(f"Index BM25 construit : {len(self.chunks)} documents")

    def retrieve(self, query: str, top_k: int = TOP_K_RETRIEVAL, top_n: int = TOP_N_RERANK) -> List[ChunkMetadata]:
        """
        Pipeline complet : Dense → BM25 → RRF Fusion → Reranking → top_n chunks.
        """
        # 1. Recherche dense
        dense_results = self._dense_search(query, top_k)

        # 2. Recherche BM25
        bm25_results = self._bm25_search(query, top_k)

        # 3. Fusion RRF
        fused = self._reciprocal_rank_fusion(dense_results, bm25_results)

        # 4. Filtrer les textes abrogés (les mettre en fin de liste mais les garder)
        fused = sorted(fused, key=lambda x: (self.chunks[x[0]].est_abroge, -x[1]))

        # 5. Retourner les top_n chunks
        top_indices = [idx for idx, score in fused[:top_n]]
        results = [self.chunks[i] for i in top_indices]

        logger.info(f"Retrieval : {len(results)} chunks retournés pour '{query[:50]}...'")
        return results

    def _dense_search(self, query: str, top_k: int) -> List[Tuple[int, float]]:
        """Recherche vectorielle dense via FAISS."""
        query_vec = embed_query(query).reshape(1, -1).astype(np.float32)
        scores, indices = self.index.search(query_vec, top_k)
        return [(int(idx), float(score)) for idx, score in zip(indices[0], scores[0]) if idx != -1]

    def _bm25_search(self, query: str, top_k: int) -> List[Tuple[int, float]]:
        """Recherche BM25 sparse."""
        tokenized_query = query.lower().split()
        scores = self.bm25.get_scores(tokenized_query)
        top_indices = np.argsort(scores)[::-1][:top_k]
        return [(int(idx), float(scores[idx])) for idx in top_indices]

    def _reciprocal_rank_fusion(
        self, *ranked_lists: List[Tuple[int, float]], k: int = 60
    ) -> List[Tuple[int, float]]:
        """
        Reciprocal Rank Fusion : combine plusieurs listes de résultats.
        Score RRF = sum(1 / (k + rank)) pour chaque liste.
        """
        rrf_scores = {}
        for ranked in ranked_lists:
            for rank, (idx, _) in enumerate(ranked):
                rrf_scores[idx] = rrf_scores.get(idx, 0) + 1 / (k + rank + 1)
        return sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
