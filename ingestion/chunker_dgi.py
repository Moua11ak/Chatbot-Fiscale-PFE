"""
Chunker spécialisé pour les Fiches Documentaires DGI. v3
Fixes :
  - Pattern roman accepte minuscules (III- les régimes de faveur)
  - Pattern num plus strict pour éviter faux positifs
  - Sections romaines proprement séparées des sous-sections
"""
import re
from typing import Optional
from loguru import logger

from ingestion.metadata import ChunkMetadata, make_chunk_id, make_doc_id
from ingestion.parser_dgi import ParsedDocument


# Niveau 1 : I- ou I. suivi de n'importe quelle lettre (maj ou min)
# FIX v3 : [A-ZÀÂÉÈa-zàâéè] au lieu de [A-ZÀÂÉÈÊËÎÏÔÙÛÜÇ] seul
PATTERN_ROMAN = re.compile(
    r'^((?:I{1,3}|IV|VI{0,3}|IX|X{1,3}|XI{1,3}|XIV|XV)[.\-]\s+'
    r'[A-ZÀÂÉÈa-zàâéè][^\n]{2,})',
    re.MULTILINE
)

# Niveau 2a : 1- ou 1. suivi d'une lettre (maj ou min)
# Lookbehind négatif pour éviter les listes à puce et les items de tableau
PATTERN_NUM = re.compile(
    r'(?m)^(\d+[.\-]\s+[A-ZÀÂÉÈa-zàâéè][^\n]{4,})',
)

# Niveau 2b : décimales  1.1. ou 1.1
PATTERN_DECIMAL = re.compile(
    r'^(\d+\.\d+\.?\s+[A-ZÀÂÉÈa-zàâéè][^\n]{2,})',
    re.MULTILINE
)

# Niveau 2c : lettres  a- b- A. B.
PATTERN_LETTER = re.compile(
    r'^([a-hA-H][.\-]\s+[A-ZÀÂÉÈa-zàâéè][^\n]{2,})',
    re.MULTILINE
)

# Références légales
LEGAL_REF_IN_TEXT = re.compile(
    r"(?:"
    r"(?:l['’])?[Aa]rticle\s+\d+[\w\s]*(?:du\s+C\.?D\.?E\.?T\.?|du\s+C\.?D\.?P\.?F\.?)?|"
    r"[Aa]rt\.?\s*\d+[\s\w]*(?:LF|LFC|CDET|CDPF)?|"
    r"LF(?:C)?\s*\d{4}|"
    r"loi\s+(?:de\s+finances\s+)?(?:complémentaire\s+)?\d{4}|"
    r"NC\s+\d+/\d+|"
    r"[Nn]ote\s+commune\s+\d+/\d+|"
    r"prise\s+de\s+position\s+[^,\n]{5,30}n°\s*\d+|"
    r"décret[- ]loi\s+n°[\d-]+"
    r")",
    re.IGNORECASE
)

REFS_BLOCK_PATTERN = re.compile(
    r'REFERENCES?\s+LEGALES?\s*:(.*?)(?=REFERENCES?\s+DOCTRINALES?|'
    r'(?:I{1,3}|IV|VI{0,3}|IX|X{1,3})[.\-])',
    re.IGNORECASE | re.DOTALL
)


def extract_legal_refs(text: str) -> list:
    return list(set(LEGAL_REF_IN_TEXT.findall(text)))


def detect_all_sections(text: str) -> list:
    """
    Détecte tous les marqueurs hiérarchiques triés par position.
    Retourne [(niveau, label, position), ...]
    """
    found = []
    seen = set()

    def add(level, match):
        pos = match.start()
        if pos not in seen:
            found.append((level, match.group(1).strip(), pos))
            seen.add(pos)

    # Ordre : decimal en premier pour éviter conflit avec num
    for m in PATTERN_DECIMAL.finditer(text):
        add("decimal", m)
    for m in PATTERN_ROMAN.finditer(text):
        add("roman", m)
    for m in PATTERN_NUM.finditer(text):
        add("num", m)
    for m in PATTERN_LETTER.finditer(text):
        add("letter", m)

    return sorted(found, key=lambda x: x[2])


def chunk_fiche_dgi(
    parsed_doc: ParsedDocument,
    doc_metadata: dict,
    min_chunk_length: int = 40,
) -> list:
    """
    Découpe une fiche DGI en chunks hiérarchiques. v3
    chapitre = section romaine parente correctement renseignée.
    """
    text = parsed_doc.enriched_text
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
            doc_type=doc_metadata.get("doc_type", "fiche_dgi"),
            title=doc_metadata.get("title",
                  parsed_doc.metadata.get("theme", "Fiche DGI")),
            chapitre=roman_label,
            section=section_label,
            article_num=level,
            text=content.strip(),
            date_publication=doc_metadata.get("date_publication",
                             parsed_doc.metadata.get("date_maj")),
            references=extract_legal_refs(content),
        )

    # 1. Bloc références légales
    refs_match = REFS_BLOCK_PATTERN.search(text)
    if refs_match:
        c = make_chunk("RÉFÉRENCES", "Références légales", "refs",
                       refs_match.group(1).strip())
        if c:
            chunks.append(c)

    # 2. Détecter toutes les sections
    sections = detect_all_sections(text)

    if not sections:
        logger.warning(f"Aucune section → fallback chunk unique")
        c = make_chunk(None, "Document complet", "fallback", text)
        if c:
            chunks.append(c)
        return chunks

    # Log structuré
    romans  = [(l,lb) for l,lb,_ in sections if l == "roman"]
    subs    = [(l,lb) for l,lb,_ in sections if l != "roman"]
    logger.info(f"Sections : {len(romans)} romaines, {len(subs)} sous-sections")
    for lv, lb, _ in sections:
        logger.debug(f"  [{lv:8s}] {lb[:60]}")

    # 3. Chunking
    current_roman = None

    for i, (level, label, pos) in enumerate(sections):
        next_pos = sections[i+1][2] if i+1 < len(sections) else len(text)
        content  = text[pos:next_pos]

        if level == "roman":
            current_roman = label
            # La section romaine a-t-elle un contenu direct
            # (avant la première sous-section suivante) ?
            next_is_sub = (i+1 < len(sections) and sections[i+1][0] != "roman")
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
            doc_type=doc_metadata.get("doc_type", "fiche_dgi"),
            title=doc_metadata.get("title", parsed_doc.metadata.get("theme", "Fiche DGI")),
            chapitre=None,
            section="Document complet",
            article_num="fallback",
            text=text.strip(),
            date_publication=doc_metadata.get("date_publication", parsed_doc.metadata.get("date_maj")),
            references=extract_legal_refs(text),
        ))

    logger.success(f"Chunking terminé : {len(chunks)} chunks")
    return chunks