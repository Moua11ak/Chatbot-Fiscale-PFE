"""
Pipeline d'ingestion complet : parse → chunk → embed → pgvector
Lance depuis la racine : python scripts/ingest.py
Options :
    --all      traite tous les PDFs dans data/raw/
    --force    réingère même les docs déjà présents
    --test-db  teste juste la connexion PostgreSQL
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from tqdm.auto import tqdm
from ingestion.parser_dgi import parse_fiche_dgi
from ingestion.chunker_dgi import chunk_fiche_dgi
from ingestion.embedder import (
    init_db, embed_chunks, upsert_chunks,
    get_stats, test_connection
)
from config.settings import DATA_RAW_DIR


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

    # 4. Parser + chunker chaque fiche
    all_chunks = []
    for pdf in tqdm(pdfs, desc="Parse+chunk", unit="pdf"):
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
        except Exception as e:
            logger.error(f"Erreur sur {pdf.name} : {e}")
            continue

    if not all_chunks:
        logger.warning("Aucun chunk produit — vérifie tes PDFs")
        return

    logger.info(f"\nTotal : {len(all_chunks)} chunks à encoder")

    # 5. Embeddings en batch
    embeddings = embed_chunks(all_chunks, batch_size=32)

    # 6. Upsert dans pgvector
    upsert_chunks(all_chunks, embeddings)

    # 7. Stats finales
    stats = get_stats()
    logger.success(f"\n{'='*50}")
    logger.success(f"Ingestion terminée !")
    logger.success(f"Total chunks en base : {stats['total_chunks']}")
    logger.success(f"Par document :")
    for file, n in stats["by_source_file"].items():
        logger.success(f"  {file:50s} : {n} chunks")


if __name__ == "__main__":
    force = "--all" in sys.argv
    run()