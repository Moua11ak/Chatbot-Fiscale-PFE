"""
Debug du pipeline RAG — voir exactement ce que le modèle reçoit.

Usage :
    python evaluation/debug_prompt.py                                    # mode interactif — pose plusieurs questions à la suite
    python evaluation/debug_prompt.py "quel est le taux de TVA sur les services numériques ?"
    python evaluation/debug_prompt.py "ما هو معدل الأداء على القيمة المضافة" --langue ar
    python evaluation/debug_prompt.py "taux TVA" --top-k 5 --top-n 3 --no-rerank
    python evaluation/debug_prompt.py "taux TVA" --call-llm        # appelle aussi le LLM et affiche la réponse
    python evaluation/debug_prompt.py --call-llm                   # mode interactif + appel LLM à chaque question

Options :
    --langue fr|ar        filtre le corpus par langue
    --top-k N             nombre de candidats par moteur (défaut : 10)
    --top-n N             nombre de chunks finaux envoyés au LLM (défaut : 4)
    --no-rerank           désactive le reranker BGE
    --call-llm            appelle le LLM et affiche la réponse complète
    --export FILE.txt     sauvegarde le prompt complet dans un fichier texte (mode question unique uniquement)

En mode interactif (aucune question passée en argument), le retriever est chargé une
seule fois puis reste en mémoire : tape une question, le prompt exact est affiché,
tape une nouvelle question, etc. ':q', 'exit' ou Ctrl+C pour quitter.
"""

import sys
import os
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger
logger.remove()
logger.add(sys.stderr, level="WARNING")  # silence les logs du retriever pendant le debug

from retrieval.hybrid_retriever import HybridRetriever
from generation.prompt_builder import build_rag_prompt, SYSTEM_PROMPT, chunk_context_string
from config.settings import TOP_K_RETRIEVAL, TOP_N_RERANK, USE_RERANKER


SEP  = "=" * 80
SEP2 = "-" * 80


def color(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m"

BOLD    = lambda t: color(t, "1")
RED     = lambda t: color(t, "31")
GREEN   = lambda t: color(t, "32")
YELLOW  = lambda t: color(t, "33")
CYAN    = lambda t: color(t, "36")
MAGENTA = lambda t: color(t, "35")
DIM     = lambda t: color(t, "2")


def fmt_score(chunk: dict) -> str:
    parts = []
    if chunk.get("rerank_score") is not None:
        parts.append(GREEN(f"rerank={chunk['rerank_score']:.4f}"))
    if chunk.get("rrf_score") is not None:
        parts.append(YELLOW(f"rrf={chunk['rrf_score']:.4f}"))
    if chunk.get("score") is not None:
        parts.append(CYAN(f"cosine={chunk['score']:.4f}"))
    return "  ".join(parts) if parts else DIM("(pas de score)")


def print_chunks(chunks: list):
    print(f"\n{BOLD(CYAN(f'── {len(chunks)} CHUNK(S) RÉCUPÉRÉS ──'))}")
    for i, c in enumerate(chunks, 1):
        abroge = RED("  [ABROGÉ]") if c.get("est_abroge") else ""
        print(f"\n{BOLD(f'[Chunk {i}]')}  {fmt_score(c)}{abroge}")
        print(f"  {BOLD('Source     ')} {c.get('source_file', '?')}")
        print(f"  {BOLD('Langue     ')} {c.get('langue', '?')}")
        print(f"  {BOLD('Contexte   ')} {chunk_context_string(c)}")
        refs = c.get("references") or []
        if refs:
            print(f"  {BOLD('Références ')} {' | '.join(str(r) for r in refs[:5])}")
        text = (c.get("text") or "").strip()
        preview = text[:400] + ("…" if len(text) > 400 else "")
        print(f"  {BOLD('Texte      ')}")
        for line in preview.split("\n"):
            print(f"             {DIM(line)}")
        print(SEP2)


def print_prompt(system: str, prompt: str):
    print(f"\n{BOLD(MAGENTA('── SYSTEM PROMPT ──'))}")
    print(DIM(system))

    print(f"\n{BOLD(MAGENTA('── USER PROMPT (ce que le modèle reçoit exactement) ──'))}")
    print(prompt)
    print(f"\n{DIM(f'Longueur totale prompt : {len(prompt)} caractères / ~{len(prompt)//4} tokens estimés')}")


def run_one(retriever: HybridRetriever, question: str, top_k: int, top_n: int,
            call_llm: bool, export: str = None, history: list = None):
    """Exécute retrieval + construction du prompt pour UNE question et affiche tout."""
    print(f"\n{BOLD('Retrieval en cours...')}", end=" ", flush=True)
    chunks = retriever.retrieve(question, top_k=top_k, top_n=top_n)
    print(GREEN(f"OK — {len(chunks)} chunk(s) retenus"))

    print_chunks(chunks)

    prompt = build_rag_prompt(question, chunks, conversation_history=history)
    print(f"\n{SEP}")
    print_prompt(SYSTEM_PROMPT, prompt)
    print(SEP)

    if export:
        out = Path(export)
        content = (
            f"SYSTEM PROMPT\n{SEP}\n{SYSTEM_PROMPT}\n\n"
            f"USER PROMPT\n{SEP}\n{prompt}\n"
        )
        out.write_text(content, encoding="utf-8")
        print(f"\n{GREEN(f'Prompt exporté → {out.resolve()}')}")

    answer = None
    if call_llm:
        print(f"\n{BOLD(YELLOW('── APPEL LLM ──'))}")
        try:
            from generation.llm_client import get_llm_response
            from config.settings import LLM_PROVIDER, LLM_MODEL
            print(f"Provider : {LLM_PROVIDER}  |  Modèle : {LLM_MODEL}")
            print(BOLD("Génération en cours..."))
            answer = get_llm_response(prompt, system_prompt=SYSTEM_PROMPT)
            print(f"\n{BOLD(GREEN('── RÉPONSE DU MODÈLE ──'))}")
            print(answer)
        except Exception as e:
            print(RED(f"Erreur appel LLM : {e}"))

    print()
    return chunks, prompt, answer


def main():
    parser = argparse.ArgumentParser(description="Debug du pipeline RAG — affiche le prompt exact envoyé au LLM.")
    parser.add_argument("question", nargs="?", default=None,
                         help="La question à débugger. Omis = mode interactif (plusieurs questions à la suite).")
    parser.add_argument("--langue",   default=None, choices=["fr", "ar"], help="Filtre le corpus par langue")
    parser.add_argument("--top-k",    type=int, default=TOP_K_RETRIEVAL,  help=f"Candidats par moteur (défaut: {TOP_K_RETRIEVAL})")
    parser.add_argument("--top-n",    type=int, default=TOP_N_RERANK,     help=f"Chunks finaux pour le LLM (défaut: {TOP_N_RERANK})")
    parser.add_argument("--no-rerank", action="store_true", help="Désactive le reranker BGE")
    parser.add_argument("--call-llm",  action="store_true", help="Appelle le LLM et affiche la réponse")
    parser.add_argument("--export",    default=None, metavar="FILE.txt",  help="Sauvegarde le prompt dans un fichier (mode question unique)")
    args = parser.parse_args()

    use_reranker = USE_RERANKER and not args.no_rerank

    print(f"\n{SEP}")
    print(BOLD(f"  DEBUG PIPELINE RAG"))
    print(f"  Langue    : {args.langue or 'bilingue (fr+ar)'}")
    print(f"  top_k={args.top_k}  top_n={args.top_n}  reranker={'ON' if use_reranker else 'OFF'}  call_llm={'ON' if args.call_llm else 'OFF'}")
    print(SEP)

    # ── 1. Retriever (chargé une seule fois) ──────────────────────────────────
    print(f"\n{BOLD('Chargement HybridRetriever...')}", end=" ", flush=True)
    sys.stderr = open(os.devnull, "w")  # silence les logs de chargement
    retriever = HybridRetriever(langue=args.langue, use_reranker=use_reranker)
    sys.stderr = sys.__stderr__
    print(GREEN("OK"))
    print(f"  Corpus BM25 : {retriever.bm25.corpus_size} chunks")

    # ── 2a. Mode question unique (rétro-compatible) ───────────────────────────
    if args.question:
        print(f"\n  Question  : {CYAN(args.question)}")
        run_one(retriever, args.question, args.top_k, args.top_n, args.call_llm, args.export)
        return

    # ── 2b. Mode interactif ────────────────────────────────────────────────────
    print(f"\n{DIM('Mode interactif — tape une question puis Entrée. \":q\" ou \"exit\" pour quitter.')}")
    while True:
        try:
            question = input(f"\n{BOLD(CYAN('Question > '))}").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in (":q", ":quit", "exit", "quit"):
            break
        run_one(retriever, question, args.top_k, args.top_n, args.call_llm)


if __name__ == "__main__":
    main()
