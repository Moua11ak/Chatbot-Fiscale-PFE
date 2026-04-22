"""
Chunker générique pour les documents autres que les Fiches DGI.

Stratégie (par ordre de priorité) :
  1. Articles (Article X, Art. X) → chunks principaux
  2. Sections numérotées (1., 1.1., 2.3.) → sous-sections
  3. Titres en majuscules → chapitres
  4. Sliding window (fallback) → si aucune structure détectée

Compatible avec n'importe quel type de document fiscal :
  lois de finances, décrets, arrêtés, circulaires, notes, guides...
"""
import re
from loguru import logger

from ingestion.metadata import ChunkMetadata, make_chunk_id, make_doc_id
from ingestion.parser_dgi import ParsedDocument


# ── Patterns structurels ────────────────────────────────────────────────────

# Article X / Art. X — lois, décrets, codes
PATTERN_ARTICLE = re.compile(
    r'^((?:Article|Art\.?)\s+(?:\d+\s*(?:bis|ter|quater)?|premier|deuxième|troisième)[^\n]{0,80})',
    re.MULTILINE | re.IGNORECASE
)

# 1. ou 1.1. ou 1.1.1. au début de ligne suivi de texte
# Note: \d+\.(?:\d+\.)* matches "1." or "1.1." or "1.1.1." (at least one dot required)
PATTERN_NUMBERED = re.compile(
    r'^(\d+\.(?:\d+\.)*\s+[A-ZÀÂÉÈa-zàâéè][^\n]{3,})',
    re.MULTILINE
)

# Exemple n°1 / Exemple 1 — Notes Communes, annexes illustrées
PATTERN_EXEMPLE = re.compile(
    r'^(Exemple\s+n°\s*\d+\s*:?[^\n]{0,60})',
    re.MULTILINE | re.IGNORECASE
)

# Ligne entièrement en majuscules (titre de section) — ≥ 4 caractères
PATTERN_UPPERCASE = re.compile(
    r'^([A-ZÀÂÉÈÊËÎÏÔÙÛÜ][A-ZÀÂÉÈÊËÎÏÔÙÛÜ\s\-–:]{3,})$',
    re.MULTILINE
)


# ── Sliding window ──────────────────────────────────────────────────────────

def _sliding_window(text: str, window: int = 400, overlap: int = 80) -> list[str]:
    """Découpe le texte en fenêtres de mots chevauchantes."""
    words = text.split()
    if len(words) <= window:
        return [text.strip()]
    chunks = []
    step = window - overlap
    for i in range(0, len(words), step):
        window_words = words[i: i + window]
        chunks.append(" ".join(window_words))
        if i + window >= len(words):
            break
    return chunks


# ── Détection de structure ──────────────────────────────────────────────────

def _detect_sections(text: str) -> list[tuple[str, str, int]]:
    """
    Détecte les marqueurs hiérarchiques dans le texte.
    Retourne [(level, label, position), ...] triés par position.

    Niveaux :
      'article'   → Article 1, Art. 52 bis
      'numbered'  → 1.1., 2.3.1.
      'uppercase' → TITRE DE SECTION
    """
    found: dict[int, tuple[str, str]] = {}

    for m in PATTERN_ARTICLE.finditer(text):
        found[m.start()] = ('article', m.group(1).strip())

    for m in PATTERN_NUMBERED.finditer(text):
        if m.start() not in found:
            found[m.start()] = ('numbered', m.group(1).strip())

    for m in PATTERN_EXEMPLE.finditer(text):
        if m.start() not in found:
            found[m.start()] = ('exemple', m.group(1).strip())

    for m in PATTERN_UPPERCASE.finditer(text):
        if m.start() not in found:
            label = m.group(1).strip()
            # Filtre : exclure les numéros purs, les labels trop courts
            if len(label) >= 4 and not label.replace(" ", "").isdigit():
                found[m.start()] = ('uppercase', label)

    return sorted(
        [(level, label, pos) for pos, (level, label) in found.items()],
        key=lambda x: x[2]
    )


# ── Chunker principal ───────────────────────────────────────────────────────

def chunk_document_other(
    parsed_doc: ParsedDocument,
    doc_metadata: dict,
    min_chunk_length: int = 40,
    window_words: int = 400,
    overlap_words: int = 80,
) -> list[ChunkMetadata]:
    """
    Découpe un document non-DGI en chunks.

    Args:
        parsed_doc:        Résultat du parser PDF.
        doc_metadata:      Dictionnaire avec source_file, doc_type, title, date_publication.
        min_chunk_length:  Longueur minimale d'un chunk (en caractères).
        window_words:      Taille de la fenêtre en mots (fallback sliding window).
        overlap_words:     Chevauchement en mots entre fenêtres.

    Returns:
        Liste de ChunkMetadata prêts à être embedés.
    """
    # Use raw_text — "others" docs have no real footnotes; enriched_text would
    # inject false [NOTE LÉGALE] markers from misdetected TOC page numbers.
    text = parsed_doc.raw_text
    doc_id = make_doc_id(doc_metadata["source_file"])
    chunks: list[ChunkMetadata] = []
    counter = [0]

    def make_chunk(chapitre, section, level, content: str):
        content = content.strip()
        if len(content) < min_chunk_length:
            return None
        counter[0] += 1
        cid = make_chunk_id(doc_id, section or f"chunk_{counter[0]}", counter[0])
        return ChunkMetadata(
            chunk_id=cid,
            doc_id=doc_id,
            source_file=doc_metadata["source_file"],
            doc_type=doc_metadata.get("doc_type", "document_autre"),
            title=doc_metadata.get(
                "title",
                parsed_doc.metadata.get("theme", doc_metadata["source_file"])
            ),
            chapitre=chapitre,
            section=section,
            article_num=level,
            text=content,
            date_publication=doc_metadata.get("date_publication"),
        )

    sections = _detect_sections(text)

    # ── Cas 1 : aucune structure détectée → sliding window ──────────────────
    if not sections:
        logger.warning(
            f"Aucune structure détectée dans {doc_metadata['source_file']} "
            f"→ sliding window ({window_words} mots, overlap={overlap_words})"
        )
        windows = _sliding_window(text, window_words, overlap_words)
        for i, w in enumerate(windows):
            c = make_chunk(None, f"Passage {i + 1}", "window", w)
            if c:
                chunks.append(c)
        logger.info(f"Sliding window : {len(chunks)} chunks")
        return chunks

    # ── Cas 2 : structure détectée → chunking hiérarchique ─────────────────
    levels = [l for l, _, _ in sections]
    logger.info(
        f"{doc_metadata['source_file']} : {len(sections)} sections "
        f"({levels.count('article')} articles, "
        f"{levels.count('numbered')} numérotées, "
        f"{levels.count('exemple')} exemples, "
        f"{levels.count('uppercase')} titres)"
    )
    for lv, lb, _ in sections:
        logger.debug(f"  [{lv:10s}] {lb[:70]}")

    current_chapitre = None

    for i, (level, label, pos) in enumerate(sections):
        next_pos = sections[i + 1][2] if i + 1 < len(sections) else len(text)
        content = text[pos:next_pos]

        if level == 'uppercase':
            # Titles are structural markers only — never create a standalone chunk.
            # Articles and sections that follow will carry this as their chapitre.
            current_chapitre = label
        else:
            # Strip the header line from the content so the chunk body starts
            # with the actual text, not a duplicate of the section label.
            body = content.split('\n', 1)[1].strip() if '\n' in content else content.strip()
            c = make_chunk(current_chapitre, label, level, body)
            if c:
                chunks.append(c)

    # ── Fallback si aucun chunk retenu malgré la structure ──────────────────
    if not chunks and text.strip():
        logger.warning("Aucun chunk retenu après filtrage → sliding window fallback")
        windows = _sliding_window(text, window_words, overlap_words)
        for i, w in enumerate(windows):
            c = make_chunk(None, f"Passage {i + 1}", "window", w)
            if c:
                chunks.append(c)

    logger.success(f"Chunking générique terminé : {len(chunks)} chunks")
    return chunks
