"""
Chunker basé sur Docling (IBM) pour les documents arabes DGI.

Pourquoi Docling résout le problème :
  - Utilise DocLayNet (vision DL) pour détecter les titres en gras visuellement
  - Extrait l'arabe correctement (89%+ de fidélité sur les PDFs DGI testés)
  - 34 section_headers détectés sur le document test vs ~10 avec regex seul
  - 100% local — aucun appel API, aucun GPU requis

Signature identique aux autres chunkers → compatible avec LANG_CONFIG.

Usage :
    from ingestion.chunker_docling import chunk_with_docling
    chunks = chunk_with_docling(parsed_doc, doc_metadata, pdf_path="...")

Prérequis :
    pip install docling
    (premier lancement : télécharge ~500MB de modèles, ensuite mis en cache)
"""
from __future__ import annotations

import re
from pathlib import Path
from loguru import logger

from ingestion.metadata import ChunkMetadata, make_chunk_id, make_doc_id
from ingestion.parser_dgi import ParsedDocument
from ingestion.chunker_ar import extract_legal_refs_ar, _split_long_chunk
from ingestion.chunker_dgi import extract_legal_refs as extract_legal_refs_fr


def _extract_refs(content: str, langue: str) -> list:
    if langue == "ar":
        return extract_legal_refs_ar(content)
    return extract_legal_refs_fr(content)
from config.settings import DATA_RAW_AR_DIR, DATA_RAW_FR_DIR, DATA_RAW_OTHERS_DIR

MAX_CHUNK_LENGTH = 1500

# ── Converter Docling (initialisation paresseuse — modèles lourds) ────────────

_converter = None


def _get_converter():
    global _converter
    if _converter is not None:
        return _converter
    try:
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.datamodel.base_models import InputFormat
    except ImportError:
        raise ImportError(
            "Docling non installé.\n"
            "Installe : pip install docling"
        )
    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_table_structure = True
    pipeline_options.table_structure_options.do_cell_matching = True

    logger.info("[Docling] Chargement des modèles (premier appel = lent)...")
    _converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)
        }
    )
    logger.info("[Docling] Modèles chargés (layout + table structure).")
    return _converter


# ── Chunker principal ─────────────────────────────────────────────────────────

def chunk_with_docling(
    parsed_doc: ParsedDocument,
    doc_metadata: dict,
    pdf_path: str | None = None,
) -> list[ChunkMetadata]:
    """
    Découpe un document PDF via Docling (détection visuelle des titres).

    Args:
        parsed_doc:   Résultat du parser (utilisé pour les métadonnées).
        doc_metadata: Dict avec source_file, doc_type, title, langue, etc.
        pdf_path:     Chemin complet vers le PDF. Si absent, reconstruit
                      depuis source_file + dossier raw correspondant.

    Returns:
        Liste de ChunkMetadata prêts à être embedés et upsertés.
    """
    # ── Résoudre le chemin PDF ─────────────────────────────────────────────
    if not pdf_path:
        source_file = doc_metadata.get("source_file", "")
        langue = doc_metadata.get("langue", "ar")
        raw_dirs = {
            "ar":     DATA_RAW_AR_DIR,
            "fr":     DATA_RAW_FR_DIR,
            "others": DATA_RAW_OTHERS_DIR,
        }
        pdf_path = str(Path(raw_dirs.get(langue, DATA_RAW_AR_DIR)) / source_file)

    if not Path(pdf_path).exists():
        logger.error(f"[Docling] Fichier introuvable : {pdf_path}")
        return []

    # ── Conversion Docling ─────────────────────────────────────────────────
    logger.info(f"[Docling] Conversion : {Path(pdf_path).name}")
    try:
        converter = _get_converter()
        result    = converter.convert(pdf_path)
        doc       = result.document
    except Exception as e:
        logger.error(f"[Docling] Erreur conversion : {e}")
        return []

    # ── Export markdown + parsing hiérarchique ────────────────────────────
    # Le markdown Docling encode la hiérarchie en # / ## / ### — plus fiable
    # que le level tracking manuel via iterate_items() qui se décale sur les
    # longs documents.  Les tables apparaissent déjà au bon format markdown.
    doc_id    = make_doc_id(doc_metadata["source_file"])
    doc_title = doc_metadata.get("title", parsed_doc.metadata.get("theme", "وثيقة ضريبية"))
    langue    = doc_metadata.get("langue", "ar")

    current_header   = None
    current_chapitre = None
    current_level    = 0
    current_parts: list[str] = []
    counter = [0]
    raw_chunks: list[ChunkMetadata] = []

    def flush(header, chapitre):
        """Crée un ChunkMetadata depuis le contenu accumulé."""
        if not current_parts:
            return
        content = "\n\n".join(current_parts).strip()
        if len(content) < 40:
            return
        counter[0] += 1
        raw_chunks.append(ChunkMetadata(
            chunk_id=make_chunk_id(doc_id, header or "intro", counter[0]),
            doc_id=doc_id,
            source_file=doc_metadata["source_file"],
            doc_type=doc_metadata.get("doc_type", "fiche_dgi_ar"),
            title=doc_title,
            chapitre=chapitre,
            section=header,
            article_num=None,
            text=content,
            date_publication=doc_metadata.get(
                "date_publication", parsed_doc.metadata.get("date_maj")
            ),
            references=_extract_refs(content, langue),
            langue=langue,
            theme=doc_metadata.get("theme", ""),
        ))

    HEADER_RE = re.compile(r'^(#{1,6})\s+(.+)')
    md    = doc.export_to_markdown()
    lines = md.split("\n")

    i = 0
    while i < len(lines):
        line = lines[i]

        # ── En-tête de section ──────────────────────────────────────────
        m = HEADER_RE.match(line)
        if m:
            flush(current_header, current_chapitre)
            current_parts = []
            level = len(m.group(1))
            text  = m.group(2).strip()
            if level == 1:
                current_chapitre = text
                current_header   = text
                current_level    = 1
            else:
                if current_level <= 1:
                    current_chapitre = current_header
                current_header = text
                current_level  = level
            i += 1
            continue

        # ── Tableau markdown (lignes commençant par |) ──────────────────
        if line.strip().startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            table_text = "\n".join(table_lines).strip()
            if table_text:
                logger.debug(f"[Docling] Table extraite ({len(table_text)} chars)")
                current_parts.append(f"[TABLEAU]\n{table_text}\n[/TABLEAU]")
            continue

        # ── Paragraphe : accumuler les lignes consécutives non vides ────
        stripped = line.strip()
        if stripped:
            para_lines = [stripped]
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    break
                if HEADER_RE.match(nxt) or nxt.strip().startswith("|"):
                    break
                para_lines.append(nxt.strip())
                i += 1
            current_parts.append("\n".join(para_lines))
            continue

        i += 1

    # Dernier segment
    flush(current_header, current_chapitre)

    if not raw_chunks:
        logger.warning(f"[Docling] Aucun chunk produit pour {doc_metadata['source_file']}")
        return []

    # ── Post-traitement : scinder les chunks trop longs ───────────────────
    final_chunks: list[ChunkMetadata] = []
    for chunk in raw_chunks:
        final_chunks.extend(_split_long_chunk(chunk, doc_id, counter))

    logger.success(f"[Docling] {len(final_chunks)} chunks — {doc_metadata['source_file']}")
    return final_chunks
