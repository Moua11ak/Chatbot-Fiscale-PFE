"""
Test du pipeline RAG complet : Retrieval + Generation (Groq / Mistral / OpenRouter).
Lance depuis la racine du projet :

    python generation/test_generation.py                          # requêtes prédéfinies
    python generation/test_generation.py "ta question"            # question libre
    python generation/test_generation.py "ta question" --rerank   # avec reranker BGE
    python generation/test_generation.py --lang ar                # corpus arabe
    python generation/test_generation.py --chat                   # mode conversation interactif

Prérequis :
    - Base pgvector peuplée (python ingestion/ingest_fiche.py)
    - LLM_PROVIDER + clé API dans .env  (ex: LLM_PROVIDER=groq, GROQ_API_KEY=gsk_...)
"""
import sys
import time
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from ingestion.embedder import test_connection
from retrieval.hybrid_retriever import HybridRetriever
from generation.chat_engine import ChatEngine
from generation.prompt_builder import chunk_context_string
from config.settings import LLM_PROVIDER, LLM_MODEL, TOP_K_RETRIEVAL, TOP_N_RERANK

SEP  = "─" * 68
SEP2 = "=" * 68

DEFAULT_QUESTIONS = [
    ("fr", "Quels sont les droits d'enregistrement applicables aux ventes immobilières ?"),
    ("fr", "Quelles sont les conditions pour bénéficier du régime de faveur pour les promoteurs immobiliers ?"),
    ("ar", "ما هي معاليم التسجيل المستوجبة على البيوعات العقارية ؟"),
]


# ── Affichage ─────────────────────────────────────────────────────────────────

def _print_chunks(chunks: List[dict]):
    print(f"\n  Chunks utilisés ({len(chunks)}) :")
    print(f"  {SEP}")
    for i, c in enumerate(chunks, 1):
        score_str = (
            f"rerank={c['rerank_score']:.4f}" if "rerank_score" in c
            else f"rrf={c.get('rrf_score', c.get('score', 0)):.4f}"
        )
        abroge = "  [ABROGE]" if c.get("est_abroge") else ""
        print(f"  [{i:02d}] {c.get('source_file','?')} | {score_str}{abroge}")
        print(f"       {chunk_context_string(c)}")
        excerpt = (c.get("text") or "").replace("\n", " ")[:100]
        print(f"       {excerpt}...")
    print()


def _print_response(question: str, result: dict, elapsed_ms: float):
    print(f"\n{SEP2}")
    print(f"  QUESTION : {question}")
    print(f"{SEP2}")
    _print_chunks(result["sources_raw"])
    print(f"  REPONSE ({elapsed_ms:.0f} ms — {LLM_PROVIDER}/{LLM_MODEL}) :")
    print(f"  {SEP}")
    # Indent response lines
    for line in result["response"].split("\n"):
        print(f"  {line}")
    print()


# ── Mode interactif ───────────────────────────────────────────────────────────

def _run_chat(engine: ChatEngine):
    print(f"\n{SEP2}")
    print("  MODE CONVERSATION (tape 'exit' pour quitter, 'reset' pour nouvelle session)")
    print(f"{SEP2}\n")
    while True:
        try:
            question = input("  Vous : ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  Au revoir.")
            break
        if not question:
            continue
        if question.lower() == "exit":
            break
        if question.lower() == "reset":
            engine.reset()
            print("  Session réinitialisée.\n")
            continue

        t0 = time.perf_counter()
        result = engine.chat(question)
        elapsed = (time.perf_counter() - t0) * 1000

        print(f"\n  Assistant ({elapsed:.0f} ms) :")
        print(f"  {SEP}")
        for line in result["response"].split("\n"):
            print(f"  {line}")
        print(f"\n  ({result['n_chunks_used']} chunks utilisés)\n")


# ── Point d'entrée ────────────────────────────────────────────────────────────

def main():
    args = list(sys.argv[1:])

    # -- Flags -----------------------------------------------------------------
    use_reranker = False
    if "--rerank" in args:
        use_reranker = True
        args.remove("--rerank")

    chat_mode = False
    if "--chat" in args:
        chat_mode = True
        args.remove("--chat")

    langue: Optional[str] = None
    if "--lang" in args:
        idx = args.index("--lang")
        langue = args[idx + 1]
        args.pop(idx); args.pop(idx)

    explicit_question = " ".join(args).strip() if args else None

    # ==========================================================================
    print(f"\n{SEP2}")
    print("  TEST GENERATION RAG — DGI Fiscal")
    print(f"  LLM : {LLM_PROVIDER} / {LLM_MODEL}")
    print(f"  Reranker : {'on' if use_reranker else 'off (utilise --rerank pour activer)'}")
    print(f"{SEP2}")

    # 1. Connexion DB
    print("\n[1/3] Connexion PostgreSQL...")
    if not test_connection():
        print("  Connexion pgvector echouee — verifie POSTGRES_URL dans .env")
        sys.exit(1)
    print("  OK")

    # 2. Init retriever
    print(f"\n[2/3] Chargement du retriever (reranker={'on' if use_reranker else 'off'})...")
    t0 = time.perf_counter()
    retriever = HybridRetriever(langue=langue, use_reranker=use_reranker)
    print(f"  OK ({(time.perf_counter()-t0)*1000:.0f} ms, corpus={retriever.bm25.corpus_size} chunks)")

    # 3. Init ChatEngine
    engine = ChatEngine(retriever=retriever)
    print(f"\n[3/3] ChatEngine pret.")

    # -- Mode conversation interactif -----------------------------------------
    if chat_mode:
        _run_chat(engine)
        return

    # -- Questions batch -------------------------------------------------------
    questions = (
        [(langue or "fr", explicit_question)]
        if explicit_question
        else [(lang, q) for lang, q in DEFAULT_QUESTIONS if langue is None or lang == langue]
    )

    for q_lang, question in questions:
        t0 = time.perf_counter()

        # Patch chat() pour capturer les chunks bruts aussi
        if engine.retriever:
            chunks = engine.retriever.retrieve(question)
        else:
            chunks = []

        from generation.prompt_builder import build_rag_prompt, SYSTEM_PROMPT
        from generation.llm_client import get_llm_response
        prompt = build_rag_prompt(question, chunks, [])
        response = get_llm_response(prompt, system_prompt=SYSTEM_PROMPT)
        elapsed = (time.perf_counter() - t0) * 1000

        result = {
            "response": response,
            "sources_raw": chunks,
        }
        _print_response(question, result, elapsed)

    print(f"{SEP2}")
    print(f"  Questions traitees : {len(questions)}")
    print(f"  Fournisseur LLM    : {LLM_PROVIDER} / {LLM_MODEL}")
    print(f"  top_k / top_n      : {TOP_K_RETRIEVAL} / {TOP_N_RERANK}")
    print(f"{SEP2}\n")


if __name__ == "__main__":
    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    main()
