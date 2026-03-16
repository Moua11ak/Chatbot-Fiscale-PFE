"""
Script CLI d'ingestion — à lancer depuis la racine du projet.
Usage : python scripts/ingest.py
"""
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from ingestion.ingest_pipeline import run_full_ingestion
from config.settings import DATA_RAW_DIR

# ── Définir ici les documents à ingérer ────────────────────────────────────
# Adapter selon les fichiers disponibles dans data/raw/
DOCUMENTS = [
    {
        "filepath": str(DATA_RAW_DIR / "code_irpp_sample.pdf"),
        "doc_type": "code_fiscal",
        "title": "Code de l'IRPP et de l'IS",
        "date_publication": "2024-01-01",
        "date_application": "2024-01-01",
    },
    # Ajouter d'autres documents ici...
]

if __name__ == "__main__":
    print("🚀 Démarrage du pipeline d'ingestion...")
    run_full_ingestion(DOCUMENTS)
    print("✅ Ingestion terminée.")
