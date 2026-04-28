"""
Script de test du pipeline de retrieval (vector, BM25, hybride, reranker).
Lance depuis la racine du projet :

    python retrieval/test_retrieval.py                       # requêtes prédéfinies, mode hybride
    python retrieval/test_retrieval.py "ta requête"          # requête libre
    python retrieval/test_retrieval.py "ta requête" --vector # dense uniquement
    python retrieval/test_retrieval.py "ta requête" --bm25   # BM25 uniquement
    python retrieval/test_retrieval.py "ta requête" --hybrid # hybride (défaut)
    python retrieval/test_retrieval.py "ta requête" --all    # compare les 3 moteurs + reranker
    python retrieval/test_retrieval.py "ta requête" --no-rerank  # hybride sans reranker BGE
    python retrieval/test_retrieval.py --lang fr             # corpus français uniquement
    python retrieval/test_retrieval.py --lang ar             # corpus arabe uniquement
    python retrieval/test_retrieval.py --top-k 5             # nombre de candidats par moteur

Prérequis : base pgvector peuplée (python scripts/ingest.py).
"""
import sys
import time
from pathlib import Path
from typing import List, Dict, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from ingestion.embedder import test_connection, get_stats
from retrieval.vector_search import vector_search
from retrieval.bm25_search import BM25Search
from retrieval.hybrid_retriever import HybridRetriever
from retrieval.reranker import BGEReranker
from config.settings import TOP_K_RETRIEVAL, TOP_N_RERANK, USE_RERANKER

# ── Requêtes prédéfinies ──────────────────────────────────────────────────────

DEFAULT_QUERIES: List[Tuple[str, str]] = [
    # (langue, requête)
    ("fr", "droits d'enregistrement des ventes immobilières"),
    ("fr", "taux de la taxe sur la valeur ajoutée promoteurs immobiliers"),
    ("fr", "encouragement du tourisme enregistrement"),
    ("ar", "حقوق التسجيل البيوعات العقارية"),
    ("ar", "الشروط الشكلية للعقود"),
]

SEP  = "─" * 68
SEP2 = "=" * 68


# ── Formatage ─────────────────────────────────────────────────────────────────

def _fmt_chunk(rank: int, chunk: Dict) -> str:
    rrf_score    = chunk.get("rrf_score")
    rerank_score = chunk.get("rerank_score")
    base_score   = chunk.get("score") or 0.0
    source   = chunk.get("source_file", "?")
    langue   = chunk.get("langue", "?")
    titre    = (chunk.get("title") or "")[:50]
    chapitre = (chunk.get("chapitre") or "")[:45]
    section  = (chunk.get("section") or "")[:45]
    abroge   = "  ABROGE" if chunk.get("est_abroge") else ""
    text     = (chunk.get("text") or "").strip().replace("\n", " ")
    excerpt  = text[:120] + ("..." if len(text) > 120 else "")
    refs     = chunk.get("references") or []

    # Score line: show rerank > rrf > base depending on what's available
    if rerank_score is not None and rrf_score is not None:
        score_str = f"rerank={rerank_score:.4f}  rrf={rrf_score:.4f}"
    elif rerank_score is not None:
        score_str = f"rerank={rerank_score:.4f}"
    elif rrf_score is not None:
        score_str = f"rrf={rrf_score:.4f}"
    else:
        score_str = f"score={base_score:.4f}"

    lines = [
        f"  [{rank:02d}] {source}  [{langue}]  {score_str}{abroge}",
        f"       Titre    : {titre}",
    ]
    if chapitre:
        lines.append(f"       Chapitre : {chapitre}")
    if section:
        lines.append(f"       Section  : {section}")
    lines.append(f"       Texte    : {excerpt}")
    if refs:
        lines.append(f"       Refs     : {refs[:3]}")
    return "\n".join(lines)


def _print_results(results: List[Dict], label: str, elapsed_ms: float):
    print(f"\n  ▶ {label}  ({len(results)} résultats — {elapsed_ms:.0f} ms)")
    print(f"  {SEP}")
    if not results:
        print("  ⚠️  Aucun résultat. Base vide ou requête hors corpus ?")
        return
    for i, chunk in enumerate(results, 1):
        print(_fmt_chunk(i, chunk))
        print()


# ── Chevauchement entre moteurs ───────────────────────────────────────────────

def _compare_overlap(v: List[Dict], b: List[Dict], h: List[Dict]):
    v_ids = {r["chunk_id"] for r in v}
    b_ids = {r["chunk_id"] for r in b}
    h_ids = {r["chunk_id"] for r in h}
    print(f"\n  CHEVAUCHEMENT DES RÉSULTATS")
    print(f"  {SEP}")
    print(f"    Vector ∩ BM25   : {len(v_ids & b_ids)} chunks")
    print(f"    Vector ∩ Hybrid : {len(v_ids & h_ids)} chunks")
    print(f"    BM25   ∩ Hybrid : {len(b_ids & h_ids)} chunks")
    print(f"    Tous les 3      : {len(v_ids & b_ids & h_ids)} chunks")


# ── Stats corpus ──────────────────────────────────────────────────────────────

def _print_corpus_stats():
    print(f"\n{SEP2}")
    print("  STATS DU CORPUS (pgvector)")
    print(f"{SEP2}")
    try:
        stats = get_stats()
        print(f"  Total chunks      : {stats['total_chunks']}")
        print(f"\n  Par type de doc :")
        for dtype, count in stats.get("by_doc_type", {}).items():
            print(f"    {dtype:<28} : {count}")
        print(f"\n  Par fichier source :")
        for src, count in list(stats.get("by_source_file", {}).items())[:12]:
            print(f"    {src:<42} : {count}")
    except Exception as e:
        print(f"  ⚠️  Impossible de lire les stats : {e}")
    print(SEP)


# ── Point d'entrée ────────────────────────────────────────────────────────────

def main():
    args = list(sys.argv[1:])

    # -- Mode ------------------------------------------------------------------
    mode = "hybrid"
    for flag, value in (("--vector", "vector"), ("--bm25", "bm25"),
                        ("--hybrid", "hybrid"), ("--all", "all")):
        if flag in args:
            mode = value
            args.remove(flag)

    # -- Reranker --------------------------------------------------------------
    use_reranker = USE_RERANKER
    if "--no-rerank" in args:
        use_reranker = False
        args.remove("--no-rerank")

    # -- Langue ----------------------------------------------------------------
    langue: Optional[str] = None
    if "--lang" in args:
        idx = args.index("--lang")
        langue = args[idx + 1]
        args.pop(idx); args.pop(idx)

    # -- top_k -----------------------------------------------------------------
    top_k = TOP_K_RETRIEVAL
    if "--top-k" in args:
        idx = args.index("--top-k")
        top_k = int(args[idx + 1])
        args.pop(idx); args.pop(idx)

    top_n = TOP_N_RERANK

    # -- Requête libre ou prédéfinie -------------------------------------------
    explicit_query = " ".join(args).strip() if args else None

    # ==========================================================================
    print(f"\n{SEP2}")
    print("  TEST RETRIEVAL — RAG Fiscal DGI")
    print(f"{SEP2}")

    # 1. Connexion
    print("\n[1/4] Vérification connexion PostgreSQL...")
    if not test_connection():
        print("  ❌ Connexion pgvector échouée — vérifie POSTGRES_URL dans .env")
        sys.exit(1)
    print("  ✅ Connexion OK")

    # 2. Stats
    print("\n[2/4] Stats du corpus...")
    _print_corpus_stats()

    # 3. Init moteurs
    print(f"\n[3/4] Chargement des moteurs (mode={mode.upper()}, top_k={top_k})...")

    bm25: Optional[BM25Search] = None
    retriever: Optional[HybridRetriever] = None

    if mode in ("bm25", "all"):
        t0 = time.perf_counter()
        bm25 = BM25Search(langue=langue)
        print(f"  ✅ BM25 prêt — {bm25.corpus_size} chunks ({(time.perf_counter()-t0)*1000:.0f} ms)")

    if mode in ("hybrid",):
        t0 = time.perf_counter()
        retriever = HybridRetriever(langue=langue, use_reranker=use_reranker)
        reranker_tag = "reranker=on" if retriever.reranker else "reranker=off"
        print(f"  ✅ HybridRetriever prêt ({reranker_tag}, {(time.perf_counter()-t0)*1000:.0f} ms)")

    if mode == "all":
        # HybridRetriever réutilise le BM25 déjà construit pour éviter un double chargement
        t0 = time.perf_counter()
        retriever = HybridRetriever.__new__(HybridRetriever)
        retriever.langue = langue
        retriever.bm25 = bm25
        retriever.reranker = BGEReranker() if use_reranker else None
        reranker_tag = "reranker=on" if retriever.reranker else "reranker=off"
        print(f"  ✅ HybridRetriever prêt (réutilise BM25, {reranker_tag}, {(time.perf_counter()-t0)*1000:.0f} ms)")

    # 4. Requêtes
    print(f"\n[4/4] Lancement des requêtes...")

    if explicit_query:
        queries: List[Tuple[str, str]] = [(langue or "fr", explicit_query)]
    else:
        queries = [
            (lang, q) for lang, q in DEFAULT_QUERIES
            if langue is None or lang == langue
        ]

    for q_lang, q_text in queries:
        effective_lang = langue if langue else q_lang

        print(f"\n{SEP2}")
        lang_tag = f"[{effective_lang}] " if effective_lang else ""
        print(f"  REQUÊTE {lang_tag}: « {q_text} »")
        print(f"{SEP2}")

        v_res: List[Dict] = []
        b_res: List[Dict] = []
        h_res: List[Dict] = []

        # Dense
        if mode in ("vector", "all"):
            t0 = time.perf_counter()
            v_res = vector_search(q_text, top_k=top_k, langue=effective_lang)
            _print_results(v_res, "VECTOR SEARCH (pgvector HNSW)",
                           (time.perf_counter() - t0) * 1000)

        # BM25
        if mode in ("bm25", "all") and bm25 is not None:
            t0 = time.perf_counter()
            b_res = bm25.search(q_text, top_k=top_k)
            _print_results(b_res, "BM25 SEARCH",
                           (time.perf_counter() - t0) * 1000)

        # Hybride
        if mode in ("hybrid", "all") and retriever is not None:
            t0 = time.perf_counter()
            h_res = retriever.retrieve(q_text, top_k=top_k, top_n=top_n)
            hybrid_label = (
                "HYBRID RETRIEVER (Dense + BM25 + RRF + Reranker BGE)"
                if retriever.reranker else
                "HYBRID RETRIEVER (Dense + BM25 + RRF)"
            )
            _print_results(h_res, hybrid_label, (time.perf_counter() - t0) * 1000)

        # Chevauchement (mode --all uniquement)
        if mode == "all" and v_res and b_res and h_res:
            _compare_overlap(v_res, b_res, h_res)

    # Résumé
    print(f"\n{SEP2}")
    print("  RÉSUMÉ")
    print(f"{SEP2}")
    print(f"  Requêtes testées : {len(queries)}")
    print(f"  Mode             : {mode.upper()}")
    print(f"  top_k / top_n    : {top_k} / {top_n}")
    print(f"  Reranker         : {'on (' + (retriever.reranker.model_name if retriever and retriever.reranker else '') + ')' if use_reranker else 'off (--no-rerank)'}")
    if langue:
        print(f"  Langue filtrée   : {langue}")
    if bm25:
        print(f"  Corpus BM25      : {bm25.corpus_size} chunks")
    print(f"{SEP2}\n")


if __name__ == "__main__":
    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    main()
