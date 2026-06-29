"""
Recherche BM25 sparse sur le corpus complet chargé depuis pgvector.
L'index est construit en mémoire au démarrage et peut être rafraîchi.
"""
from typing import List, Optional, Dict
import re
import numpy as np
from rank_bm25 import BM25Okapi
from loguru import logger
import psycopg2
import psycopg2.extras

from config.settings import TOP_K_RETRIEVAL, POSTGRES_URL


def _tokenize(text: str) -> List[str]:
    """
    Tokenize for BM25: split on whitespace, apostrophes (French contractions),
    and hyphens. Filter single-character tokens (l’, d’, j’, etc.).
    Handles both ASCII apostrophe (‘) and Unicode right single quote (‘).
    """
    tokens = re.split(r"[\s’’\-]+", text.lower())
    return [t for t in tokens if len(t) > 1]


def _build_bm25_text(chunk: Dict) -> str:
    """
    Construit le texte BM25 en miroir de build_embedding_text() dans embedder.py :
    titre + chapitre + section + texte du chunk.

    Cela garantit que les titres de section (ex: ‘3-Taux de la redevance :’)
    contribuent au score BM25, exactement comme ils enrichissent l’embedding vectoriel.
    """
    parts = []
    if chunk.get("title"):
        parts.append(chunk["title"])
    if chunk.get("chapitre"):
        parts.append(chunk["chapitre"])
    if chunk.get("section"):
        parts.append(chunk["section"])
    if chunk.get("text"):
        parts.append(chunk["text"])
    return " ".join(parts)


class BM25Search:
    """
    Index BM25 (Okapi BM25) construit sur tous les chunks du corpus.

    Charge les chunks depuis PostgreSQL au démarrage.
    Appeler refresh() après une ingestion de nouveaux documents.
    """

    def __init__(self, langue: Optional[str] = None):
        """
        Args:
            langue: Restreint le corpus BM25 à une langue ('fr' | 'ar').
                    None = corpus complet (fr + ar).
        """
        self.langue = langue
        self._chunks: List[Dict] = []
        self._index: Optional[BM25Okapi] = None
        self._id_to_pos: Dict[str, int] = {}
        self._load_and_build()

    # ── Chargement & construction ─────────────────────────────────────────────

    def _load_chunks_from_db(self) -> List[Dict]:
        """Charge tous les chunks (texte + métadonnées) depuis PostgreSQL."""
        sql = """
            SELECT chunk_id, doc_id, source_file, doc_type, title,
                   chapitre, section, article_num, text, est_abroge,
                   langue, theme, legal_references AS references
            FROM chunks
        """
        params: List = []
        if self.langue:
            sql += " WHERE langue = %s"
            params.append(self.langue)
        sql += " ORDER BY chunk_id;"

        try:
            conn = psycopg2.connect(POSTGRES_URL)
            cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cur.execute(sql, params)
            chunks = [dict(row) for row in cur.fetchall()]
            cur.close()
            conn.close()
        except Exception as e:
            logger.error(f"Chargement chunks BM25 échoué : {e}")
            raise

        logger.info(f"BM25 : {len(chunks)} chunks chargés depuis pgvector")
        return chunks

    def _build_index(self):
        """Tokenise les textes et construit BM25Okapi."""
        tokenized = [_tokenize(_build_bm25_text(c)) for c in self._chunks]
        self._index = BM25Okapi(tokenized)
        # Index rapide chunk_id → position dans self._chunks
        self._id_to_pos = {c["chunk_id"]: i for i, c in enumerate(self._chunks)}
        logger.success(f"Index BM25 construit : {len(self._chunks)} documents")

    def _load_and_build(self):
        self._chunks = self._load_chunks_from_db()
        self._build_index()

    def refresh(self):
        """Reconstruit l'index BM25 depuis la DB (à appeler après ingestion)."""
        logger.info("Rafraîchissement index BM25...")
        self._load_and_build()

    # ── Recherche ─────────────────────────────────────────────────────────────

    def search(
        self,
        query: str,
        top_k: int = TOP_K_RETRIEVAL,
        exclude_abroge: bool = False,
        theme: Optional[str] = None,
    ) -> List[Dict]:
        """
        Recherche BM25 sur le corpus.

        Args:
            query:          Requête en langage naturel.
            top_k:          Nombre maximum de résultats à retourner.
            exclude_abroge: Si True, ignore les chunks marqués comme abrogés.
            theme:          Si fourni, filtre les résultats par thème.

        Returns:
            Liste de dicts (chunk_id, text, score, métadonnées) triée par score décroissant.
        """
        if not self._chunks or self._index is None:
            logger.warning("BM25Search : index vide, aucun résultat.")
            return []

        tokenized_query = _tokenize(query)
        scores = self._index.get_scores(tokenized_query)

        # Trier par score décroissant
        sorted_indices = np.argsort(scores)[::-1]

        results: List[Dict] = []
        for idx in sorted_indices:
            if len(results) >= top_k:
                break
            chunk = self._chunks[int(idx)]
            if exclude_abroge and chunk.get("est_abroge"):
                continue
            if theme and chunk.get("theme", "") != theme:
                continue
            results.append({**chunk, "score": float(scores[idx])})

        logger.debug(f"BM25 '{query[:50]}' → {len(results)} résultats")
        return results

    # ── Accès direct ──────────────────────────────────────────────────────────

    def get_chunk_by_id(self, chunk_id: str) -> Optional[Dict]:
        """Retourne un chunk par son ID (lookup O(1))."""
        pos = self._id_to_pos.get(chunk_id)
        return self._chunks[pos] if pos is not None else None

    @property
    def corpus_size(self) -> int:
        return len(self._chunks)
