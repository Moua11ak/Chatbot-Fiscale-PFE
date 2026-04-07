"""
Test du pipeline RAG complet : Retrieval (pgvector + BM25) → Génération (LLM via OpenRouter).
Lance depuis la racine du projet :

    python scripts/test_rag.py                              # requêtes prédéfinies
    python scripts/test_rag.py "ta question"                # question libre
    python scripts/test_rag.py "ta question" --lang ar      # forcer langue arabe
    python scripts/test_rag.py "ta question" --top-k 5      # nombre de chunks récupérés
    python scripts/test_rag.py "ta question" --no-gen       # retrieval seulement, pas de génération
    python scripts/test_rag.py --multi                      # mode multi-tour interactif

Prérequis :
    - Base pgvector peuplée  (python scripts/ingest.py)
    - .env configuré avec OPENROUTER_API_KEY et LLM_PROVIDER=openrouter
"""
import sys
import time
from pathlib import Path
from typing import List, Dict, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from ingestion.embedder import test_connection
from generation.llm_client import get_llm_response
from generation.prompt_builder import SYSTEM_PROMPT
from retrieval.hybrid_retriever import HybridRetriever
from config.settings import LLM_PROVIDER, LLM_MODEL, TOP_K_RETRIEVAL, TOP_N_RERANK

SEP  = "─" * 70
SEP2 = "═" * 70

# ── Requêtes de test prédéfinies ──────────────────────────────────────────────

DEFAULT_QUERIES = [
    ("fr", "Quels sont les droits d'enregistrement applicables aux ventes immobilières ?"),
    ("fr", "Quel est le taux de TVA pour les promoteurs immobiliers ?"),
    ("ar", "ما هي حقوق التسجيل المطبقة على البيوعات العقارية ؟"),
]


# ── Construction du prompt depuis des dicts (HybridRetriever → dict) ──────────

def build_prompt_from_dicts(question: str, chunks: List[Dict],
                            history: List[Dict] = None) -> str:
    """
    Version du prompt builder compatible avec les dicts retournés par HybridRetriever.
    L'en-tête de chaque extrait n'expose que les références légales réelles (articles,
    notes communes, lois) — jamais le nom de fichier ni la hiérarchie interne.
    """
    parts = []
    for chunk in chunks:
        refs: list = chunk.get("references") or []
        if refs:
            # Références légales extraites du document (ex: "Article 22 CDET", "NC 7/2017")
            ref_label = " | ".join(str(r).strip() for r in refs[:4])
        else:
            # Repli minimal : type de document + titre, sans structure interne
            doc_type = chunk.get("doc_type", "document").replace("_", " ").title()
            title    = chunk.get("title") or ""
            ref_label = f"{doc_type} — {title}".strip(" —")

        abroge = " ⚠️ [TEXTE ABROGÉ]" if chunk.get("est_abroge") else ""
        parts.append(f"[{ref_label}]{abroge}\n{chunk.get('text', '')}")

    context = "\n\n---\n\n".join(parts)

    history_text = ""
    if history:
        lines = []
        for msg in history[-6:]:
            role = "Agent" if msg["role"] == "user" else "Assistant"
            lines.append(f"{role}: {msg['content']}")
        history_text = "\n".join(lines)

    return (
        f"DOCUMENTS JURIDIQUES DISPONIBLES :\n{context}\n\n"
        + (f"HISTORIQUE DE LA CONVERSATION :\n{history_text}\n\n" if history_text else "")
        + f"QUESTION DE L'AGENT :\n{question}\n\nRÉPONSE (avec citations obligatoires) :"
    )


# ── Affichage ─────────────────────────────────────────────────────────────────

def print_chunks(chunks: List[Dict]):
    print(f"\n  {len(chunks)} chunk(s) récupéré(s) :")
    print(f"  {SEP}")
    for i, c in enumerate(chunks, 1):
        score    = c.get("rrf_score") or c.get("score") or 0.0
        source   = c.get("source_file", "?")
        langue   = c.get("langue", "?")
        titre    = (c.get("title") or "")[:50]
        chapitre = (c.get("chapitre") or "")[:40]
        abroge   = "  ⚠️ ABROGÉ" if c.get("est_abroge") else ""
        text     = (c.get("text") or "").strip().replace("\n", " ")
        excerpt  = text[:110] + ("…" if len(text) > 110 else "")

        print(f"  [{i:02d}] {source}  [{langue}]  rrf={score:.4f}{abroge}")
        print(f"       {titre}")
        if chapitre:
            print(f"       Chapitre : {chapitre}")
        print(f"       {excerpt}")
        print()


def print_answer(question: str, answer: str, elapsed_ms: float, chunks: List[Dict]):
    print(f"\n{SEP2}")
    print(f"  RÉPONSE  ({elapsed_ms:.0f} ms — {LLM_MODEL})")
    print(f"{SEP2}")
    print(f"\n  Q: {question}\n")
    print(f"  {SEP}")
    # Indenter chaque ligne de la réponse
    for line in answer.strip().splitlines():
        print(f"  {line}")
    print(f"\n  {SEP}")
    # Aggregate all unique legal references across chunks
    all_refs = []
    for c in chunks:
        for r in (c.get("references") or []):
            r = str(r).strip()
            if r and r not in all_refs:
                all_refs.append(r)
    if all_refs:
        print(f"  Références légales : {' | '.join(all_refs[:8])}")
    else:
        # fallback: unique doc titles if no legal refs extracted
        titles = list(dict.fromkeys(c.get("title") or "?" for c in chunks))
        print(f"  Documents          : {', '.join(titles[:4])}")
    print(f"{SEP2}\n")


# ── Pipeline ──────────────────────────────────────────────────────────────────

def run_query(
    question: str,
    retriever: HybridRetriever,
    history: List[Dict],
    top_k: int,
    top_n: int,
    generate: bool,
    langue: Optional[str],
):
    print(f"\n{SEP2}")
    lang_tag = f"[{langue}] " if langue else ""
    print(f"  QUESTION {lang_tag}: « {question} »")
    print(f"{SEP2}")

    # ── 1. Retrieval ──────────────────────────────────────────────────────────
    print(f"\n  [1/2] Retrieval (top_k={top_k}, top_n={top_n})...")
    t0 = time.perf_counter()
    chunks = retriever.retrieve(question, top_k=top_k, top_n=top_n)
    ret_ms = (time.perf_counter() - t0) * 1000
    print(f"  ✅ {len(chunks)} chunks en {ret_ms:.0f} ms")
    print_chunks(chunks)

    if not generate:
        return None

    if not chunks:
        print("  ⚠️  Aucun chunk récupéré — impossible de générer une réponse.")
        return None

    # ── 2. Génération ─────────────────────────────────────────────────────────
    print(f"  [2/2] Génération ({LLM_PROVIDER} / {LLM_MODEL})...")
    prompt = build_prompt_from_dicts(question, chunks, history)
    t0 = time.perf_counter()
    try:
        answer = get_llm_response(prompt, system_prompt=SYSTEM_PROMPT)
    except Exception as e:
        print(f"  ❌ Erreur LLM : {e}")
        return None
    gen_ms = (time.perf_counter() - t0) * 1000

    print_answer(question, answer, gen_ms, chunks)

    # Mettre à jour l'historique
    history.append({"role": "user",      "content": question})
    history.append({"role": "assistant", "content": answer})

    return answer


# ── Mode interactif ───────────────────────────────────────────────────────────

def interactive_mode(retriever: HybridRetriever, top_k: int, top_n: int,
                     langue: Optional[str]):
    history: List[Dict] = []
    print(f"\n{SEP2}")
    print("  MODE MULTI-TOUR  (tape 'exit' pour quitter, 'reset' pour nouvelle session)")
    print(f"{SEP2}")

    while True:
        try:
            question = input("\n  Votre question : ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  Session terminée.")
            break

        if not question:
            continue
        if question.lower() == "exit":
            print("  Session terminée.")
            break
        if question.lower() == "reset":
            history.clear()
            print("  ✅ Historique effacé — nouvelle session.")
            continue

        run_query(question, retriever, history, top_k, top_n,
                  generate=True, langue=langue)

        print(f"  (historique : {len(history)//2} échange(s))")


# ── Point d'entrée ────────────────────────────────────────────────────────────

def main():
    args = list(sys.argv[1:])

    # -- Flags -----------------------------------------------------------------
    no_gen   = "--no-gen"   in args; args = [a for a in args if a != "--no-gen"]
    multi    = "--multi"    in args; args = [a for a in args if a != "--multi"]

    langue: Optional[str] = None
    if "--lang" in args:
        idx = args.index("--lang")
        langue = args[idx + 1]; args.pop(idx); args.pop(idx)

    top_k = TOP_K_RETRIEVAL
    if "--top-k" in args:
        idx = args.index("--top-k")
        top_k = int(args[idx + 1]); args.pop(idx); args.pop(idx)

    top_n = TOP_N_RERANK

    explicit_query = " ".join(args).strip() if args else None

    # ==========================================================================
    print(f"\n{SEP2}")
    print("  TEST RAG — Fiscal DGI")
    print(f"  Provider : {LLM_PROVIDER}   Modèle : {LLM_MODEL}")
    print(f"{SEP2}")

    # 1. Connexion DB
    print("\n[1/3] Vérification connexion PostgreSQL...")
    if not test_connection():
        print("  ❌ Connexion pgvector échouée — vérifie POSTGRES_URL dans .env")
        sys.exit(1)
    print("  ✅ PostgreSQL OK")

    # 2. Vérification clé LLM
    print(f"\n[2/3] Vérification config LLM ({LLM_PROVIDER})...")
    if LLM_PROVIDER == "openrouter":
        import os
        key = os.getenv("OPENROUTER_API_KEY", "")
        if not key or key.startswith("your_"):
            print("  ❌ OPENROUTER_API_KEY manquante dans .env")
            sys.exit(1)
        print(f"  ✅ Clé OpenRouter détectée (…{key[-6:]})")
    elif LLM_PROVIDER == "mistral":
        from config.settings import MISTRAL_API_KEY
        if not MISTRAL_API_KEY or MISTRAL_API_KEY.startswith("your_"):
            print("  ❌ MISTRAL_API_KEY manquante dans .env")
            sys.exit(1)
        print(f"  ✅ Clé Mistral détectée")
    elif LLM_PROVIDER == "ollama":
        print("  ✅ Ollama (local — pas de clé requise)")

    # 3. Init retriever
    print(f"\n[3/3] Initialisation HybridRetriever...")
    t0 = time.perf_counter()
    retriever = HybridRetriever(langue=langue)
    print(f"  ✅ Prêt en {(time.perf_counter()-t0)*1000:.0f} ms  "
          f"(corpus BM25 : {retriever.bm25.corpus_size} chunks)")

    generate = not no_gen

    # ==========================================================================
    if multi:
        interactive_mode(retriever, top_k, top_n, langue)
        return

    if explicit_query:
        queries = [(langue or "fr", explicit_query)]
    else:
        queries = [
            (lang, q) for lang, q in DEFAULT_QUERIES
            if langue is None or lang == langue
        ]

    history: List[Dict] = []
    for _, question in queries:
        run_query(question, retriever, history, top_k, top_n, generate, langue)

    print(f"\n{'─'*70}")
    print(f"  {len(queries)} requête(s) testée(s) — génération : {'OUI' if generate else 'NON'}")
    print(f"{'─'*70}\n")


if __name__ == "__main__":
    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    main()
