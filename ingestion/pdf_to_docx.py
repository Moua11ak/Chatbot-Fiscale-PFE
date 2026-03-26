"""
Conversion PDF → DOCX via Microsoft Word COM automation.

Word ouvre le PDF en mode OCR (rendu visuel), ce qui contourne les problèmes
d'encodage de polices dans les PDFs DGI. Les résultats sont mis en cache dans
data/docx_cache/ pour éviter les conversions redondantes.

Prérequis : Microsoft Word installé sur Windows + pywin32
    pip install pywin32
"""
import time
from pathlib import Path
from loguru import logger

DOCX_CACHE_DIR = Path(__file__).parent.parent / "data" / "docx_cache"


def get_cached_docx(pdf_path: str) -> str | None:
    """Retourne le chemin DOCX en cache s'il existe, sinon None."""
    cached = DOCX_CACHE_DIR / (Path(pdf_path).stem + ".docx")
    return str(cached) if cached.exists() else None


def convert_pdf_to_docx_via_word(pdf_path: str) -> str:
    """
    Ouvre le PDF dans Word (déclenche l'OCR interne), sauvegarde en DOCX.
    Retourne le chemin du fichier DOCX créé.
    Lève RuntimeError si Word n'est pas disponible.
    """
    try:
        import win32com.client
    except ImportError:
        raise RuntimeError(
            "pywin32 non installé. Exécute : pip install pywin32"
        )

    pdf_path = Path(pdf_path).resolve()
    DOCX_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    output_path = DOCX_CACHE_DIR / (pdf_path.stem + ".docx")

    if output_path.exists():
        logger.info(f"DOCX déjà en cache : {output_path.name}")
        return str(output_path)

    logger.info(f"Conversion Word OCR : {pdf_path.name} …")
    word = None
    try:
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        word.DisplayAlerts = False

        # Word ouvre le PDF → convertit visuellement (OCR interne)
        doc = word.Documents.Open(str(pdf_path))

        # Petite pause pour laisser Word terminer le rendu sur les gros fichiers
        time.sleep(1)

        # FileFormat 16 = wdFormatXMLDocument (.docx)
        doc.SaveAs2(str(output_path), FileFormat=16)
        doc.Close(SaveChanges=False)

        logger.success(f"DOCX créé : {output_path.name}")
        return str(output_path)

    except Exception as e:
        raise RuntimeError(f"Word COM échoué sur {pdf_path.name} : {e}") from e
    finally:
        if word:
            try:
                word.Quit()
            except Exception:
                pass


def batch_convert(pdf_dir: str, force: bool = False) -> dict:
    """
    Convertit tous les PDFs d'un dossier en DOCX via Word OCR.
    Skipe les fichiers déjà en cache (sauf si force=True).
    Retourne {nom_pdf: chemin_docx} pour les conversions réussies.
    """
    pdf_dir = Path(pdf_dir)
    pdfs = sorted(pdf_dir.glob("*.pdf"))
    logger.info(f"{len(pdfs)} PDF(s) trouvés dans {pdf_dir}")

    results = {}
    for pdf in pdfs:
        if not force and get_cached_docx(str(pdf)):
            logger.info(f"  Déjà converti : {pdf.name}")
            results[pdf.name] = get_cached_docx(str(pdf))
            continue
        try:
            docx_path = convert_pdf_to_docx_via_word(str(pdf))
            results[pdf.name] = docx_path
        except Exception as e:
            logger.error(f"  Échec {pdf.name} : {e}")

    ok = len(results)
    fail = len(pdfs) - ok
    logger.success(f"Conversion terminée : {ok} OK, {fail} échecs")
    return results
