"""
Parser spécialisé pour les Fiches Documentaires DGI. v3
Fix : threshold adaptatif pour capturer les footnotes mi-page
"""
import re
import fitz
from dataclasses import dataclass, field
from typing import Optional
from loguru import logger

SUPERSCRIPT_MAP = {
    '⁰':'0','¹':'1','²':'2','³':'3','⁴':'4',
    '⁵':'5','⁶':'6','⁷':'7','⁸':'8','⁹':'9'
}

# Lookbehind négatif : ignore ² précédé de 'm' (m², km²) uniquement.
# On garde les superscripts après des chiffres (ex: 25¹ = note de bas de page).
SUPERSCRIPT_PATTERN = re.compile(r'(?<!m)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)')

# Artefact d'encodage PDF : certaines polices produisent ',1' au lieu de '¹'
COMMA_SUPERSCRIPT_PATTERN = re.compile(r'(?<=\w),(\d+)(?=[\s.,;:!?()\[\]]|$)')

# Footnote : ligne commençant par chiffre(s) suivi de texte suffisant.
# \s* : Word OCR produit parfois '⁶Ce texte' sans espace après le numéro.
# [^.\-\s] : exclut '.' et '-' pour ne pas capturer les en-têtes de section (1- ..., 1. ...).
FOOTNOTE_LINE_PATTERN = re.compile(
    r'^([¹²³⁴⁵⁶⁷⁸⁹⁰]+|\d+)\s*([^.\-\s].{9,})',
    re.MULTILINE
)

LEGAL_REF_PATTERN = re.compile(
    r'(?:'
    r'art(?:icle)?\.?\s*\d+[\w\s]*(?:du\s+\w+)?|'
    r'LF(?:C)?\s*\d{4}|'
    r'loi\s+(?:de\s+finances\s+)?(?:complémentaire\s+)?\d{4}|'
    r'NC\s+\d+/\d+|'
    r'décret[- ]loi\s+n°[\d-]+'
    r')',
    re.IGNORECASE
)


@dataclass
class HighlightAnnotation:
    page_num: int
    color: tuple
    color_hex: str
    text: str
    rect: tuple


@dataclass
class Footnote:
    number: str
    text: str
    page_num: int
    color_hex: Optional[str] = None
    legal_refs: list = field(default_factory=list)


@dataclass
class ParsedDocument:
    raw_text: str
    enriched_text: str
    footnotes: list
    highlights: list
    metadata: dict


def rgb_to_hex(r, g, b):
    return "#{:02x}{:02x}{:02x}".format(int(r*255), int(g*255), int(b*255))


def normalize_superscript(text: str) -> str:
    for sup, digit in SUPERSCRIPT_MAP.items():
        text = text.replace(sup, digit)
    return text


def fix_comma_superscripts(text: str) -> str:
    """Corrige l'artefact PDF où '¹' est extrait comme ',1'.
    Ne touche que les séquences ',digit' attachées à un mot, suivies d'un délimiteur."""
    inv_map = {v: k for k, v in SUPERSCRIPT_MAP.items()}
    def replace(m):
        return ''.join(inv_map.get(d, d) for d in m.group(1))
    return COMMA_SUPERSCRIPT_PATTERN.sub(replace, text)


def extract_highlights(doc) -> list:
    highlights = []
    for page_num, page in enumerate(doc):
        for annot in page.annots():
            if annot.type[0] == 8:
                color = annot.colors.get("stroke") or annot.colors.get("fill")
                if color:
                    r, g, b = color
                    highlighted_text = page.get_textbox(annot.rect).strip()
                    if highlighted_text:
                        highlights.append(HighlightAnnotation(
                            page_num=page_num,
                            color=(r, g, b),
                            color_hex=rgb_to_hex(r, g, b),
                            text=highlighted_text,
                            rect=(annot.rect.x0, annot.rect.y0,
                                  annot.rect.x1, annot.rect.y1)
                        ))
    return highlights


def extract_text_via_ocr(page) -> str:
    """OCR fallback : rendu pixmap → pytesseract (français)."""
    try:
        import pytesseract
        from PIL import Image
        import io
        pix = page.get_pixmap(dpi=300)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        text = pytesseract.image_to_string(img, lang="fra", config="--psm 1")
        return text
    except Exception as e:
        logger.warning(f"OCR fallback échoué : {e}")
        return ""


def extract_page_text_blocks(page) -> list:
    blocks = []
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, text, block_no, block_type = block
        if block_type == 0 and text.strip():
            blocks.append({"text": text.strip(), "y0": y0, "y1": y1, "x0": x0})

    # Fallback OCR si aucun bloc texte détecté (PDF scanné ou flux corrompu)
    if not blocks:
        logger.warning(f"Aucun bloc texte détecté — tentative OCR")
        ocr_text = extract_text_via_ocr(page)
        if ocr_text.strip():
            # OCR produit un texte plat ; on crée un pseudo-bloc couvrant la page
            blocks.append({
                "text": ocr_text.strip(),
                "y0": 0,
                "y1": page.rect.height,
                "x0": 0,
            })

    return sorted(blocks, key=lambda b: b["y0"])


def detect_footnote_blocks(blocks: list, page_height: float) -> tuple:
    """
    v3 : détection adaptative des footnotes.
    Une footnote est un bloc court commençant par un chiffre,
    situé dans la moitié inférieure de la page ET précédé d'un filet horizontal
    (séparateur typique entre corps et notes).
    
    Fallback : seuil à 72% si aucun bloc footnote-like détecté au-dessus.
    """
    FOOTNOTE_START = re.compile(r'^(\d+|[¹²³⁴⁵⁶⁷⁸⁹⁰]+)\s+\S')
    lower_half = page_height * 0.50
    cutoff_72  = page_height * 0.72

    # Chercher le premier bloc dans la moitié inférieure qui ressemble à une footnote
    first_fn_y = None
    for b in blocks:
        if b["y0"] >= lower_half and FOOTNOTE_START.match(b["text"]):
            first_fn_y = b["y0"]
            break

    if first_fn_y is not None:
        # Couper juste avant le premier bloc footnote
        cutoff = first_fn_y - 2
    else:
        cutoff = cutoff_72

    main = [b for b in blocks if b["y0"] < cutoff]
    foot = [b for b in blocks if b["y0"] >= cutoff]
    return main, foot


def parse_footnote_text(text: str, page_num: int) -> list:
    footnotes = []
    normalized = normalize_superscript(text)
    for match in FOOTNOTE_LINE_PATTERN.finditer(normalized):
        num  = match.group(1).strip()
        note = match.group(2).strip()
        refs = LEGAL_REF_PATTERN.findall(note)
        footnotes.append(Footnote(number=num, text=note,
                                  page_num=page_num, legal_refs=refs))
    return footnotes


def merge_footnotes_inline(main_text: str, footnotes: list) -> str:
    if not footnotes:
        return main_text
    main_text = fix_comma_superscripts(main_text)
    fn_dict = {fn.number: fn for fn in footnotes}

    def replace_sup(match):
        raw = match.group(1)
        # Drop superscript silently when it follows a digit (e.g. 25¹ → 25)
        if match.start() > 0 and main_text[match.start() - 1].isdigit():
            return ""
        num = normalize_superscript(raw)
        if num in fn_dict:
            fn = fn_dict[num]
            refs = f" [{', '.join(fn.legal_refs)}]" if fn.legal_refs else ""
            return f" [NOTE LÉGALE{refs}: {fn.text}]"
        return raw

    return SUPERSCRIPT_PATTERN.sub(replace_sup, main_text)


def extract_fiche_metadata(first_page_text: str) -> dict:
    metadata = {}
    patterns = {
        "theme":         r'THEME\s*:\s*(.+)',
        "fiche_num":     r'FICHE DOCUMENTAIRE\s*[-–]\s*(\d+)\s*[-–]',
        "date_creation": r'Date de la fiche\s*:\s*(.+)',
        "date_maj":      r'Date de mise à jour\s*:\s*(.+)',
        "redacteur":     r'Nom du rédacteur\s*:\s*(.+)',
        "viseur":        r'Nom du Viseur\s*:\s*(.+)',
    }
    for key, pattern in patterns.items():
        m = re.search(pattern, first_page_text, re.IGNORECASE)
        if m:
            metadata[key] = m.group(1).strip()
    return metadata


def extract_text_from_docx(docx_path: str) -> tuple:
    """
    Extrait le texte d'un DOCX produit par Word OCR.

    - Les runs en exposant (superscript) sont convertis en caractères unicode ¹²³
      pour rester compatibles avec merge_footnotes_inline.
    - Les paragraphes correspondant à FOOTNOTE_LINE_PATTERN sont isolés comme footnotes.
    Retourne (main_text, footnotes).
    """
    from docx import Document as DocxDocument

    doc = DocxDocument(docx_path)
    inv_sup = {v: k for k, v in SUPERSCRIPT_MAP.items()}

    paragraphs = []
    for para in doc.paragraphs:
        para_str = ""
        for run in para.runs:
            text = run.text
            if run.font.superscript is True and text.strip().isdigit():
                text = "".join(inv_sup.get(c, c) for c in text)
            para_str += text
        if para_str.strip():
            paragraphs.append(para_str)

    main_lines, foot_lines = [], []
    for para in paragraphs:
        if FOOTNOTE_LINE_PATTERN.match(para):
            foot_lines.append(para)
        else:
            main_lines.append(para)

    main_text = "\n".join(main_lines)
    footnotes = parse_footnote_text("\n".join(foot_lines), page_num=0)
    return main_text, footnotes


def _parse_via_docx(filepath: str) -> ParsedDocument:
    """Chemin DOCX : Word OCR → python-docx → ParsedDocument."""
    from ingestion.pdf_to_docx import get_cached_docx, convert_pdf_to_docx_via_word

    docx_path = get_cached_docx(filepath) or convert_pdf_to_docx_via_word(filepath)
    main_text, footnotes = extract_text_from_docx(docx_path)
    metadata = extract_fiche_metadata(main_text)
    enriched_text = merge_footnotes_inline(main_text, footnotes)

    logger.success(
        f"OK (Word OCR) : {len(footnotes)} footnotes, "
        f"thème: {metadata.get('theme', 'N/A')}"
    )
    return ParsedDocument(
        raw_text=main_text,
        enriched_text=enriched_text,
        footnotes=footnotes,
        highlights=[],   # annotations PDF non disponibles via OCR
        metadata=metadata,
    )


def _parse_via_pymupdf(filepath: str) -> ParsedDocument:
    """Chemin PyMuPDF (fallback) : extraction texte native."""
    doc = fitz.open(filepath)
    page_height = doc[0].rect.height

    all_main_text = []
    all_footnotes = []
    all_highlights = extract_highlights(doc)

    for page_num, page in enumerate(doc):
        blocks = extract_page_text_blocks(page)
        main_blocks, foot_blocks = detect_footnote_blocks(blocks, page_height)

        all_main_text.append("\n".join(b["text"] for b in main_blocks))

        foot_text = "\n".join(b["text"] for b in foot_blocks)
        all_footnotes.extend(parse_footnote_text(foot_text, page_num))

    raw_text      = "\n\n".join(all_main_text)
    metadata      = extract_fiche_metadata(all_main_text[0] if all_main_text else "")
    enriched_text = merge_footnotes_inline(raw_text, all_footnotes)

    doc.close()
    logger.success(
        f"OK (PyMuPDF) : {len(all_footnotes)} footnotes, "
        f"{len(all_highlights)} surlignages, "
        f"thème: {metadata.get('theme', 'N/A')}"
    )
    return ParsedDocument(
        raw_text=raw_text,
        enriched_text=enriched_text,
        footnotes=all_footnotes,
        highlights=all_highlights,
        metadata=metadata,
    )


def parse_fiche_dgi(filepath: str) -> ParsedDocument:
    logger.info(f"Parsing : {filepath}")
    return _parse_via_pymupdf(filepath)