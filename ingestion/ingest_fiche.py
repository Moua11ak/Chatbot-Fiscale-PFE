"""
Pipeline d'ingestion complet pour les Fiches Documentaires DGI.
Orchestre : parse_fiche_dgi → chunk_fiche_dgi → embed → index FAISS + BM25
Supporte l'upsert (ne retraite pas les fiches déjà indexées).
"""
import os
import json
from pathlib import Path
from loguru import logger

from ingestion.parser_dgi import parse_fiche_dgi
from ingestion.chunker_dgi import chunk_fiche_dgi
from ingestion.metadata import ChunkMetadata, make_doc_id
from config.settings import DATA_RAW_DIR, DATA_CHUNKS_DIR


PROCESSED_LOG = Path(DATA_CHUNKS_DIR) / "processed_fiches.json"


def load_processed() -> dict:
    if PROCESSED_LOG.exists():
        return json.loads(PROCESSED_LOG.read_text())
    return {}


def save_processed(data: dict):
    PROCESSED_LOG.parent.mkdir(parents=True, exist_ok=True)
    PROCESSED_LOG.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def ingest_fiche(
    filepath: str,
    doc_type: str = "fiche_dgi",
    force: bool = False,
) -> list[ChunkMetadata]:
    """
    Ingère une fiche DGI : parsing + footnote merging + chunking.
    Retourne les chunks prêts pour l'embedding.
    """
    doc_id = make_doc_id(os.path.basename(filepath))
    processed = load_processed()

    if doc_id in processed and not force:
        logger.info(f"Déjà indexé, ignoré : {filepath}")
        return []

    # 1. Parser la fiche (texte + footnotes + surlignages)
    parsed = parse_fiche_dgi(filepath)

    # 2. Construire les métadonnées du document
    doc_meta = {
        "source_file": os.path.basename(filepath),
        "doc_type": doc_type,
        "title": parsed.metadata.get("theme", Path(filepath).stem),
        "date_publication": parsed.metadata.get("date_maj") or
                           parsed.metadata.get("date_creation"),
        "fiche_num": parsed.metadata.get("fiche_num"),
    }

    # 3. Chunker
    chunks = chunk_fiche_dgi(parsed, doc_meta)

    if not chunks:
        logger.warning(f"Aucun chunk produit pour : {filepath}")
        return []

    # 4. Sauvegarder les chunks en JSON
    Path(DATA_CHUNKS_DIR).mkdir(parents=True, exist_ok=True)
    chunks_file = Path(DATA_CHUNKS_DIR) / f"{doc_id}_chunks.json"
    chunks_file.write_text(
        json.dumps([c.to_dict() for c in chunks], ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    # 5. Marquer comme traité
    processed[doc_id] = {
        "filepath": filepath,
        "title": doc_meta["title"],
        "n_chunks": len(chunks),
        "n_footnotes": len(parsed.footnotes),
        "n_highlights": len(parsed.highlights),
    }
    save_processed(processed)

    logger.success(
        f"✅ {os.path.basename(filepath)} → "
        f"{len(chunks)} chunks, "
        f"{len(parsed.footnotes)} footnotes fusionnées"
    )
    return chunks
