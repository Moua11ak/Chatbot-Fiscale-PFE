"""
Pipeline d'ingestion incrémental : parse → chunk → embed → pgvector
Lance depuis la racine : python scripts/ingest.py

Options :
    --force    réingère même les docs déjà présents
    --test-db  teste juste la connexion PostgreSQL

Comportement par défaut (sans --force) :
    Seuls les PDFs absents du manifeste data/processed/processed_files.json
    sont traités. Les fichiers déjà ingérés sont ignorés.
"""
import sys
import json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from tqdm.auto import tqdm
from ingestion.parser_dgi import parse_fiche_dgi
from ingestion.chunker_dgi import chunk_fiche_dgi
from ingestion.embedder import (
    init_db, embed_chunks, upsert_chunks,
    get_stats, test_connection
)
from config.settings import DATA_RAW_DIR, DATA_CHUNKS_DIR

MANIFEST_PATH = Path(DATA_CHUNKS_DIR) / "processed_files.json"


def load_manifest() -> dict:
    """Retourne le dictionnaire des fichiers déjà traités."""
    if MANIFEST_PATH.exists():
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_manifest(manifest: dict):
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def run(force: bool = False):

    # 1. Tester la connexion PostgreSQL
    logger.info("Test connexion PostgreSQL...")
    if not test_connection():
        logger.error("Connexion PostgreSQL impossible — arrêt.")
        logger.error("Vérifie :")
        logger.error("  1. PostgreSQL est démarré sur Windows")
        logger.error("  2. POSTGRES_URL dans .env avec l'IP WSL host")
        logger.error("  3. pg_hba.conf autorise les connexions externes")
        sys.exit(1)

    # 2. Initialiser la table
    init_db()

    # 3. Trouver les PDFs
    raw_dir = Path(DATA_RAW_DIR)
    if not raw_dir.exists():
        logger.error(f"Dossier introuvable : {raw_dir}")
        sys.exit(1)

    pdfs = sorted(raw_dir.glob("*.pdf"))
    if not pdfs:
        logger.error(f"Aucun PDF dans {raw_dir}")
        sys.exit(1)

    logger.info(f"{len(pdfs)} PDF(s) trouvés dans data/raw/")

    # 4. Filtrer les fichiers déjà traités
    manifest = load_manifest()

    if force:
        to_process = pdfs
        logger.info("Mode --force : tous les PDFs seront réingérés")
    else:
        to_process = [p for p in pdfs if p.name not in manifest]
        skipped = len(pdfs) - len(to_process)
        if skipped:
            logger.info(f"{skipped} PDF(s) déjà traités — ignorés (utilise --force pour réingérer)")
        if not to_process:
            logger.success("Aucun nouveau fichier à traiter. Base à jour.")
            return

    logger.info(f"{len(to_process)} nouveau(x) PDF(s) à traiter")

    # 5. Parser + chunker chaque nouvelle fiche
    all_chunks = []
    newly_processed = {}

    for pdf in tqdm(to_process, desc="Parse+chunk", unit="pdf"):
        logger.info(f"\n── Traitement : {pdf.name}")
        try:
            parsed = parse_fiche_dgi(str(pdf))
            doc_meta = {
                "source_file": pdf.name,
                "doc_type": "fiche_dgi",
                "title": parsed.metadata.get("theme", pdf.stem),
                "date_publication": parsed.metadata.get("date_maj"),
            }
            chunks = chunk_fiche_dgi(parsed, doc_meta)
            logger.info(f"   {len(chunks)} chunks | "
                        f"{len(parsed.footnotes)} footnotes | "
                        f"thème: {parsed.metadata.get('theme', 'N/A')}")
            all_chunks.extend(chunks)
            newly_processed[pdf.name] = {
                "processed_at": datetime.now().isoformat(timespec="seconds"),
                "n_chunks": len(chunks),
                "theme": parsed.metadata.get("theme", ""),
            }
        except Exception as e:
            logger.error(f"Erreur sur {pdf.name} : {e}")
            continue

    if not all_chunks:
        logger.warning("Aucun chunk produit — vérifie tes PDFs")
        return

    logger.info(f"\nTotal nouveaux chunks : {len(all_chunks)}")

    # 6. Embeddings en batch
    embeddings = embed_chunks(all_chunks, batch_size=32)

    # 7. Upsert dans pgvector
    upsert_chunks(all_chunks, embeddings)

    # 8. Mettre à jour le manifeste
    manifest.update(newly_processed)
    save_manifest(manifest)
    logger.success(f"Manifeste mis à jour : {len(manifest)} fichier(s) total")

    # 9. Stats finales
    stats = get_stats()
    logger.success(f"\n{'='*50}")
    logger.success(f"Ingestion terminée !")
    logger.success(f"Total chunks en base : {stats['total_chunks']}")
    logger.success(f"Par document :")
    for file, n in stats["by_source_file"].items():
        logger.success(f"  {file:50s} : {n} chunks")


if __name__ == "__main__":
    force = "--force" in sys.argv
    run(force=force)
