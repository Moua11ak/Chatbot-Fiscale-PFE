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
import dataclasses
from loguru import logger

from ingestion.metadata import ChunkMetadata, make_chunk_id, make_doc_id
from ingestion.parser_dgi import ParsedDocument

# Taille maximale d'un chunk (chars). Au-delà on scinde aux paragraphes.
MAX_CHUNK_LENGTH = 1500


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
# \s* après le tiret (pas \s+) pour gérer "أ -ترسيم" (espace absent après le tiret).
PATTERN_LETTER_AR = re.compile(
    r'^([أبجدهوزحط]\s*[–—\-]\s*[\u0600-\u06FF][^\n]{2,})',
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


def _clean_chunk_text(text: str) -> str:
    """
    Nettoie le texte d'un chunk après découpe :
    - Normalise \u00a0 (espace insécable) et symboles bullet Unicode → espace/bullet standard.
    - Supprime les marqueurs de renvoi aux notes de bas de page (lignes isolées
      contenant uniquement 1-2 chiffres) — artefact pdftotext RTL.
    - Normalise les sauts de ligne multiples.

    NOTE : Cette opération est intentionnellement faite ICI (sur le chunk) et
    non dans le parser, pour ne pas perturber la détection des footnotes qui
    s'appuie sur le texte complet du document.
    """
    # Espace insécable → espace ordinaire (bullet prefix fréquent dans les PDFs arabes)
    text = text.replace('\u00a0', ' ')
    # Symboles bullet Unicode → "• " pour uniformiser l'affichage
    # (◆ ■ ● ▶ ► ▸ ▪ utilisés comme puces dans les fiches DGI)
    text = re.sub(r'^[ \t]*[◆■●▶►▸▪◉◈][ \t]*', '• ', text, flags=re.MULTILINE)
    # Lignes isolées avec 1-2 chiffres seulement (marqueurs de renvoi footnote)
    text = re.sub(r'\n[ \t]*\d{1,2}[ \t]*\n', '\n', text)
    # Normaliser les lignes vides multiples en une seule
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _extract_article_num(label: str, level: str) -> str:
    """
    Extrait le numéro réel d'article/section depuis le label détecté.
    Remplace les valeurs génériques ("num", "para"…) par le numéro effectif.

    Exemples :
      "-1 نظام تسجيل..."   level=num   → "1"
      "§ 2 الاقتناءات..."  level=para  → "§2"
      "3.3. معلوم..."      level=para  → "3.3"
      "I. الاقتناءات..."   level=roman → "I"
      "أ – نص..."          level=letter→ "أ"
    """
    s = label.strip()
    if level == "num":
        m = re.match(r'^-?(\d+)', s)
        return m.group(1) if m else level
    elif level == "para":
        m = re.match(r'^§\s*(\d+(?:\.\d+)*)', s)
        if m:
            return f"§{m.group(1)}"
        m = re.match(r'^(\d+(?:\.\d+)+)\.?', s)
        if m:
            return m.group(1)
        m = re.match(r'^(\d+)\.', s)
        if m:
            return m.group(1)
        return level
    elif level == "roman":
        m = re.match(r'^(I{1,3}|IV|VI{0,3}|IX|X{1,3}|XI{1,3}|XIV|XV)', s)
        return m.group(1) if m else level
    elif level == "letter":
        m = re.match(r'^([أبجدهوزحط])', s)
        return m.group(1) if m else level
    return level  # "refs", "fallback"


def _split_long_chunk(chunk: ChunkMetadata, doc_id: str, counter: list) -> list:
    """
    Scinde un chunk dont le texte dépasse MAX_CHUNK_LENGTH aux frontières
    de paragraphes (\n\n).  Retourne une liste de ChunkMetadata.
    Si la scission n'est pas possible (un seul paragraphe long), retourne [chunk].
    """
    if len(chunk.text) <= MAX_CHUNK_LENGTH:
        return [chunk]

    paragraphs = re.split(r'\n{2,}', chunk.text)
    sub_texts: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for para in paragraphs:
        para_len = len(para)
        if current_len + para_len > MAX_CHUNK_LENGTH and current_parts:
            joined = '\n\n'.join(current_parts).strip()
            if joined:
                sub_texts.append(joined)
            current_parts = [para]
            current_len = para_len
        else:
            current_parts.append(para)
            current_len += para_len + 2  # +2 pour \n\n

    if current_parts:
        joined = '\n\n'.join(current_parts).strip()
        if joined:
            sub_texts.append(joined)

    if len(sub_texts) <= 1:
        return [chunk]  # Impossible de scinder davantage

    result = []
    for idx, sub_text in enumerate(sub_texts):
        counter[0] += 1
        new_chunk = dataclasses.replace(
            chunk,
            chunk_id=make_chunk_id(doc_id, (chunk.section or "") + f"_p{idx + 1}", counter[0]),
            text=sub_text,
            references=extract_legal_refs_ar(sub_text),
        )
        result.append(new_chunk)
    logger.debug(f"Chunk long ({len(chunk.text)} chars) scindé en {len(result)} parties")
    return result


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
    Ramène tous les formats de marqueurs de section à la forme canonique
    attendue par les patterns de détection.

    Cas hérités (PyMuPDF / Tesseract) :
      "1\\n-\\n text"   →  "-1 text"
      "1 -text"         →  "-1 text"
      "1- text"         →  "-1 text"

    Cas pdftotext RTL — le tiret/point se retrouve AVANT le numéro ou romain :
      "- I Arabic"       →  "I. Arabic"   (tiret avant romain — doc 03 DGI)
      " -II Arabic"      →  "II. Arabic"  (espace + tiret avant romain)
      " -1 Arabic"       →  "-1 Arabic"   (espace avant -N — doc 03 DGI)
      ".I Arabic"        →  "I. Arabic"   (point avant romain)
      ".II\\n\\nArabic"  →  "II. Arabic"  (titre romain + lignes vides)
      " .3.3 Arabic"     →  "3.3. Arabic" (sous-section imbriquée)
      " .1Arabic"        →  "-1 Arabic"   (point avant numéro)
      "§1Arabic"         →  "§1 Arabic"   (espace manquant)
    """
    _ROM = r'(?:I{1,3}|IV|VI{0,3}|IX|X{1,3}|XI{1,3}|XIV|XV)'

    # Espace insécable → espace ordinaire avant toute normalisation de marqueurs
    text = text.replace('\u00a0', ' ')

    # PyMuPDF : "1\n-\n text" → "-1 text"
    text = re.sub(
        r'^(\d+)\n\s*[-–—]\s*\n\s*',
        r'-\1 ',
        text,
        flags=re.MULTILINE,
    )
    # Tesseract : "1 -text", "1- text" → "-1 text"
    text = re.sub(
        r'^(\d+)\s*[-–—]\s*(?=[\u0600-\u06FF])',
        r'-\1 ',
        text,
        flags=re.MULTILINE,
    )

    # ── pdftotext RTL : tiret/dash AVANT le chiffre romain ───────────────────
    # Observé dans les fiches DGI : " - I عموميات", " -II أساس..."
    # Doit être traité AVANT les règles qui stripent les espaces initiaux.

    # "- I\n\nArabic" → "I. Arabic"  (romain sur sa propre ligne)
    text = re.sub(
        rf'^[ \t]*[-–—][ \t]*({_ROM})[ \t]*\n+[ \t]*([\u0600-\u06FF])',
        r'\1. \2',
        text,
        flags=re.MULTILINE,
    )
    # "- I Arabic" ou " -IIArabic" → "I. Arabic"  (même ligne)
    text = re.sub(
        rf'^[ \t]*[-–—][ \t]*({_ROM})[ \t]*([\u0600-\u06FF])',
        r'\1. \2',
        text,
        flags=re.MULTILINE,
    )

    # ── pdftotext RTL : espace initial avant -N ───────────────────────────────
    # Observé : " -1 تعريف", " -2 الإحالات" — espace en tête de ligne.
    # Aussi : " -1تعريف" sans espace entre le numéro et le texte arabe.
    text = re.sub(
        r'^[ \t]+(-\d+)[ \t]*([\u0600-\u06FF])',
        r'\1 \2',
        text,
        flags=re.MULTILINE,
    )

    # pdftotext RTL sans chapitre romain : "- 1Arabic" ou "- 1 Arabic" → "-1 Arabic"
    text = re.sub(
        r'^-\s+(\d+)\s*([\u0600-\u06FF])',
        r'-\1 \2',
        text,
        flags=re.MULTILINE,
    )

    # Cas résiduel : "-1Arabic" sans espace (après les règles précédentes) → "-1 Arabic"
    text = re.sub(
        r'^(-\d+)([\u0600-\u06FF])',
        r'\1 \2',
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
    # Cas pdftotext : "- أ text" ou "-أ text" (tiret AVANT la lettre) → "أ – text"
    # Observé quand le chapitre est numérique (1-, 2-) et les sous-sections sont -أ, -ب.
    text = re.sub(
        r'^[ \t]*[-–—][ \t]*([أبجدهوزحط])[ \t]*([\u0600-\u06FF][^\n]{2,})',
        r'\1 – \2',
        text,
        flags=re.MULTILINE,
    )
    # Cas pdftotext : "أ -ترسيم" (lettre AVANT le tiret, pas d'espace après) → "أ – ترسيم"
    # Observé dans doc 09 : أ -ترسيم / ب -ترسيم / ج -ترسيم / د -ترسيم
    text = re.sub(
        r'^([أبجدهوزحط])[ \t]*[-–—]([\u0600-\u06FF])',
        r'\1 – \2',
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

    # ── pdftotext RTL : point AVANT le numéro ────────────────────────────────

    # ".II\n\nArabic" → "II. Arabic"
    text = re.sub(
        rf'^[ \t]*\.[ \t]*({_ROM})[ \t]*\n+[ \t]*([\u0600-\u06FF])',
        r'\1. \2',
        text,
        flags=re.MULTILINE,
    )
    # ".I Arabic" ou ".IIArabic" → "I. Arabic"
    text = re.sub(
        rf'^[ \t]*\.[ \t]*({_ROM})[ \t]*([\u0600-\u06FF])',
        r'\1. \2',
        text,
        flags=re.MULTILINE,
    )
    # " .3.3 Arabic" → "3.3. Arabic"
    text = re.sub(
        r'^[ \t]*\.(\d+(?:\.\d+)+)[ \t]*([\u0600-\u06FF])',
        r'\1. \2',
        text,
        flags=re.MULTILINE,
    )
    # " .1Arabic" ou " .1 Arabic" → "-1 Arabic"
    text = re.sub(
        r'^[ \t]*\.(\d+)[ \t]*([\u0600-\u06FF])',
        r'-\1 \2',
        text,
        flags=re.MULTILINE,
    )
    # "§1Arabic" → "§1 Arabic"
    text = re.sub(
        r'^(§[ \t]*\d+)([\u0600-\u06FF])',
        r'\1 \2',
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

    def make_chunk(roman_label, section_label, level, content, article_label=None):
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
            article_num=_extract_article_num(article_label or section_label, level),
            text=_clean_chunk_text(content),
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

    # 3. Chunking — hiérarchie 3 niveaux :
    #    roman (chapitre) > num/para (section) > letter (sous-section)
    #    Si pas de roman dans le doc, num/para joue le rôle de chapitre.
    has_roman     = any(lv == "roman" for lv, _, _ in sections)
    current_roman = None
    current_num   = None  # label du dernier num/para vu

    for i, (level, label, pos) in enumerate(sections):
        next_pos = sections[i + 1][2] if i + 1 < len(sections) else len(text)
        content  = text[pos:next_pos]
        label    = _extend_label(label, content)

        if level == "roman":
            current_roman = label
            current_num   = None  # réinitialise la section courante sous ce chapitre
            # Crée toujours un chunk pour le titre romain + son intro
            c = make_chunk(label, label, "roman", content)
            if c:
                chunks.append(c)

        elif level in ("num", "para"):
            current_num = label
            if has_roman:
                # num/para = section sous le chapitre romain courant
                c = make_chunk(current_roman, label, level, content)
            else:
                # pas de roman → num/para joue le rôle de chapitre
                c = make_chunk(label, label, level, content)
            if c:
                chunks.append(c)

        elif level == "letter":
            if has_roman:
                # letter = sous-section sous roman > num
                # chapitre = roman, section = num courant, article_num = lettre arabe
                c = make_chunk(
                    current_roman,
                    current_num or label,
                    level,
                    content,
                    article_label=label,
                )
            else:
                # pas de roman → letter = sous-section sous num (qui est le chapitre)
                c = make_chunk(current_num, label, level, content)
            if c:
                chunks.append(c)

        elif level == "refs":
            c = make_chunk("المراجع", label, "refs", content)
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
            text=_clean_chunk_text(text),
            date_publication=doc_metadata.get(
                "date_publication", parsed_doc.metadata.get("date_maj")
            ),
            references=extract_legal_refs_ar(text),
            langue="ar",
        ))

    # Post-traitement : scinder les chunks trop longs aux frontières de paragraphes
    final_chunks = []
    for chunk in chunks:
        final_chunks.extend(_split_long_chunk(chunk, doc_id, counter))

    logger.success(f"Chunking arabe terminé : {len(final_chunks)} chunks")
    return final_chunks
