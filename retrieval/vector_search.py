"""
Recherche vectorielle dense via pgvector (PostgreSQL + index HNSW cosine).
"""
from typing import List, Optional, Dict
from loguru import logger
import psycopg2
import psycopg2.extras

from ingestion.embedder import embed_query
from config.settings import TOP_K_RETRIEVAL, POSTGRES_URL


def vector_search(
    query: str,
    top_k: int = TOP_K_RETRIEVAL,
    doc_type: Optional[str] = None,
    source_file: Optional[str] = None,
    langue: Optional[str] = None,
    exclude_abroge: bool = False,
    references_filter: Optional[str] = None,
    theme: Optional[str] = None,
) -> List[Dict]:
    """
    Recherche sémantique dans pgvector par cosine similarity (HNSW).

    Args:
        query:             Requête en langage naturel.
        top_k:             Nombre de résultats à retourner.
        doc_type:          Filtre sur le type de document (ex : 'fiche_dgi').
        source_file:       Filtre sur le fichier source (ex : 'fiche_03.pdf').
        langue:            Filtre sur la langue ('fr' | 'ar').
        exclude_abroge:    Si True, exclut les chunks abrogés.
        references_filter: Filtre sur une référence légale (ex : 'NC 7/2017').

    Returns:
        Liste de dicts avec : chunk_id, doc_id, source_file, doc_type, title,
        chapitre, section, article_num, text, est_abroge, langue, references, score.
    """
    query_vec = embed_query(query).tolist()

    conditions: List[str] = []
    where_params: List = []

    if exclude_abroge:
        conditions.append("est_abroge = FALSE")
    if doc_type:
        conditions.append("doc_type = %s")
        where_params.append(doc_type)
    if source_file:
        conditions.append("source_file = %s")
        where_params.append(source_file)
    if langue:
        conditions.append("langue = %s")
        where_params.append(langue)
    if references_filter:
        conditions.append("legal_references @> %s::text[]")
        where_params.append([references_filter])
    if theme:
        conditions.append("theme = %s")
        where_params.append(theme)

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    sql = f"""
        SELECT
            chunk_id,
            doc_id,
            source_file,
            doc_type,
            title,
            chapitre,
            section,
            article_num,
            text,
            est_abroge,
            langue,
            legal_references AS references,
            1 - (embedding <=> %s::vector) AS score
        FROM chunks
        {where_clause}
        ORDER BY embedding <=> %s::vector
        LIMIT %s;
    """

    # Params order: score (SELECT), WHERE filters, ORDER BY, LIMIT
    final_params = [query_vec] + where_params + [query_vec, top_k]

    try:
        conn = psycopg2.connect(POSTGRES_URL)
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql, final_params)
        results = [dict(row) for row in cur.fetchall()]
        cur.close()
        conn.close()
    except Exception as e:
        logger.error(f"vector_search échouée : {e}")
        raise

    logger.debug(f"VectorSearch '{query[:50]}' → {len(results)} résultats")
    return results
