"""
Pré-convertit tous les PDFs de data/raw/ en DOCX via Word OCR.
À exécuter une fois avant l'ingestion pour peupler le cache data/docx_cache/.

Usage :
    python scripts/preconvert.py           # skip les fichiers déjà convertis
    python scripts/preconvert.py --force   # reconvertit tout
    python scripts/preconvert.py fichier.pdf  # convertit un seul fichier
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from ingestion.pdf_to_docx import batch_convert, convert_pdf_to_docx_via_word
from config.settings import DATA_RAW_DIR

if __name__ == "__main__":
    args = sys.argv[1:]
    force = "--force" in args
    targets = [a for a in args if not a.startswith("--")]

    if targets:
        # Conversion d'un fichier spécifique
        for name in targets:
            pdf = Path(DATA_RAW_DIR) / name
            if not pdf.exists():
                pdf = Path(name)  # chemin absolu si fourni
            if not pdf.exists():
                logger.error(f"Fichier introuvable : {name}")
                continue
            try:
                docx = convert_pdf_to_docx_via_word(str(pdf))
                logger.success(f"→ {docx}")
            except Exception as e:
                logger.error(f"Échec : {e}")
    else:
        # Conversion de tout le dossier data/raw/
        results = batch_convert(str(DATA_RAW_DIR), force=force)
        logger.success(f"{len(results)} fichier(s) disponibles dans le cache DOCX.")
