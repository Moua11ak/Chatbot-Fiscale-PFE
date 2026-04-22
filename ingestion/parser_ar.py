"""
Parser pour les documents fiscaux arabes (DGI Tunisie) — pdftotext (Poppler).

Pourquoi pdftotext :
  Les PDFs arabes DGI utilisent des encodages de polices personnalisés que
  PyMuPDF restitue sous forme de "Arabic Presentation Forms" dans le mauvais
  ordre.  pdftotext (Poppler) lit le même CMap de police qu'un navigateur PDF
  et produit du texte arabe dans l'ordre logique — comme un copier-coller.

Prérequis (WSL/Ubuntu) :
    sudo apt install poppler-utils

Zéro modèle IA, zéro téléchargement, ~5 MB RAM.
"""
import re
import subprocess
from loguru import logger

from ingestion.parser_dgi import ParsedDocument, Footnote

# ── Chiffres arabes-indiens → occidentaux ────────────────────────────────────
_AR_DIGIT_MAP = {
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
}


def _normalize_ar_digits(text: str) -> str:
    for ar, west in _AR_DIGIT_MAP.items():
        text = text.replace(ar, west)
    return text


# ── Caractères de contrôle BiDi ajoutés par pdftotext ────────────────────────
# pdftotext injecte ces marqueurs invisibles au début/fin de chaque run RTL.
# Ils apparaissent en début de ligne et cassent les regex ^-anchored du chunker.
_BIDI_CONTROLS = str.maketrans('', '', (
    '\u200e'  # LEFT-TO-RIGHT MARK
    '\u200f'  # RIGHT-TO-LEFT MARK
    '\u200b'  # ZERO WIDTH SPACE
    '\u200c'  # ZERO WIDTH NON-JOINER
    '\u200d'  # ZERO WIDTH JOINER
    '\u202a'  # LEFT-TO-RIGHT EMBEDDING
    '\u202b'  # RIGHT-TO-LEFT EMBEDDING  ← pdftotext en ajoute beaucoup
    '\u202c'  # POP DIRECTIONAL FORMATTING
    '\u202d'  # LEFT-TO-RIGHT OVERRIDE
    '\u202e'  # RIGHT-TO-LEFT OVERRIDE
    '\u2066'  # LEFT-TO-RIGHT ISOLATE
    '\u2067'  # RIGHT-TO-LEFT ISOLATE
    '\u2068'  # FIRST STRONG ISOLATE
    '\u2069'  # POP DIRECTIONAL ISOLATE
    '\ufeff'  # BYTE ORDER MARK
))


def _strip_bidi(text: str) -> str:
    """Supprime les caractères de contrôle BiDi ajoutés par pdftotext."""
    return text.translate(_BIDI_CONTROLS)


# ── Métadonnées ───────────────────────────────────────────────────────────────
_META_PATTERNS = {
    "theme":         r'الموضوع\s*:\s*(.+)',
    "fiche_num":     r'بطاقة\s+(?:وثائقية|توثيقية)\s*[-–]\s*(\d+)',
    "date_creation": r'تاريخ\s+(?:إعداد\s+)?البطاقة\s*:\s*(.+)',
    "date_maj":      r'تاريخ\s+(?:تحيين\s+البطاقة|التحديث)\s*:\s*(?:\n\s*)?([^\n]+)',
}


def _extract_metadata_ar(text: str) -> dict:
    metadata = {}
    for key, pattern in _META_PATTERNS.items():
        m = re.search(pattern, text)
        if m:
            metadata[key] = m.group(1).strip()
    return metadata


# ── Footnotes arabes ──────────────────────────────────────────────────────────
FOOTNOTE_LINE_PATTERN_AR = re.compile(
    r'^([٠-٩]+|\d+)\s+([^\d\-.\s][^\n]{9,})',
    re.MULTILINE,
)

LEGAL_REF_PATTERN_AR = re.compile(
    r'(?:'
    r'الفصل\s+(?:عدد\s+)?\d+[\w\s]*|'
    r'قانون\s+المالية\s+(?:التكميلي\s+)?لسنة\s+\d{4}|'
    r'المنشور\s+المشترك\s+\d+/\d+|'
    r'مجلة\s+معاليم\s+التسجيل|'
    r'مجلة\s+الضريبة\s+على\s+دخل|'
    r'المرسوم\s+عدد\s+\d+[\w\s]*|'
    r'الأمر\s+(?:الحكومي\s+)?عدد\s+\d+[\w\s]*|'
    r'القانون\s+عدد\s+\d+\s+لسنة\s+\d{4}'
    r')',
    re.UNICODE,
)


def _parse_footnote_text_ar(text: str, page_num: int) -> list:
    footnotes = []
    for match in FOOTNOTE_LINE_PATTERN_AR.finditer(text):
        num  = match.group(1).strip()
        note = match.group(2).strip()
        refs = LEGAL_REF_PATTERN_AR.findall(note)
        footnotes.append(Footnote(number=num, text=note,
                                  page_num=page_num, legal_refs=refs))
    return footnotes


# ── Extraction via pdftotext ──────────────────────────────────────────────────

def _run_pdftotext(filepath: str) -> str:
    """
    Appelle pdftotext (Poppler) et retourne le texte extrait.
    pdftotext lit le ToUnicode CMap de la police et restitue les caractères
    arabes dans l'ordre logique — identique au copier-coller dans un lecteur PDF.

    Installe si absent : sudo apt install poppler-utils
    """
    cmd = [
        'pdftotext',
        '-enc', 'UTF-8',   # sortie en UTF-8
        '-nopgbrk',        # pas de saut de page \f entre les pages
        filepath,
        '-',               # sortie sur stdout
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
        )
    except FileNotFoundError:
        raise RuntimeError(
            "pdftotext introuvable.\n"
            "Installe Poppler : sudo apt install poppler-utils"
        )

    if result.returncode != 0:
        logger.warning(f"pdftotext a retourné code {result.returncode} : {result.stderr.strip()}")

    return result.stdout


# ── Parser principal ──────────────────────────────────────────────────────────

def _strip_page_numbers(text: str) -> str:
    """
    Supprime les numéros de page isolés émis par pdftotext.
    Ces lignes (ex : "2", " 3 ") apparaissent entre les pages et créent
    de faux marqueurs de section qui coupent le texte inter-pages.
    On cible les lignes contenant uniquement 1-3 chiffres (numéros de page
    raisonnables), précédées/suivies de sauts de ligne.
    """
    # Ligne isolée = seulement des chiffres, entourée de \n
    text = re.sub(r'\n[ \t]*\d{1,3}[ \t]*\n', '\n', text)
    return text


def parse_fiche_ar(filepath: str) -> ParsedDocument:
    """
    Parse un document fiscal arabe (PDF) via pdftotext (Poppler).
    Retourne un ParsedDocument compatible avec chunker_ar.py.
    """
    logger.info(f"Parsing arabe (pdftotext) : {filepath}")

    raw_text = _run_pdftotext(filepath)

    if not raw_text.strip():
        logger.warning("pdftotext n'a rien extrait — PDF peut-être scanné ou protégé")

    raw_text = _normalize_ar_digits(raw_text)
    raw_text = _strip_bidi(raw_text)
    raw_text = _strip_page_numbers(raw_text)

    metadata  = _extract_metadata_ar(raw_text)
    footnotes = _parse_footnote_text_ar(raw_text, page_num=0)

    n_chars = len(raw_text)
    logger.success(
        f"OK (pdftotext) : {n_chars} chars | "
        f"{len(footnotes)} footnotes | "
        f"thème: {metadata.get('theme', 'N/A')}"
    )

    return ParsedDocument(
        raw_text=raw_text,
        enriched_text=raw_text,
        footnotes=footnotes,
        highlights=[],
        metadata=metadata,
    )
