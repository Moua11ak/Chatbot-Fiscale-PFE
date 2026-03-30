"""
Parser pour les documents fiscaux arabes (DGI Tunisie).
Structure identique à parser_dgi.py :
  - Extraction texte via PyMuPDF (fallback OCR Tesseract ara+fra)
  - Détection footnotes par seuil vertical adaptatif (50 % / 72 % de hauteur de page)
  - Fusion footnotes inline : [ملاحظة قانونية: ...]
  - Extraction surlignages PDF
  - Retourne le même ParsedDocument pour compatibilité pipeline
"""
import re
import fitz
from loguru import logger

# Sections de références structurées — ne pas traiter comme footnotes
_REFS_HEADER_RE = re.compile(
    r'المراجع\s+(?:القانونية|التشريعية|الضريبية)|مراجع\s+الفقه',
    re.UNICODE,
)

from ingestion.parser_dgi import (
    ParsedDocument,
    Footnote,
    SUPERSCRIPT_PATTERN,
    extract_highlights,
    detect_footnote_blocks,
    normalize_superscript,
)

# ── Chiffres arabes-indiens → occidentaux ────────────────────────────────────
_AR_DIGIT_MAP = {
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
}


def _normalize_ar_digits(text: str) -> str:
    """Remplace les chiffres arabes-indiens par leurs équivalents occidentaux."""
    for ar, west in _AR_DIGIT_MAP.items():
        text = text.replace(ar, west)
    return text


# ── Patterns footnotes arabes ─────────────────────────────────────────────────
# Ligne commençant par chiffres (occidental ou arabe-indien) suivie de texte suffisant.
# Les footnotes arabes peuvent commencer par le numéro seul (après normalisation des superscripts)
FOOTNOTE_LINE_PATTERN_AR = re.compile(
    r'^([٠-٩]+|\d+)\s+([^\d\-.\s][^\n]{9,})',
    re.MULTILINE,
)

# Références légales arabes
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

# ── Métadonnées : accepte les variantes orthographiques réelles du DGI ────────
# Ex : "بطاقة توثيقية - 03 -" (توثيقية et non وثائقية)
# Ex : "تاريخ تحيين البطاقة" (تحيين = mise à jour)
_META_PATTERNS = {
    "theme":         r'الموضوع\s*:\s*(.+)',
    "fiche_num":     r'بطاقة\s+(?:وثائقية|توثيقية)\s*[-–]\s*(\d+)',
    "date_creation": r'تاريخ\s+(?:إعداد\s+)?البطاقة\s*:\s*(.+)',
    "date_maj":      r'تاريخ\s+(?:تحيين\s+البطاقة|التحديث)\s*:\s*(?:\n\s*)?([^\n]+)',
}


# ── Extraction de blocs avec fallback OCR ────────────────────────────────────

def _extract_text_via_ocr_ar(page) -> str:
    """OCR fallback pour pages arabes scannées — Tesseract lang=ara+fra."""
    try:
        import pytesseract
        from PIL import Image
        import io
        pix = page.get_pixmap(dpi=300)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        text = pytesseract.image_to_string(img, lang="ara+fra", config="--psm 1")
        return text
    except Exception as e:
        logger.warning(f"OCR arabe échoué : {e}")
        return ""


def _extract_page_blocks(page) -> list:
    """Extrait les blocs texte d'une page avec fallback OCR."""
    blocks = []
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, text, block_no, block_type = block
        if block_type == 0 and text.strip():
            blocks.append({"text": text.strip(), "y0": y0, "y1": y1, "x0": x0})

    if not blocks:
        logger.warning("Aucun bloc texte — tentative OCR arabe")
        ocr_text = _extract_text_via_ocr_ar(page)
        if ocr_text.strip():
            blocks.append({
                "text": ocr_text.strip(),
                "y0": 0,
                "y1": page.rect.height,
                "x0": 0,
            })

    return sorted(blocks, key=lambda b: b["y0"])


# ── Footnotes ─────────────────────────────────────────────────────────────────

def _parse_footnote_text_ar(text: str, page_num: int) -> list:
    """Parse les lignes de footnotes arabes (même logique que le français)."""
    footnotes = []
    # Normalise : chiffres arabes-indiens + superscripts unicode → chiffres occidentaux
    normalized = _normalize_ar_digits(normalize_superscript(text))
    for match in FOOTNOTE_LINE_PATTERN_AR.finditer(normalized):
        num  = match.group(1).strip()
        note = match.group(2).strip()
        refs = LEGAL_REF_PATTERN_AR.findall(note)
        footnotes.append(Footnote(number=num, text=note,
                                  page_num=page_num, legal_refs=refs))
    return footnotes


def _merge_footnotes_inline_ar(main_text: str, footnotes: list) -> str:
    """
    Fusionne les footnotes arabes dans le texte principal.
    Même mécanique que le français : détecte les superscripts ¹²³
    et les remplace par [ملاحظة قانونية: texte de la note].
    """
    if not footnotes:
        return main_text

    fn_dict = {fn.number: fn for fn in footnotes}

    def replace_sup(match):
        raw = match.group(1)
        # Ignore superscript collé à un chiffre (ex: 25¹ → 25, pas une note)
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
    """Extrait les métadonnées depuis la première page (patterns arabes)."""
    metadata = {}
    for key, pattern in _META_PATTERNS.items():
        m = re.search(pattern, first_page_text)
        if m:
            metadata[key] = m.group(1).strip()
    return metadata


# ── Parser principal ──────────────────────────────────────────────────────────

def parse_fiche_ar(filepath: str) -> ParsedDocument:
    """
    Parse un document fiscal arabe (PDF).
    Retourne un ParsedDocument compatible avec le reste du pipeline.
    Footnotes détectées par seuil vertical adaptatif, fusionnées inline.
    """
    logger.info(f"Parsing arabe : {filepath}")

    doc = fitz.open(filepath)
    page_height = doc[0].rect.height

    all_main_text = []
    all_footnotes = []
    all_highlights = extract_highlights(doc)

    for page_num, page in enumerate(doc):
        blocks = _extract_page_blocks(page)
        main_blocks, foot_blocks = detect_footnote_blocks(blocks, page_height)

        # Récupère المراجع القانونية / مراجع الفقه الإداري classés à tort en footnotes.
        # Dès qu'un de ces en-têtes apparaît dans foot_blocks, on remonte TOUS les blocs
        # qui le précèdent jusqu'au premier vrai bloc footnote (commence par un chiffre).
        _REAL_FN_RE = re.compile(r'^(\d+|[¹²³⁴⁵⁶⁷⁸⁹⁰]+)\s+\S')
        if any(_REFS_HEADER_RE.search(b["text"]) for b in foot_blocks):
            real_fn_idx = next(
                (i for i, b in enumerate(foot_blocks) if _REAL_FN_RE.match(b["text"])),
                len(foot_blocks),
            )
            refs_rescued = foot_blocks[:real_fn_idx]
            foot_blocks  = foot_blocks[real_fn_idx:]
            main_blocks  = sorted(main_blocks + refs_rescued, key=lambda b: b["y0"])

        all_main_text.append("\n".join(b["text"] for b in main_blocks))

        foot_text = "\n".join(b["text"] for b in foot_blocks)
        all_footnotes.extend(_parse_footnote_text_ar(foot_text, page_num))

    raw_text      = "\n\n".join(all_main_text)
    metadata      = _extract_metadata_ar(all_main_text[0] if all_main_text else "")
    enriched_text = _merge_footnotes_inline_ar(raw_text, all_footnotes)

    doc.close()

    logger.success(
        f"OK (arabe) : {len(all_main_text)} pages | "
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
