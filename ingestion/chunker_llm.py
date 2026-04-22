"""
Chunker LLM via OpenRouter API (modèles gratuits : llama-4-scout, qwen3, etc.)

Stratégie :
  Le texte extrait par pdftotext est envoyé au LLM qui identifie lui-même
  la structure hiérarchique (chapitres, sections, paragraphes) et retourne
  les chunks directement en JSON structuré via Instructor + Pydantic.

  Avantages vs regex :
    - Comprend l'arabe nativement (pas de pattern à maintenir)
    - Robuste aux variations de format entre documents
    - Détecte les titres en gras même sans info de formatage

  Compatible avec le pipeline existant :
    Même signature que chunk_fiche_ar / chunk_fiche_dgi / chunk_document_other.
    Peut remplacer n'importe quel chunker dans LANG_CONFIG.

Usage :
    from ingestion.chunker_llm import chunk_with_llm
    chunks = chunk_with_llm(parsed_doc, doc_metadata)

    # Avec un modèle différent :
    chunks = chunk_with_llm(parsed_doc, doc_metadata, model="qwen/qwen3-30b-a3b:free")

Prérequis :
    pip install openai instructor
    OPENROUTER_API_KEY=sk-or-... dans .env

Modèles gratuits recommandés (OpenRouter) :
    meta-llama/llama-4-scout:free         ← défaut, bon arabe
    meta-llama/llama-3.3-70b-instruct:free
    qwen/qwen3-30b-a3b:free               ← excellent arabe
    mistralai/mistral-small-3.1-24b-instruct:free
"""
from __future__ import annotations

import time
from typing import Optional
from loguru import logger
from pydantic import BaseModel, Field

from ingestion.metadata import ChunkMetadata, make_chunk_id, make_doc_id
from ingestion.parser_dgi import ParsedDocument
from ingestion.chunker_ar import extract_legal_refs_ar
from ingestion.chunker_dgi import extract_legal_refs
from config.settings import OPENROUTER_API_KEY, OPENROUTER_BASE_URL, OPENROUTER_CHUNK_MODEL


def _extract_refs(content: str, langue: str) -> list:
    """Extrait les références légales selon la langue du document."""
    if langue == "ar":
        return extract_legal_refs_ar(content)
    return extract_legal_refs(content)


# Limite de caractères par appel LLM
# Les modèles gratuits OpenRouter ont souvent 6 000–20 000 TPM.
# 8 000 chars ≈ 8 000 tokens arabes — raisonnable pour la plupart des quotas.
_MAX_CHARS_PER_CALL = 8_000

# Attente entre deux appels consécutifs (laisse le bucket TPM se recharger)
_SECONDS_BETWEEN_CALLS = 65

# Tentatives max en cas de rate limit (429 / 413)
_MAX_RETRIES = 3


# ── Modèles Pydantic (sortie structurée du LLM) ───────────────────────────────

class LLMChunk(BaseModel):
    title: str = Field(description="Titre court de la section (ex: 'تعريف' ou 'I. عموميات')")
    level: str = Field(description="Niveau hiérarchique : 'chapitre' | 'section' | 'sous_section' | 'paragraphe'")
    chapitre: Optional[str] = Field(None, description="Titre du chapitre parent si cette section est une sous-section")
    content: str = Field(description="Texte intégral de la section, sans résumé ni modification")


class LLMDocumentStructure(BaseModel):
    chunks: list[LLMChunk] = Field(description="Sections du document dans l'ordre de lecture")


# ── Prompt système ────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """\
أنت خبير في تحليل الوثائق الجبائية التونسية.
You are an expert in analysing Tunisian fiscal documents (DGI).

Your task: receive the raw text of an Arabic fiscal document extracted by pdftotext
and return its hierarchical structure as structured JSON chunks.

Rules:
1. Identify main chapters (Roman numerals I, II, III — or bold titles ending with ':')
2. Identify numbered sections (-1, -2, -3 or 1., 2., 3.)
3. Identify sub-sections (Arabic letters أ، ب، ج)
4. Each chunk must contain: title + full content (do NOT summarise or alter the text)
5. Minimum chunk size: 50 characters of content
6. Preserve Arabic text exactly as-is
7. Return valid JSON only — no commentary outside JSON
"""


# ── Client OpenRouter + Instructor (initialisation paresseuse) ────────────────

_client = None


def _get_client():
    global _client
    if _client is not None:
        return _client
    try:
        import httpx
        from openai import OpenAI
        import instructor
    except ImportError:
        raise ImportError(
            "Packages manquants pour le chunker LLM.\n"
            "Installe : pip install openai instructor httpx"
        )
    if not OPENROUTER_API_KEY:
        raise ValueError(
            "OPENROUTER_API_KEY manquante.\n"
            "Ajoute OPENROUTER_API_KEY=sk-or-... dans ton fichier .env"
        )
    # Injecter les headers au niveau httpx (transport) pour que instructor
    # ne puisse pas les écraser lors du patching du client OpenAI.
    http_client = httpx.Client(
        headers={
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "HTTP-Referer": "https://rag-fiscal-dgi",
            "X-Title": "RAG Fiscal DGI",
        }
    )
    _client = instructor.from_openai(
        OpenAI(
            api_key=OPENROUTER_API_KEY,
            base_url=OPENROUTER_BASE_URL,
            http_client=http_client,
        ),
        mode=instructor.Mode.JSON,
    )
    logger.info(f"Client OpenRouter initialisé (modèle : {OPENROUTER_CHUNK_MODEL})")
    return _client


# ── Appel LLM ─────────────────────────────────────────────────────────────────

def _call_llm(text: str, doc_title: str, model: str) -> list[LLMChunk]:
    """Envoie un segment de texte au LLM et retourne les chunks structurés.

    Retry automatique sur les erreurs de rate limit (429 / 413) avec backoff.
    """
    client = _get_client()
    user_prompt = (
        f"Document fiscal — Titre : {doc_title}\n\n"
        f"Texte à structurer :\n---\n{text}\n---\n\n"
        "Retourne la structure JSON."
    )
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            result: LLMDocumentStructure = client.chat.completions.create(
                model=model,
                response_model=LLMDocumentStructure,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user",   "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=4096,
            )
            return result.chunks
        except Exception as e:
            err = str(e)
            if "401" in err or "authentication" in err.lower():
                raise  # Auth errors won't resolve by retrying
            if any(code in err for code in ("429", "413", "rate_limit")):
                wait = _SECONDS_BETWEEN_CALLS * attempt
                logger.warning(
                    f"[LLM chunker] Rate limit (tentative {attempt}/{_MAX_RETRIES}) "
                    f"— attente {wait}s..."
                )
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(
        f"[LLM chunker] Échec après {_MAX_RETRIES} tentatives (rate limit persistant)"
    )


# ── Chunker principal ─────────────────────────────────────────────────────────

def chunk_with_llm(
    parsed_doc: ParsedDocument,
    doc_metadata: dict,
    model: str = OPENROUTER_CHUNK_MODEL,
    pdf_path: str | None = None,  # ignoré, pour compatibilité avec chunk_fiche_ar
) -> list[ChunkMetadata]:
    """
    Découpe un document via LLM (OpenRouter).

    Même signature que les autres chunkers du projet — compatible
    avec LANG_CONFIG dans ingest_fiche.py et test_chunker_parser.py.

    Args:
        parsed_doc:   Résultat du parser (parse_fiche_ar ou parse_fiche_dgi).
        doc_metadata: Dict avec source_file, doc_type, title, date_publication.
        model:        Modèle OpenRouter (défaut : OPENROUTER_CHUNK_MODEL depuis .env).

    Returns:
        Liste de ChunkMetadata prêts à être embedés et upsertés.
    """
    text = parsed_doc.raw_text.strip()
    if not text:
        logger.warning(f"[LLM chunker] Texte vide : {doc_metadata['source_file']}")
        return []

    doc_id    = make_doc_id(doc_metadata["source_file"])
    doc_title = doc_metadata.get("title", parsed_doc.metadata.get("theme", "وثيقة ضريبية"))
    langue    = doc_metadata.get("langue", "ar")

    # Découpe en segments si le texte dépasse la limite par appel
    if len(text) > _MAX_CHARS_PER_CALL:
        n_segments = len(text) // _MAX_CHARS_PER_CALL + 1
        logger.warning(
            f"[LLM chunker] Texte long ({len(text)} chars) → {n_segments} segments"
        )
        segments, current = [], []
        current_len = 0
        for para in text.split("\n\n"):
            if current_len + len(para) > _MAX_CHARS_PER_CALL and current:
                segments.append("\n\n".join(current))
                current, current_len = [], 0
            current.append(para)
            current_len += len(para) + 2
        if current:
            segments.append("\n\n".join(current))
    else:
        segments = [text]

    # Appels LLM avec pause entre segments
    all_llm_chunks: list[LLMChunk] = []
    for seg_idx, segment in enumerate(segments):
        if seg_idx > 0:
            logger.info(
                f"[LLM chunker] Pause {_SECONDS_BETWEEN_CALLS}s avant segment "
                f"{seg_idx + 1}/{len(segments)} (limite TPM)..."
            )
            time.sleep(_SECONDS_BETWEEN_CALLS)

        logger.info(
            f"[LLM chunker] Segment {seg_idx + 1}/{len(segments)} "
            f"({len(segment)} chars) → {model}"
        )
        try:
            llm_chunks = _call_llm(segment, doc_title, model)
            logger.info(f"  → {len(llm_chunks)} chunks extraits")
            all_llm_chunks.extend(llm_chunks)
        except Exception as e:
            logger.error(f"[LLM chunker] Erreur segment {seg_idx + 1} : {e}")
            continue

    if not all_llm_chunks:
        logger.warning("[LLM chunker] Aucun chunk produit par le LLM")
        return []

    # Convertit LLMChunk → ChunkMetadata (format pipeline)
    chunks: list[ChunkMetadata] = []
    for idx, llm_chunk in enumerate(all_llm_chunks):
        content = llm_chunk.content.strip()
        if len(content) < 40:
            continue
        chunks.append(ChunkMetadata(
            chunk_id=make_chunk_id(doc_id, llm_chunk.title, idx + 1),
            doc_id=doc_id,
            source_file=doc_metadata["source_file"],
            doc_type=doc_metadata.get("doc_type", "fiche_dgi_ar"),
            title=doc_title,
            chapitre=llm_chunk.chapitre,
            section=llm_chunk.title,
            article_num=llm_chunk.level,
            text=content,
            date_publication=doc_metadata.get("date_publication"),
            references=_extract_refs(content, langue),
            langue=langue,
        ))

    logger.success(
        f"[LLM chunker] {len(chunks)} chunks — {doc_metadata['source_file']}"
    )
    return chunks
