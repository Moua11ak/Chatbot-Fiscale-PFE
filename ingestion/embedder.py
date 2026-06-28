"""
Embedder pgvector pour les Fiches Documentaires DGI.
Modèle : OrdalieTech/Solon-embeddings-large-0.1 (droit français)
Fallback : intfloat/multilingual-e5-large
"""
from sentence_transformers import SentenceTransformer
from typing import List, Optional
import re
import numpy as np
import psycopg2
import psycopg2.extras
from loguru import logger
from tqdm.auto import tqdm

from ingestion.metadata import ChunkMetadata
from config.settings import EMBEDDING_MODEL, EMBEDDING_DIM, POSTGRES_URL


_model: SentenceTransformer = None


def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        logger.info(f"Chargement modèle embedding : {EMBEDDING_MODEL}")
        _model = SentenceTransformer(EMBEDDING_MODEL)
        model_dim = _model.get_sentence_embedding_dimension()
        logger.success(f"Modèle chargé — dim={model_dim}")
        if model_dim != EMBEDDING_DIM:
            raise ValueError(
                f"Dimension mismatch: EMBEDDING_DIM={EMBEDDING_DIM}, "
                f"mais le modèle '{EMBEDDING_MODEL}' produit {model_dim}. "
                "Corrige EMBEDDING_DIM puis recrée la table chunks "
                "(DROP TABLE chunks) si elle existe déjà."
            )
    return _model


def build_embedding_text(chunk: ChunkMetadata) -> str:
    """
    Construit le texte à encoder pour un chunk.
    
    Pour Solon (droit français) : pas de prefix spécial nécessaire.
    Pour multilingual-e5 : prefix 'passage:' requis.
    
    On détecte automatiquement via le nom du modèle.
    """
    context = chunk.get_context_string()
    text = f"{context}\n{chunk.text}"

    # Prefix requis par les modèles e5
    if "e5" in EMBEDDING_MODEL.lower():
        return f"passage: {text}"
    return text


def embed_query(query: str) -> np.ndarray:
    """
    Encode une question utilisateur.
    Prefix 'query:' pour les modèles e5.
    """
    model = get_model()
    if "e5" in EMBEDDING_MODEL.lower():
        query = f"query: {query}"
    return model.encode(query, normalize_embeddings=True)


def embed_chunks(chunks: List[ChunkMetadata],
                 batch_size: int = 32) -> np.ndarray:
    """Encode une liste de chunks en batch."""
    model = get_model()
    texts = [build_embedding_text(c) for c in chunks]
    logger.info(f"Encoding {len(texts)} chunks (batch={batch_size})...")
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=True,
        normalize_embeddings=True,
    )
    logger.info(f"Embeddings shape : {embeddings.shape}")
    return embeddings


# ── PostgreSQL ─────────────────────────────────────────────────────────────

def get_connection():
    """Retourne une connexion PostgreSQL."""
    try:
        return psycopg2.connect(POSTGRES_URL)
    except psycopg2.OperationalError as e:
        logger.error(f"Connexion PostgreSQL échouée : {e}")
        logger.error("Vérifie POSTGRES_URL dans ton .env")
        logger.error("WSL → Windows : utilise l'IP du host, pas localhost")
        raise


def test_connection() -> bool:
    """Teste la connexion PostgreSQL. Retourne True si OK."""
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT version();")
        version = cur.fetchone()[0]
        cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector';")
        pgvector_ok = cur.fetchone() is not None
        cur.close()
        conn.close()
        logger.success(f"PostgreSQL connecté : {version[:50]}")
        if pgvector_ok:
            logger.success("pgvector extension : ✅")
        else:
            logger.error("pgvector extension : ❌ — lance : CREATE EXTENSION vector;")
        return pgvector_ok
    except Exception as e:
        logger.error(f"Connexion échouée : {e}")
        return False


def init_db():
    """
    Crée la table chunks avec tous les index.
    Idempotent — peut être appelé plusieurs fois sans erreur.
    """
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    # Table principale — UNE seule table pour tout le corpus
    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id         TEXT PRIMARY KEY,
            doc_id           TEXT NOT NULL,
            text             TEXT NOT NULL,
            embedding        vector({EMBEDDING_DIM}),

            -- Métadonnées document
            source_file      TEXT NOT NULL,
            doc_type         TEXT NOT NULL DEFAULT 'fiche_dgi',
            title            TEXT,

            -- Hiérarchie DGI
            chapitre         TEXT,
            section          TEXT,
            article_num      TEXT,

            -- Statut juridique
            date_publication TEXT,
            est_abroge       BOOLEAN DEFAULT FALSE,

            -- Langue du document
            langue           TEXT NOT NULL DEFAULT 'fr',

            -- Thème / domaine (ex: enregistrement, impot_societes)
            theme            TEXT DEFAULT '',

            -- Références légales (tableau pour GraphRAG)
            legal_references TEXT[] DEFAULT ARRAY[]::TEXT[],

            -- Timestamps
            created_at       TIMESTAMP DEFAULT NOW(),
            updated_at       TIMESTAMP DEFAULT NOW()
        );
    """)

    # Vérifier que la dimension de la colonne vector correspond à la config
    cur.execute(
        """
        SELECT format_type(a.atttypid, a.atttypmod)
        FROM pg_attribute a
        JOIN pg_class c ON a.attrelid = c.oid
        WHERE c.relname = 'chunks'
          AND a.attname = 'embedding'
          AND a.attnum > 0
          AND NOT a.attisdropped
        LIMIT 1;
        """
    )
    row = cur.fetchone()
    if row and row[0]:
        m = re.match(r"vector\((\d+)\)", row[0])
        if m:
            db_dim = int(m.group(1))
            if db_dim != EMBEDDING_DIM:
                raise RuntimeError(
                    f"La colonne chunks.embedding est en vector({db_dim}) "
                    f"mais EMBEDDING_DIM={EMBEDDING_DIM}. "
                    "Aligne EMBEDDING_DIM et recrée la table chunks."
                )

    # Index vectoriel HNSW — cosine similarity
    cur.execute("""
        CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
        ON chunks USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
    """)

    # Migration non-destructive — ajoute la colonne theme si elle n'existe pas encore
    cur.execute("ALTER TABLE chunks ADD COLUMN IF NOT EXISTS theme TEXT DEFAULT '';")

    # Index B-tree pour filtres fréquents
    cur.execute("CREATE INDEX IF NOT EXISTS idx_source_file ON chunks (source_file);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_type ON chunks (doc_type);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_est_abroge ON chunks (est_abroge);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_langue ON chunks (langue);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_theme ON chunks (theme);")

    # Index GIN pour recherche dans tableau legal_references[]
    cur.execute("CREATE INDEX IF NOT EXISTS idx_legal_references ON chunks USING GIN (legal_references);")

    conn.commit()
    cur.close()
    conn.close()
    logger.success("Base pgvector initialisée ✅")


def upsert_chunks(chunks: List[ChunkMetadata],
                  embeddings: np.ndarray) -> int:
    """
    Insère ou met à jour les chunks dans PostgreSQL.
    ON CONFLICT → met à jour si chunk_id existe déjà.
    """
    if embeddings.shape[1] != EMBEDDING_DIM:
        raise ValueError(
            f"Embeddings produits en dim={embeddings.shape[1]} mais "
            f"EMBEDDING_DIM={EMBEDDING_DIM}. "
            "Corrige EMBEDDING_DIM puis recrée la table chunks si nécessaire."
        )

    conn = get_connection()
    cur = conn.cursor()

    sql = """
        INSERT INTO chunks (
            chunk_id, doc_id, text, embedding,
            source_file, doc_type, title,
            chapitre, section, article_num,
            date_publication, est_abroge,
            legal_references, langue, theme, updated_at
        ) VALUES (
            %s, %s, %s, %s::vector,
            %s, %s, %s,
            %s, %s, %s,
            %s, %s,
            %s, %s, %s, NOW()
        )
        ON CONFLICT (chunk_id) DO UPDATE SET
            text             = EXCLUDED.text,
            embedding        = EXCLUDED.embedding,
            chapitre         = EXCLUDED.chapitre,
            section          = EXCLUDED.section,
            est_abroge       = EXCLUDED.est_abroge,
            legal_references = EXCLUDED.legal_references,
            langue           = EXCLUDED.langue,
            theme            = EXCLUDED.theme,
            updated_at       = NOW();
    """

    count = 0
    for chunk, emb in tqdm(
        zip(chunks, embeddings),
        total=len(chunks),
        desc="Upsert pgvector",
        unit="chunk",
    ):
        cur.execute(sql, (
            chunk.chunk_id,
            chunk.doc_id,
            chunk.text,
            emb.tolist(),
            chunk.source_file,
            chunk.doc_type,
            chunk.title,
            chunk.chapitre,
            chunk.section,
            chunk.article_num,
            chunk.date_publication,
            chunk.est_abroge,
            chunk.references or [],
            getattr(chunk, "langue", "fr"),
            getattr(chunk, "theme", ""),
        ))
        count += 1

    conn.commit()
    cur.close()
    conn.close()
    logger.success(f"{count} chunks upsertés dans pgvector")
    return count


def similarity_search(
    query: str,
    top_k: int = 10,
    source_file: Optional[str] = None,
    doc_type: Optional[str] = None,
    exclude_abroge: bool = True,
    references_filter: Optional[str] = None,
) -> List[dict]:
    """
    Recherche vectorielle avec filtres optionnels.

    Exemples d'utilisation :
        # Tout le corpus
        results = similarity_search("taux droits enregistrement")

        # Une fiche précise (= ta 'collection par document')
        results = similarity_search("promoteurs", source_file="fiche_03.pdf")

        # Filtrer les textes abrogés
        results = similarity_search("logements", exclude_abroge=True)

        # Par référence légale (GraphRAG)
        results = similarity_search("sukuk", references_filter="NC 7/2017")
    """
    query_vec = embed_query(query).tolist()

    conditions = []
    params = [query_vec]  # premier paramètre = vecteur pour ORDER BY

    if exclude_abroge:
        conditions.append("est_abroge = FALSE")
    if doc_type:
        conditions.append("doc_type = %s")
        params.append(doc_type)
    if source_file:
        conditions.append("source_file = %s")
        params.append(source_file)
    if references_filter:
        conditions.append("legal_references @> %s::text[]")
        params.append([references_filter])

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(top_k)

    sql = f"""
        SELECT
            chunk_id,
            source_file,
            doc_type,
            title,
            chapitre,
            section,
            text,
            est_abroge,
            legal_references AS references,
            1 - (embedding <=> %s::vector) AS score
        FROM chunks
        {where}
        ORDER BY embedding <=> %s::vector
        LIMIT %s;
    """

    # query_vec apparaît 2 fois : score + ORDER BY
    all_params = [query_vec] + params[1:-1] + [query_vec, top_k]
    # Réinsérer query_vec au bon endroit dans le SELECT
    final_params = [query_vec] + [p for p in params[1:]]
    
    # Construction propre des params
    select_params = [query_vec]   # pour le score dans SELECT
    where_params  = params[1:-1]  # pour le WHERE
    order_params  = [query_vec]   # pour ORDER BY
    limit_params  = [top_k]

    final = select_params + where_params + order_params + limit_params

    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(sql, final)
    results = [dict(row) for row in cur.fetchall()]
    cur.close()
    conn.close()

    logger.info(f"Recherche '{query[:50]}' → {len(results)} résultats")
    return results


def get_stats() -> dict:
    """Stats rapides sur le contenu de la base."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM chunks;")
    total = cur.fetchone()[0]
    cur.execute("SELECT doc_type, COUNT(*) FROM chunks GROUP BY doc_type ORDER BY 2 DESC;")
    by_type = dict(cur.fetchall())
    cur.execute("SELECT source_file, COUNT(*) FROM chunks GROUP BY source_file ORDER BY 2 DESC;")
    by_file = dict(cur.fetchall())
    cur.close()
    conn.close()
    return {"total_chunks": total, "by_doc_type": by_type, "by_source_file": by_file}


def mark_abroge(source_file: str) -> int:
    """Marque tous les chunks d'un document comme abrogés."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE chunks SET est_abroge = TRUE, updated_at = NOW() WHERE source_file = %s",
        (source_file,)
    )
    count = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    logger.info(f"Abrogé : {source_file} ({count} chunks)")
    return count


def delete_document(source_file: str) -> int:
    """Supprime définitivement tous les chunks d'un document depuis PostgreSQL."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM chunks WHERE source_file = %s", (source_file,))
    count = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    logger.info(f"Supprimé : {source_file} ({count} chunks)")
    return count