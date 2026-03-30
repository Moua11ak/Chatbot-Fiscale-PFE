"""
Chunker pour les documents fiscaux arabes (DGI Tunisie).

Structure réelle des bطاقات DGI arabes (observée sur les PDFs) :
  - Niveau 1 (chapitre) : chiffres romains + texte arabe  →  I -  II-  III-
    (identique aux fiches françaises, mais le texte qui suit est arabe)
  - Niveau 2a (section) : tiret AVANT le numéro (artefact RTL) →  -1 تعريف  -2 الإحالات
  - Niveau 2b : lettre arabe + tiret/em-dash →  أ –  ب –  ج –
  - Bloc références : المراجع القانونية: ... مراجع الفقه الإداري: ...
  - Fallback : chunk unique si aucune section détectée
"""
import re
from loguru import logger

from ingestion.metadata import ChunkMetadata, make_chunk_id, make_doc_id
from ingestion.parser_dgi import ParsedDocument


# ── Niveau 1 : chiffres romains (même base que chunker_dgi, élargi aux caractères arabes) ──
# Accepte "I -" (espace avant tiret) et "II-" (sans espace) car les deux apparaissent.
PATTERN_ROMAN_AR = re.compile(
    r'^((?:I{1,3}|IV|VI{0,3}|IX|X{1,3}|XI{1,3}|XIV|XV)\s*[.\-]\s+'
    r'[\u0600-\u06FF\w][^\n]{2,})',
    re.MULTILINE,
)

# ── Niveau 2a : extraction RTL → le tiret est AVANT le numéro : "-1 تعريف" ──
# Exclut "- القانون عدد..." (tiret sans numéro = puce) et "- 2 %" (espace entre tiret et chiffre).
PATTERN_NUM_AR = re.compile(
    r'^(-\d+\s+[\u0600-\u06FF][^\n]{2,})',
    re.MULTILINE | re.UNICODE,
)

# ── Niveau 2b : أ – / ب – / ج – (lettre arabe puis tiret/em-dash) ──
PATTERN_LETTER_AR = re.compile(
    r'^([أبجدهوزحط]\s*[–—\-]\s+[\u0600-\u06FF][^\n]{2,})',
    re.MULTILINE | re.UNICODE,
)

# ── Blocs références légales ──────────────────────────────────────────────────
# المراجع القانونية → jusqu'à مراجع الفقه الإداري, premier I–, ou fin de document
LEGAL_REFS_BLOCK_AR = re.compile(
    r'(المراجع\s+(?:القانونية|التشريعية|الضريبية)[^\n]*(?:\n|.)+?)'
    r'(?=مراجع\s+الفقه|(?:I{1,3}|IV|VI{0,3}|IX|X{1,3})\s*[\s.\-]|\Z)',
    re.DOTALL | re.UNICODE,
)

# مراجع الفقه الإداري → jusqu'à premier I– ou fin de document
ADMIN_REFS_BLOCK_AR = re.compile(
    r'(مراجع\s+الفقه[^\n]*(?:\n|.)+?)'
    r'(?=(?:I{1,3}|IV|VI{0,3}|IX|X{1,3})\s*[\s.\-]|\Z)',
    re.DOTALL | re.UNICODE,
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


def _normalize_rtl_markers(text: str) -> str:
    """
    Normalise les artefacts d'extraction RTL où PyMuPDF fragmente les marqueurs
    de sections sur plusieurs lignes.

    PyMuPDF extrait "1- تعريف" (visuellement) comme :
        1
        -
         تعريف...
    On les réunit en "-1 تعريف" pour que PATTERN_NUM_AR puisse les détecter.

    Idem pour les lettres arabes : "أ\n–\n نظام" → "أ – نظام".
    """
    # Sous-sections numérotées RTL : "1\n-\n text" → "-1 text"
    text = re.sub(
        r'^(\d+)\n\s*[-–—]\s*\n\s*',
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
    for m in PATTERN_LETTER_AR.finditer(text):
        add("letter", m)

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

    # 1. Blocs de références légales (présents dans certains documents, absents dans d'autres)
    for pattern, label in [
        (LEGAL_REFS_BLOCK_AR, "المراجع القانونية"),
        (ADMIN_REFS_BLOCK_AR, "مراجع الفقه الإداري"),
    ]:
        m = pattern.search(text)
        if m:
            c = make_chunk("المراجع", label, "refs", m.group(1).strip())
            if c:
                chunks.append(c)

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

        if level == "roman":
            current_roman = label
            # La section romaine a-t-elle un contenu direct avant la première sous-section ?
            next_is_sub = (i + 1 < len(sections) and sections[i + 1][0] != "roman")
            if not next_is_sub:
                c = make_chunk(label, label, "roman", content)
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
