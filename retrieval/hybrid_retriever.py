"""
Retriever hybride : Dense (pgvector HNSW) + Sparse (BM25) + RRF Fusion + Reranker BGE.
GraphRAG (Neo4j) sera branché en Phase 2.
"""
import re
from typing import List, Dict, Optional, Tuple
from loguru import logger

from retrieval.vector_search import vector_search
from retrieval.bm25_search import BM25Search
from retrieval.reranker import BGEReranker
from config.settings import TOP_K_RETRIEVAL, TOP_N_RERANK, USE_RERANKER


# ── Détection de questions multi-entités (comparaisons) ─────────────────────
# Une requête fusionnée unique ("différence entre la TFP et la TPE") est dominée
# par le terme le mieux représenté dans le corpus — l'autre terme peut ne jamais
# entrer dans le pool de candidats. On détecte ces questions de comparaison pour
# récupérer chaque entité séparément et garantir sa présence dans les résultats.
_COMPARISON_PATTERNS = [
    re.compile(r"différences?\s+entre\s+(.+?)\s+et\s+(.+?)\s*[\?\.]?\s*$", re.IGNORECASE),
    re.compile(r"\bcompare[rz]?\s+(.+?)\s+(?:et|avec)\s+(.+?)\s*[\?\.]?\s*$", re.IGNORECASE),
    re.compile(r"^(.+?)\s+vs\.?\s+(.+?)\s*[\?\.]?\s*$", re.IGNORECASE),
    re.compile(r"الفرق\s+بين\s+(.+?)\s+و\s*(.+?)\s*[؟\.]?\s*$"),
]
_LEADING_ARTICLE_RE = re.compile(r"^(?:la|le|les|l'|un|une|des)\s+", re.IGNORECASE)


def _clean_entity(raw: str) -> str:
    entity = raw.strip(" \t\n\"'«»?.")
    return _LEADING_ARTICLE_RE.sub("", entity).strip()


def _extract_comparison_entities(query: str) -> Optional[List[str]]:
    """
    Détecte une question de comparaison ('différence entre X et Y', 'X vs Y', ...)
    et retourne les termes comparés, ou None si la question n'en est pas une —
    ou si un des termes extraits est trop long pour être une entité plausible
    (probable faux positif sur une phrase normale contenant " et ").
    """
    for pattern in _COMPARISON_PATTERNS:
        match = pattern.search(query)
        if not match:
            continue
        entities = [_clean_entity(g) for g in match.groups()]
        entities = [e for e in entities if e]
        if len(entities) < 2:
            continue
        if any(len(e.split()) > 6 for e in entities):
            continue
        return entities
    return None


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
        _skip_decomposition: bool = False,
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
            _skip_decomposition: Usage interne — desactive la detection de comparaison
                                  pour eviter la recursion quand on recupere deja une entite seule.

        Returns:
            Liste de dicts enrichis de 'rrf_score' et, si reranker actif, 'rerank_score'.
        """
        # 0. Question de comparaison ("différence entre X et Y") : une requête
        # fusionnée unique laisse le terme le mieux représenté écraser l'autre.
        # On récupère chaque entité séparément puis on interclasse pour garantir
        # que chacune est représentée dans le résultat final.
        if not _skip_decomposition:
            entities = _extract_comparison_entities(query)
            if entities:
                logger.info(f"Requête multi-entités détectée ({len(entities)}) : {entities}")
                per_entity_results = [
                    self.retrieve(
                        entity,
                        top_k=top_k,
                        top_n=top_n,
                        doc_type=doc_type,
                        source_file=source_file,
                        exclude_abroge=exclude_abroge,
                        theme=theme,
                        _skip_decomposition=True,
                    )
                    for entity in entities
                ]
                merged: List[Dict] = []
                seen_ids = set()
                rank = 0
                while len(merged) < top_n and any(rank < len(r) for r in per_entity_results):
                    for entity_results in per_entity_results:
                        if len(merged) >= top_n:
                            break
                        if rank < len(entity_results):
                            chunk = entity_results[rank]
                            if chunk["chunk_id"] not in seen_ids:
                                seen_ids.add(chunk["chunk_id"])
                                merged.append(chunk)
                    rank += 1
                logger.info(
                    f"Retrieval multi-entités '{query[:50]}' -> {len(merged)} chunks "
                    f"({[len(r) for r in per_entity_results]} par entité)"
                )
                return merged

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
