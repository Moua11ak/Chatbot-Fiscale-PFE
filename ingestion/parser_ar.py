"""
Parser pour les documents fiscaux arabes (DGI Tunisie).
  - Extraction texte via EasyOCR (ar + fr) — modèle LSTM, meilleure précision arabe
  - EasyOCR retourne des bounding-boxes par région → blocs positionnés utilisables
    directement par detect_footnote_blocks (coordonnées y0/y1 en points PDF)
  - Détection footnotes par seuil vertical adaptatif (50 % / 72 % de hauteur de page)
  - Fusion footnotes inline : [ملاحظة قانونية: ...]
  - Extraction surlignages PDF
  - Retourne le même ParsedDocument pour compatibilité pipeline
"""
import io
import re

import fitz
import numpy as np
from loguru import logger
from PIL import Image

from ingestion.parser_dgi import (
    ParsedDocument,
    Footnote,
    SUPERSCRIPT_PATTERN,
    extract_highlights,
    detect_footnote_blocks,
    normalize_superscript,
)

# Sections de références structurées — ne pas traiter comme footnotes
_REFS_HEADER_RE = re.compile(
    r'المراجع\s+(?:القانونية|التشريعية|الضريبية)|مراجع\s+الفقه',
    re.UNICODE,
)

# ── Chiffres arabes-indiens → occidentaux ────────────────────────────────────
_AR_DIGIT_MAP = {
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
}


def _normalize_ar_digits(text: str) -> str:
    for ar, west in _AR_DIGIT_MAP.items():
        text = text.replace(ar, west)
    return text


# ── Patterns footnotes arabes ─────────────────────────────────────────────────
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

# ── Métadonnées ───────────────────────────────────────────────────────────────
_META_PATTERNS = {
    "theme":         r'الموضوع\s*:\s*(.+)',
    "fiche_num":     r'بطاقة\s+(?:وثائقية|توثيقية)\s*[-–]\s*(\d+)',
    "date_creation": r'تاريخ\s+(?:إعداد\s+)?البطاقة\s*:\s*(.+)',
    "date_maj":      r'تاريخ\s+(?:تحيين\s+البطاقة|التحديث)\s*:\s*(?:\n\s*)?([^\n]+)',
}

# ── Détection des vrais blocs footnotes ──────────────────────────────────────
# Matches un bloc qui commence par un numéro (converti en occidental) puis un
# caractère qui n'est pas un tiret/point/espace — c'est-à-dire un vrai début
# de note de bas de page.  Les en-têtes de section ("2 -وجوبية...") échouent
# ce test car ils commencent par "-" après le numéro.
_ACTUAL_FN_BLOCK_RE = re.compile(
    r'^([٠-٩0-9]+)\s+[^\d\-.\s\u200f\u200e]',
    re.UNICODE,
)

# ── EasyOCR singleton ─────────────────────────────────────────────────────────
_OCR_DPI    = 200
_OCR_READER = None


def _get_reader():
    """Charge EasyOCR une seule fois (long au premier appel)."""
    global _OCR_READER
    if _OCR_READER is None:
        import easyocr
        logger.info("Chargement EasyOCR (ar + fr)…")
        _OCR_READER = easyocr.Reader(['ar', 'en'], gpu=False, verbose=False)
        logger.info("EasyOCR prêt.")
    return _OCR_READER


# ── Extraction principale ─────────────────────────────────────────────────────

def _extract_page_blocks(page) -> list:
    """
    Extrait les blocs texte d'une page via EasyOCR.

    EasyOCR détecte des régions de texte avec bounding-boxes précises →
    chaque région devient un bloc {text, y0, y1, x0} en coordonnées PDF (points),
    triés top→bottom pour que detect_footnote_blocks fonctionne correctement.

    Confidence minimum : 0.2  (bas volontairement — le texte arabe faiblement
    contrasté peut avoir des scores modestes mais rester lisible).
    """
    pix   = page.get_pixmap(dpi=_OCR_DPI)
    img   = Image.open(io.BytesIO(pix.tobytes("png")))
    arr   = np.array(img)

    # Facteurs pixels → points PDF
    sy = page.rect.height / pix.height
    sx = page.rect.width  / pix.width

    reader  = _get_reader()
    results = reader.readtext(arr, detail=1, paragraph=False)
    # results : [([[x1,y1],[x2,y1],[x2,y2],[x1,y2]], "text", confidence), ...]

    blocks = []
    for bbox, text, conf in results:
        if conf < 0.2 or not text.strip():
            continue
        y0 = min(p[1] for p in bbox) * sy
        y1 = max(p[1] for p in bbox) * sy
        x0 = min(p[0] for p in bbox) * sx
        blocks.append({"text": text.strip(), "y0": y0, "y1": y1, "x0": x0})

    if not blocks:
        logger.warning(f"EasyOCR : aucun texte extrait (page rect={page.rect})")

    return sorted(blocks, key=lambda b: b["y0"])


# ── Footnotes ─────────────────────────────────────────────────────────────────

def _parse_footnote_text_ar(text: str, page_num: int) -> list:
    footnotes = []
    normalized = _normalize_ar_digits(normalize_superscript(text))
    for match in FOOTNOTE_LINE_PATTERN_AR.finditer(normalized):
        num  = match.group(1).strip()
        note = match.group(2).strip()
        refs = LEGAL_REF_PATTERN_AR.findall(note)
        footnotes.append(Footnote(number=num, text=note,
                                  page_num=page_num, legal_refs=refs))
    return footnotes


def _merge_footnotes_inline_ar(main_text: str, footnotes: list) -> str:
    if not footnotes:
        return main_text

    fn_dict = {fn.number: fn for fn in footnotes}

    def replace_sup(match):
        raw = match.group(1)
        if match.start() > 0 and main_text[match.start() - 1].isdigit():
            return ""
        num = normalize_superscript(raw)
        if num in fn_dict:
            fn = fn_dict[num]
            refs = f" [{', '.join(fn.legal_refs)}]" if fn.legal_refs else ""
            return f" [ملاحظة قانونية{refs}: {fn.text}]"
        return raw

    return SUPERSCRIPT_PATTERN.sub(replace_sup, main_text)


# ── Métadonnées ───────────────────────────────────────────────────────────────

def _extract_metadata_ar(first_page_text: str) -> dict:
    metadata = {}
    for key, pattern in _META_PATTERNS.items():
        m = re.search(pattern, first_page_text)
        if m:
            metadata[key] = m.group(1).strip()
    return metadata


# ── Parser principal ──────────────────────────────────────────────────────────

def parse_fiche_ar(filepath: str) -> ParsedDocument:
    """
    Parse un document fiscal arabe (PDF) via EasyOCR.
    Retourne un ParsedDocument compatible avec le reste du pipeline.
    """
    logger.info(f"Parsing arabe (EasyOCR) : {filepath}")

    doc         = fitz.open(filepath)
    page_height = doc[0].rect.height

    all_main_text  = []
    all_footnotes  = []
    all_highlights = extract_highlights(doc)

    for page_num, page in enumerate(doc):
        blocks = _extract_page_blocks(page)
        main_blocks, foot_blocks = detect_footnote_blocks(blocks, page_height)

        # Récupère المراجع القانونية / مراجع الفقه classés à tort en footnotes.
        _REAL_FN_RE = re.compile(r'^(\d+|[¹²³⁴⁵⁶⁷⁸⁹⁰]+)\s+\S')
        if any(_REFS_HEADER_RE.search(b["text"]) for b in foot_blocks):
            real_fn_idx = next(
                (i for i, b in enumerate(foot_blocks) if _REAL_FN_RE.match(b["text"])),
                len(foot_blocks),
            )
            refs_rescued = foot_blocks[:real_fn_idx]
            foot_blocks  = foot_blocks[real_fn_idx:]
            main_blocks  = sorted(main_blocks + refs_rescued, key=lambda b: b["y0"])

        # Parse footnotes first so we know which foot_blocks are real footnotes.
        foot_text      = "\n".join(b["text"] for b in foot_blocks)
        page_footnotes = _parse_footnote_text_ar(foot_text, page_num)
        all_footnotes.extend(page_footnotes)

        # Rescue foot_blocks that were NOT parsed as actual footnotes.
        # Root cause: detect_footnote_blocks uses "^\d+\s+\S" to locate the
        # footnote zone, which also matches section headings like "2 -وجوبية...".
        # Any block that doesn't correspond to a real footnote number belongs in
        # the main text (e.g. section headings, body paragraphs near page bottom).
        if foot_blocks:
            if not page_footnotes:
                # No real footnotes on this page → everything was misclassified.
                main_blocks = sorted(main_blocks + foot_blocks, key=lambda b: b["y0"])
            else:
                fn_numbers = {fn.number for fn in page_footnotes}
                rescued, kept = [], []
                for b in foot_blocks:
                    norm = _normalize_ar_digits(b["text"])
                    m    = _ACTUAL_FN_BLOCK_RE.match(norm)
                    if m and m.group(1) in fn_numbers:
                        kept.append(b)
                    else:
                        rescued.append(b)
                if rescued:
                    main_blocks = sorted(main_blocks + rescued, key=lambda b: b["y0"])

        all_main_text.append("\n".join(b["text"] for b in main_blocks))

    raw_text      = "\n\n".join(all_main_text)
    metadata      = _extract_metadata_ar(all_main_text[0] if all_main_text else "")
    enriched_text = _merge_footnotes_inline_ar(raw_text, all_footnotes)

    doc.close()

    logger.success(
        f"OK (arabe/EasyOCR) : {len(all_main_text)} pages | "
        f"{len(all_footnotes)} footnotes | "
        f"{len(all_highlights)} surlignages | "
        f"thème: {metadata.get('theme', 'N/A')}"
    )

    return ParsedDocument(
        raw_text=raw_text,
        enriched_text=enriched_text,
        footnotes=all_footnotes,
        highlights=all_highlights,
        metadata=metadata,
    )
