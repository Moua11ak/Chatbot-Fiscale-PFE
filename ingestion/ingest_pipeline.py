"""
Pipeline d'ingestion complet — point d'entrée principal.
Orchestre : parsing → chunking → embedding → indexation
Supporte l'ingestion incrémentale (upsert) : ne retraite pas les docs déjà indexés.
"""
import os
import json
import pickle
from pathlib import Path
from typing import List, Optional
from loguru import logger

from ingestion.parser import parse_document
from ingestion.chunker import chunk_by_articles
from ingestion.embedder import embed_chunks, build_faiss_index, save_index, load_index
from ingestion.metadata import ChunkMetadata, make_doc_id
from config.settings import DATA_RAW_DIR, DATA_CHUNKS_DIR, FAISS_INDEX_PATH


PROCESSED_LOG = DATA_CHUNKS_DIR / "processed_docs.json"


def load_processed_docs() -> dict:
    """Charge le log des documents déjà traités (pour l'upsert)."""
    if PROCESSED_LOG.exists():
        with open(PROCESSED_LOG) as f:
            return json.load(f)
    return {}


def save_processed_docs(processed: dict):
    """Sauvegarde le log des documents traités."""
    os.makedirs(PROCESSED_LOG.parent, exist_ok=True)
    with open(PROCESSED_LOG, "w") as f:
        json.dump(processed, f, ensure_ascii=False, indent=2)


def ingest_document(
    filepath: str,
    doc_type: str,
    title: str,
    date_publication: Optional[str] = None,
    date_application: Optional[str] = None,
    est_abroge: bool = False,
    force_reprocess: bool = False,
) -> List[ChunkMetadata]:
    """
    Ingère un seul document : parsing + chunking.
    Retourne la liste de chunks — sans encore les embedder (fait en batch).
    """
    doc_id = make_doc_id(os.path.basename(filepath))
    processed = load_processed_docs()

    if doc_id in processed and not force_reprocess:
        logger.info(f"Document déjà traité, ignoré (upsert) : {filepath}")
        return []

    logger.info(f"Traitement : {filepath}")

    # 1. Parsing
    text = parse_document(filepath)
    if not text.strip():
        logger.error(f"Texte vide après parsing : {filepath}")
        return []

    # 2. Chunking
    doc_metadata = {
        "source_file": os.path.basename(filepath),
        "doc_type": doc_type,
        "title": title,
        "date_publication": date_publication,
        "date_application": date_application,
        "est_abroge": est_abroge,
    }
    chunks = chunk_by_articles(text, doc_metadata)

    # 3. Sauvegarder les chunks en JSON
    os.makedirs(DATA_CHUNKS_DIR, exist_ok=True)
    chunks_file = DATA_CHUNKS_DIR / f"{doc_id}_chunks.json"
    with open(chunks_file, "w", encoding="utf-8") as f:
        json.dump([c.to_dict() for c in chunks], f, ensure_ascii=False, indent=2)

    # 4. Marquer comme traité
    processed[doc_id] = {
        "filepath": filepath,
        "title": title,
        "doc_type": doc_type,
        "n_chunks": len(chunks),
    }
    save_processed_docs(processed)

    logger.success(f"✅ {os.path.basename(filepath)} → {len(chunks)} chunks")
    return chunks


def run_full_ingestion(
    documents: List[dict],
    rebuild_index: bool = False,
) -> None:
    """
    Lance l'ingestion complète sur une liste de documents.
    documents = liste de dicts avec clés : filepath, doc_type, title, date_publication, ...
    """
    all_chunks: List[ChunkMetadata] = []

    for doc in documents:
        chunks = ingest_document(**doc)
        all_chunks.extend(chunks)

    if not all_chunks:
        logger.warning("Aucun nouveau chunk à indexer.")
        return

    logger.info(f"Total nouveaux chunks à indexer : {len(all_chunks)}")

    # Si l'index existe déjà, charger les chunks existants et les fusionner
    existing_chunks = []
    if not rebuild_index and Path(FAISS_INDEX_PATH).exists():
        _, existing_chunks = load_index()
        logger.info(f"Index existant chargé : {len(existing_chunks)} chunks")

    all_chunks_final = existing_chunks + all_chunks

    # Embedder uniquement les nouveaux chunks
    new_embeddings = embed_chunks(all_chunks)

    # Reconstruire l'index complet
    import numpy as np
    if existing_chunks:
        from ingestion.embedder import embed_chunks as ec, get_model
        # Pour simplifier : on ré-encode tout (en production, on utiliserait un index incrémental)
        all_embeddings = embed_chunks(all_chunks_final)
    else:
        all_embeddings = new_embeddings

    index = build_faiss_index(all_embeddings)
    save_index(index, all_chunks_final)
    logger.success(f"✅ Pipeline d'ingestion terminé. Index : {len(all_chunks_final)} chunks total.")


if __name__ == "__main__":
    # Exemple d'utilisation avec des fichiers fictifs
    sample_docs = [
        {
            "filepath": str(DATA_RAW_DIR / "code_irpp_sample.pdf"),
            "doc_type": "code_fiscal",
            "title": "Code de l'IRPP et de l'IS (échantillon)",
            "date_publication": "2024-01-01",
        },
    ]
    run_full_ingestion(sample_docs)
