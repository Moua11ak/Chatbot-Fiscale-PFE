"""
Pipeline d'ingestion incrémental : parse → chunk → embed → pgvector
Lance depuis la racine : python scripts/ingest.py

Structure des dossiers :
    data/raw/fr/     ← documents fiscaux français (Fiches DGI)
    data/raw/ar/     ← documents fiscaux arabes (Fiches DGI)
    data/raw/others/ ← autres documents (lois, décrets, arrêtés, circulaires…)

Options :
    --force    réingère même les docs déjà présents
    --test-db  teste juste la connexion PostgreSQL

Comportement par défaut (sans --force) :
    Seuls les PDFs absents du manifeste data/processed/processed_files.json
    sont traités. Les fichiers déjà ingérés sont ignorés.
    La clé du manifeste est "fr/nom.pdf" ou "ar/nom.pdf"
    pour éviter les collisions entre les deux dossiers.
"""
import sys
import json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from tqdm.auto import tqdm

from ingestion.parser_dgi import parse_fiche_dgi
from ingestion.parser_ar import parse_fiche_ar
from ingestion.chunker_docling import chunk_with_docling
from ingestion.embedder import (
    init_db, embed_chunks, upsert_chunks,
    get_stats, test_connection
)
from config.settings import DATA_RAW_FR_DIR, DATA_RAW_AR_DIR, DATA_RAW_OTHERS_DIR, DATA_CHUNKS_DIR

MANIFEST_PATH = Path(DATA_CHUNKS_DIR) / "processed_files.json"

# Routing : langue → (parser, chunker, doc_type)
# Docling est le chunker principal pour tous les types de documents.
# Les parsers sont conservés pour l'extraction des métadonnées (thème, date).
LANG_CONFIG = {
    "fr": {
        "parser":   parse_fiche_dgi,
        "chunker":  chunk_with_docling,
        "doc_type": "fiche_dgi",
    },
    "ar": {
        "parser":   parse_fiche_ar,
        "chunker":  chunk_with_docling,
        "doc_type": "fiche_dgi_ar",
    },
    "others": {
        "parser":   parse_fiche_dgi,
        "chunker":  chunk_with_docling,
        "doc_type": "document_autre",
    },
}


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


def _collect_pdfs() -> list:
    """
    Collecte tous les PDFs dans data/raw/fr/ et data/raw/ar/ (racine + sous-dossiers).
    Retourne une liste de (pdf_path, langue, theme).
    Le thème est le nom du sous-dossier immédiat (ex: 'enregistrement').
    Les PDFs à la racine ont theme=''.
    """
    collected = []

    for lang, raw_dir in [("fr", DATA_RAW_FR_DIR), ("ar", DATA_RAW_AR_DIR), ("others", DATA_RAW_OTHERS_DIR)]:
        raw_dir = Path(raw_dir)
        if not raw_dir.exists():
            logger.warning(f"Dossier inexistant, ignoré : {raw_dir}")
            continue

        root_pdfs = sorted(raw_dir.glob("*.pdf"))
        for pdf in root_pdfs:
            collected.append((pdf, lang, ""))

        theme_pdfs = []
        for subdir in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
            for pdf in sorted(subdir.glob("*.pdf")):
                collected.append((pdf, lang, subdir.name))
                theme_pdfs.append(pdf)

        total = len(root_pdfs) + len(theme_pdfs)
        logger.info(f"{total} PDF(s) dans data/raw/{lang}/ ({len(root_pdfs)} racine, {len(theme_pdfs)} sous-dossiers)")

    return collected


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

    # 3. Collecter les PDFs (fr + ar)
    all_pdfs = _collect_pdfs()
    if not all_pdfs:
        logger.error("Aucun PDF trouvé dans data/raw/fr/ ou data/raw/ar/")
        sys.exit(1)

    logger.info(f"{len(all_pdfs)} PDF(s) trouvés au total")

    # 4. Filtrer les fichiers déjà traités
    # Clé manifeste = "fr/nom.pdf" (racine) ou "fr/enregistrement/nom.pdf" (thème)
    manifest = load_manifest()

    def _manifest_key(pdf: Path, lang: str, theme: str) -> str:
        return f"{lang}/{theme}/{pdf.name}" if theme else f"{lang}/{pdf.name}"

    if force:
        to_process = all_pdfs
        logger.info("Mode --force : tous les PDFs seront réingérés")
    else:
        to_process = [
            (p, lang, theme) for p, lang, theme in all_pdfs
            if _manifest_key(p, lang, theme) not in manifest
        ]
        skipped = len(all_pdfs) - len(to_process)
        if skipped:
            logger.info(f"{skipped} PDF(s) déjà traités — ignorés (utilise --force pour réingérer)")
        if not to_process:
            logger.success("Aucun nouveau fichier à traiter. Base à jour.")
            return

    logger.info(f"{len(to_process)} nouveau(x) PDF(s) à traiter")

    # 5. Parser + chunker chaque nouvelle fiche
    all_chunks = []
    newly_processed = {}

    for pdf, lang, theme in tqdm(to_process, desc="Parse+chunk", unit="pdf"):
        manifest_key = _manifest_key(pdf, lang, theme)
        config = LANG_CONFIG[lang]
        theme_label = f" [{theme}]" if theme else ""
        logger.info(f"\n── Traitement [{lang.upper()}]{theme_label} : {pdf.name}")
        try:
            parsed = config["parser"](str(pdf))
            doc_meta = {
                "source_file": pdf.name,
                "doc_type":    config["doc_type"],
                "title":       parsed.metadata.get("theme", pdf.stem),
                "date_publication": parsed.metadata.get("date_maj"),
                "langue":      lang,
                "theme":       theme,
            }
            chunks = config["chunker"](parsed, doc_meta, pdf_path=str(pdf))
            logger.info(
                f"   {len(chunks)} chunks | "
                f"{len(parsed.footnotes)} footnotes | "
                f"thème: {parsed.metadata.get('theme', 'N/A')}"
            )
            all_chunks.extend(chunks)
            newly_processed[manifest_key] = {
                "processed_at": datetime.now().isoformat(timespec="seconds"),
                "langue":       lang,
                "n_chunks":     len(chunks),
                "theme":        theme,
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
