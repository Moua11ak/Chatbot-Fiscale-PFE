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

    # ── Parcours des items structurés ──────────────────────────────────────
    doc_id    = make_doc_id(doc_metadata["source_file"])
    doc_title = doc_metadata.get("title", parsed_doc.metadata.get("theme", "وثيقة ضريبية"))
    langue    = doc_metadata.get("langue", "ar")

    current_header    = None   # titre de la section courante
    current_chapitre  = None   # chapitre parent (heading level 1)
    current_level     = 0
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
        ))

    for item, _ in doc.iterate_items():
        label = str(item.label).lower() if hasattr(item, "label") else ""

        # Tables traitées en priorité — TableItem.text est toujours vide
        # dans Docling, donc il faut appeler export_to_markdown() directement
        if label == "table":
            try:
                table_md = item.export_to_markdown()
            except Exception:
                table_md = ""
            if not table_md:
                # Fallback : itérer les cellules manuellement
                try:
                    rows = []
                    for row in item.data.grid:
                        cells = [c.text.strip() for c in row if c.text and c.text.strip()]
                        if cells:
                            rows.append(" | ".join(cells))
                    table_md = "\n".join(rows)
                except Exception:
                    table_md = ""
            if table_md.strip():
                logger.debug(f"[Docling] Table extraite ({len(table_md)} chars)")
                current_parts.append(f"[TABLEAU]\n{table_md.strip()}\n[/TABLEAU]")
            continue

        text  = (item.text or "").strip() if hasattr(item, "text") else ""
        if not text:
            continue

        if label == "section_header":
            # Sauvegarder la section précédente
            flush(current_header, current_chapitre)
            current_parts = []

            # Déterminer le niveau hiérarchique
            level = getattr(item, "level", 2) or 2
            if level <= 1:
                # Niveau chapitre (titre principal)
                current_chapitre = text
                current_header   = text
                current_level    = 1
            else:
                # Niveau section — hérite du chapitre courant
                if current_level <= 1:
                    current_chapitre = current_header  # dernier niveau 1 devient chapitre
                current_header = text
                current_level  = level

        elif label in ("text", "list_item"):
            current_parts.append(text)

        # NB: le bloc table est traité AVANT le filtre "if not text" ci-dessus
        # car TableItem.text est toujours vide dans Docling

        elif label == "footnote":
            # Inclure les notes de bas de page — contiennent souvent des
            # exceptions légales, taux, ou conditions importantes dans les
            # documents DGI (ex : "30 د/صفحة/نسخة بالنسبة إلى عقد الإيجار")
            if text:
                current_parts.append(f"[NOTE: {text}]")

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
