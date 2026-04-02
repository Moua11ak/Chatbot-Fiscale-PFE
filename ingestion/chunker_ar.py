"""
Chunker pour les documents fiscaux arabes (DGI Tunisie).

Structure réelle des بطاقات DGI arabes (observée sur les PDFs) :
  - Niveau 1 (chapitre) : chiffres romains + texte arabe  →  I -  II-  III-
    (identique aux fiches françaises, mais le texte qui suit est arabe)
  - Niveau 2a (section) : plusieurs formats possibles selon la source :
      PyMuPDF (RTL artifact)  →  -1 تعريف   -2 الإحالات
      Tesseract (visuel)      →  1 -تعريف   2- الإحالات   1 تعريف (tiret parfois absent)
    _normalize_rtl_markers unifie tout en "-N text" avant d'appliquer PATTERN_NUM_AR.
  - Niveau 2b : lettre arabe + tiret/em-dash →  أ –  ب –  ج –
  - Bloc références : المراجع القانونية: ... مراجع الفقه الإداري: ...
  - Fallback : chunk unique si aucune section détectée

Source du texte : parser_ar.py (PyMuPDF + fallback Tesseract OCR).
"""
import re
from loguru import logger

from ingestion.metadata import ChunkMetadata, make_chunk_id, make_doc_id
from ingestion.parser_dgi import ParsedDocument


# ── Niveau 1 : chiffres romains (même base que chunker_dgi, élargi aux caractères arabes) ──
# Accepte "I -" (espace avant tiret) et "II-" (sans espace) car les deux apparaissent.
PATTERN_ROMAN_AR = re.compile(
    r'^((?:I{1,3}|IV|VI{0,3}|IX|X{1,3}|XI{1,3}|XIV|XV)\s*[.\-]\s*:?\s*'
    r'[\u0600-\u06FF\w][^\n]{2,})',
    re.MULTILINE,
)

# ── Niveau 2a : sections numérotées — unifié après _normalize_rtl_markers ────
# Après normalisation, les trois formes sont ramenées à "-N text" :
#   PyMuPDF   :  -1 تعريف         (déjà bon)
#   Tesseract :  1 -تعريف   →  -1 تعريف
#               1- تعريف   →  -1 تعريف
# Cas Tesseract sans tiret (tiret absent dans l'OCR) : capturé par l'alternative PATTERN_NUM_AR_NODASH.
PATTERN_NUM_AR = re.compile(
    r'^(-\d+\s+[\u0600-\u06FF][^\n]{2,})',
    re.MULTILINE | re.UNICODE,
)

# Alternative : "N arabictext" sans tiret (Tesseract supprime parfois le tiret).
# [^\S\n]+ = espace/tab mais PAS saut de ligne → évite de capturer un numéro de note
# seul sur sa ligne suivi de texte plusieurs lignes plus bas.
# Exige ≥ 10 caractères sur la même ligne pour éviter les faux-positifs.
PATTERN_NUM_AR_NODASH = re.compile(
    r'^(\d+[^\S\n]+[\u0600-\u06FF][^\n]{10,})',
    re.MULTILINE | re.UNICODE,
)

# ── Niveau 2c : §N / N. / N.N. + texte arabe (après normalisation) ──
PATTERN_PARA_AR = re.compile(
    r'^((?:§\s*\d+|\d+(?:\.\d+)*\.)\s+[\u0600-\u06FF][^\n]{2,})',
    re.MULTILINE | re.UNICODE,
)

# ── Niveau 2b : أ – / ب – / ج – (lettre arabe puis tiret/em-dash) ──
PATTERN_LETTER_AR = re.compile(
    r'^([أبجدهوزحط]\s*[–—\-]\s+[\u0600-\u06FF][^\n]{2,})',
    re.MULTILINE | re.UNICODE,
)

# ── Blocs références légales (traités comme sections) ─────────
PATTERN_LEGAL_REFS = re.compile(
    r'(المراجع\s+(?:القانونية|التشريعية|الضريبية))',
    re.UNICODE,
)

PATTERN_ADMIN_REFS = re.compile(
    r'(مراجع\s+الفقه)',
    re.UNICODE,
)

# ── Références légales arabes ─────────────────────────────────────────────────
LEGAL_REF_AR = re.compile(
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


def extract_legal_refs_ar(text: str) -> list:
    return list(set(LEGAL_REF_AR.findall(text)))


def _extend_label(label: str, content: str) -> str:
    """
    EasyOCR sometimes splits a section heading across two lines, e.g.:
      "-2 وجوبية\nالأصول أو النسخ الأصلية :"
    The pattern only captured the first line.  If the next line looks like
    a title continuation (short, Arabic-only, no section-marker prefix),
    append it to produce the full heading.
    """
    lines = content.split('\n')
    if len(lines) < 2:
        return label
    next_line = lines[1].strip()
    if (
        next_line
        and len(next_line) < 70
        and re.match(r'^[\u0600-\u06FF\s:،,.()\-]+$', next_line)
        and not re.match(r'^\d', next_line)
    ):
        return label + ' ' + next_line
    return label


def _normalize_rtl_markers(text: str) -> str:
    """
    Ramène tous les formats de marqueurs de section à la forme canonique "-N text"
    attendue par PATTERN_NUM_AR.

    Cas gérés :
      PyMuPDF (fragmenté) :  "1\\n-\\n text"   →  "-1 text"
      Tesseract (1 ligne)  :  "1 -text"         →  "-1 text"
                              "1- text"         →  "-1 text"
    """
    # PyMuPDF : "1\n-\n text" → "-1 text"
    text = re.sub(
        r'^(\d+)\n\s*[-–—]\s*\n\s*',
        r'-\1 ',
        text,
        flags=re.MULTILINE,
    )
    # Tesseract : "1 -text", "1- text", "1 -text" (sans espace après tiret) → "-1 text"
    text = re.sub(
        r'^(\d+)\s*[-–—]\s*(?=[\u0600-\u06FF])',
        r'-\1 ',
        text,
        flags=re.MULTILINE,
    )
    # Sous-sections lettres arabes : "أ\n–\n text" → "أ – text"
    text = re.sub(
        r'^([أبجدهوزحط])\n\s*[-–—]\s*\n\s*',
        r'\1 – ',
        text,
        flags=re.MULTILINE,
    )
    # Paragraphes §N : "§\n1\n text" → "§1 text"
    text = re.sub(
        r'^§\s*\n\s*(\d+)\s*\n\s*',
        r'§\1 ',
        text,
        flags=re.MULTILINE,
    )
    # Sous-sections N. fragmentées : "2\n.\n text" → "2. text"
    text = re.sub(
        r'^(\d+(?:\.\d+)*)\n\s*\.\s*\n\s*',
        r'\1. ',
        text,
        flags=re.MULTILINE,
    )
    return text


def detect_all_sections_ar(text: str) -> list:
    """
    Détecte tous les marqueurs hiérarchiques arabes triés par position.
    Retourne [(niveau, label, position), ...]
    """
    found = []
    seen = set()

    def add(level, match):
        pos = match.start()
        if pos not in seen:
            found.append((level, match.group(1).strip(), pos))
            seen.add(pos)

    for m in PATTERN_ROMAN_AR.finditer(text):
        add("roman", m)
    for m in PATTERN_NUM_AR.finditer(text):
        add("num", m)
    for m in PATTERN_NUM_AR_NODASH.finditer(text):
        add("num", m)   # Tesseract : tiret absent dans l'OCR
    for m in PATTERN_PARA_AR.finditer(text):
        add("para", m)
    for m in PATTERN_LETTER_AR.finditer(text):
        add("letter", m)
    for m in PATTERN_LEGAL_REFS.finditer(text):
        add("refs", m)
    for m in PATTERN_ADMIN_REFS.finditer(text):
        add("refs", m)

    return sorted(found, key=lambda x: x[2])


def chunk_fiche_ar(
    parsed_doc: ParsedDocument,
    doc_metadata: dict,
    min_chunk_length: int = 40,
) -> list:
    """
    Découpe un document fiscal arabe en chunks hiérarchiques.
    Même logique que chunk_fiche_dgi, patterns arabes adaptés à l'extraction RTL.
    """
    text   = _normalize_rtl_markers(parsed_doc.enriched_text)
    doc_id = make_doc_id(doc_metadata["source_file"])
    chunks = []
    counter = [0]

    def make_chunk(roman_label, section_label, level, content):
        if len(content.strip()) < min_chunk_length:
            return None
        counter[0] += 1
        cid = make_chunk_id(doc_id, section_label, counter[0])
        return ChunkMetadata(
            chunk_id=cid,
            doc_id=doc_id,
            source_file=doc_metadata["source_file"],
            doc_type=doc_metadata.get("doc_type", "fiche_dgi_ar"),
            title=doc_metadata.get(
                "title", parsed_doc.metadata.get("theme", "وثيقة ضريبية")
            ),
            chapitre=roman_label,
            section=section_label,
            article_num=level,
            text=content.strip(),
            date_publication=doc_metadata.get(
                "date_publication", parsed_doc.metadata.get("date_maj")
            ),
            references=extract_legal_refs_ar(content),
            langue="ar",
        )

    if not text.strip() or len(text.strip()) < min_chunk_length:
        logger.warning(f"Document arabe vide ou trop court : {doc_metadata['source_file']}")
        return []

    # 2. Détecter toutes les sections
    sections = detect_all_sections_ar(text)

    if not sections:
        logger.warning("Aucune section arabe détectée → fallback chunk unique")
        c = make_chunk(None, "الوثيقة كاملة", "fallback", text)
        if c:
            chunks.append(c)
        return chunks

    # Log structuré
    romans = [(l, lb) for l, lb, _ in sections if l == "roman"]
    subs   = [(l, lb) for l, lb, _ in sections if l != "roman"]
    logger.info(f"Sections : {len(romans)} romaines, {len(subs)} sous-sections")
    for lv, lb, _ in sections:
        logger.debug(f"  [{lv:8s}] {lb[:60]}")

    # 3. Chunking — même logique que chunk_fiche_dgi
    current_roman = None

    for i, (level, label, pos) in enumerate(sections):
        next_pos = sections[i + 1][2] if i + 1 < len(sections) else len(text)
        content  = text[pos:next_pos]
        label    = _extend_label(label, content)

        if level == "roman":
            current_roman = label
            # La section romaine a-t-elle un contenu direct avant la première sous-section ?
            next_is_sub = (i + 1 < len(sections) and sections[i + 1][0] != "roman")
            if not next_is_sub:
                c = make_chunk(label, label, "roman", content)
                if c:
                    chunks.append(c)
        elif level == "refs":
            c = make_chunk("المراجع", label, "refs", content)
            if c:
                chunks.append(c)
        else:
            c = make_chunk(current_roman, label, level, content)
            if c:
                chunks.append(c)

    if not chunks and text.strip():
        logger.warning("Aucun chunk retenu après filtrage, fallback document complet")
        chunks.append(ChunkMetadata(
            chunk_id=make_chunk_id(doc_id, "fallback", 1),
            doc_id=doc_id,
            source_file=doc_metadata["source_file"],
            doc_type=doc_metadata.get("doc_type", "fiche_dgi_ar"),
            title=doc_metadata.get(
                "title", parsed_doc.metadata.get("theme", "وثيقة ضريبية")
            ),
            chapitre=None,
            section="الوثيقة كاملة",
            article_num="fallback",
            text=text.strip(),
            date_publication=doc_metadata.get(
                "date_publication", parsed_doc.metadata.get("date_maj")
            ),
            references=extract_legal_refs_ar(text),
            langue="ar",
        ))

    logger.success(f"Chunking arabe terminé : {len(chunks)} chunks")
    return chunks
