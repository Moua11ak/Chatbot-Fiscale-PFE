"""
Aggregation des jugements humains stockes dans qa_logs.ground_truth.

Convention attendue dans ground_truth :
    [VALID]   <notes facultatives>
    [PARTIAL] <ce qui manque>
    [INVALID] <pourquoi>

Les lignes sans tag connu sont comptees "unknown" (review en cours / non taggee).

Usage :
    python -m evaluation.run_human_eval
    python -m evaluation.run_human_eval --save
    python -m evaluation.run_human_eval --since 2026-05-01
"""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, date
from statistics import mean
from typing import Optional

import psycopg2
import psycopg2.extras

from config.settings import POSTGRES_URL, BASE_DIR


VERDICTS = ("VALID", "PARTIAL", "INVALID")
TAG_RE = re.compile(r"^\s*\[(VALID|PARTIAL|INVALID)\]\s*", re.IGNORECASE)


def parse_verdict(ground_truth: Optional[str]) -> str:
    """Extrait le verdict ('VALID' | 'PARTIAL' | 'INVALID' | 'UNKNOWN')."""
    if not ground_truth:
        return "UNKNOWN"
    m = TAG_RE.match(ground_truth)
    return m.group(1).upper() if m else "UNKNOWN"


def fetch_reviewed_logs(since: Optional[date] = None) -> list[dict]:
    """Lit qa_logs ou ground_truth IS NOT NULL (i.e. examines par un humain)."""
    sql = """
        SELECT id, question, answer, ground_truth, is_golden,
               langue, provider, model,
               latency_retrieval_ms, latency_generation_ms,
               chunks_meta, created_at
        FROM qa_logs
        WHERE ground_truth IS NOT NULL AND ground_truth <> ''
    """
    params: list = []
    if since:
        sql += " AND created_at >= %s"
        params.append(since)
    sql += " ORDER BY created_at DESC"

    conn = psycopg2.connect(POSTGRES_URL)
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
    finally:
        conn.close()
    return rows


def aggregate(logs: list[dict]) -> dict:
    """Calcule toutes les stats utiles."""
    if not logs:
        return {"total_reviewed": 0}

    verdicts = [parse_verdict(r["ground_truth"]) for r in logs]
    by_verdict = Counter(verdicts)
    total = len(logs)

    def pct(n: int) -> float:
        return round(n / total * 100, 1)

    # Repartition par dimension (modele, langue, provider...)
    def breakdown(field: str) -> dict:
        groups: dict[str, list[str]] = defaultdict(list)
        for r, v in zip(logs, verdicts):
            key = r.get(field) or "—"
            groups[key].append(v)
        return {
            k: {
                "n":         len(vs),
                "valid":     sum(1 for v in vs if v == "VALID"),
                "partial":   sum(1 for v in vs if v == "PARTIAL"),
                "invalid":   sum(1 for v in vs if v == "INVALID"),
                "unknown":   sum(1 for v in vs if v == "UNKNOWN"),
                "valid_pct": round(sum(1 for v in vs if v == "VALID") / len(vs) * 100, 1),
            }
            for k, vs in groups.items()
        }

    # Latences et taille du contexte, par verdict
    lat_ret = defaultdict(list)
    lat_gen = defaultdict(list)
    nchunks = defaultdict(list)
    for r, v in zip(logs, verdicts):
        if r["latency_retrieval_ms"] is not None:
            lat_ret[v].append(r["latency_retrieval_ms"])
        if r["latency_generation_ms"] is not None:
            lat_gen[v].append(r["latency_generation_ms"])
        chunks = r.get("chunks_meta") or []
        nchunks[v].append(len(chunks))

    return {
        "total_reviewed":            total,
        "verdict_counts":            dict(by_verdict),
        "valid_rate":                pct(by_verdict.get("VALID", 0)),
        "partial_rate":              pct(by_verdict.get("PARTIAL", 0)),
        "invalid_rate":              pct(by_verdict.get("INVALID", 0)),
        "unknown_rate":              pct(by_verdict.get("UNKNOWN", 0)),
        "is_golden_count":           sum(1 for r in logs if r["is_golden"]),
        "by_model":                  breakdown("model"),
        "by_provider":               breakdown("provider"),
        "by_langue":                 breakdown("langue"),
        "avg_latency_retrieval_ms":  {v: round(mean(xs), 1) for v, xs in lat_ret.items() if xs},
        "avg_latency_generation_ms": {v: round(mean(xs), 1) for v, xs in lat_gen.items() if xs},
        "avg_chunks_retrieved":      {v: round(mean(xs), 1) for v, xs in nchunks.items() if xs},
    }


def print_report(stats: dict) -> None:
    """Rapport lisible en stdout."""
    if stats["total_reviewed"] == 0:
        print("Aucun log annote (ground_truth vide partout).")
        print()
        print("Tip : ouvrir /admin, onglet Logs, et annoter quelques entrees avec :")
        print('      [VALID]   <notes>     reponse correcte')
        print('      [PARTIAL] <notes>     reponse partiellement correcte')
        print('      [INVALID] <notes>     reponse fausse')
        return

    print("=" * 64)
    print(f"  Rapport d'evaluation humaine — {stats['total_reviewed']} logs annotes")
    print("=" * 64)
    print()
    print(f"  Valides   : {stats['verdict_counts'].get('VALID', 0):3d}  ({stats['valid_rate']}%)")
    print(f"  Partiels  : {stats['verdict_counts'].get('PARTIAL', 0):3d}  ({stats['partial_rate']}%)")
    print(f"  Invalides : {stats['verdict_counts'].get('INVALID', 0):3d}  ({stats['invalid_rate']}%)")
    unknown = stats['verdict_counts'].get('UNKNOWN', 0)
    if unknown:
        print(f"  Inconnus  : {unknown:3d}  ({stats['unknown_rate']}%)  (pas de tag [VALID/PARTIAL/INVALID])")
    print()
    print(f"  Marques is_golden : {stats['is_golden_count']}")
    print()

    if stats.get("by_model"):
        print("-- Par modele --")
        for model, s in sorted(stats["by_model"].items(), key=lambda kv: -kv[1]["valid_pct"]):
            print(f"  {model:30s}  n={s['n']:3d}  valid={s['valid_pct']:>5.1f}%")
        print()

    if stats.get("by_provider") and len(stats["by_provider"]) > 1:
        print("-- Par provider --")
        for prov, s in sorted(stats["by_provider"].items(), key=lambda kv: -kv[1]["valid_pct"]):
            print(f"  {prov:30s}  n={s['n']:3d}  valid={s['valid_pct']:>5.1f}%")
        print()

    if stats.get("by_langue") and len(stats["by_langue"]) > 1:
        print("-- Par langue --")
        for langue, s in sorted(stats["by_langue"].items(), key=lambda kv: -kv[1]["valid_pct"]):
            print(f"  {langue:8s}  n={s['n']:3d}  valid={s['valid_pct']:>5.1f}%")
        print()

    if stats.get("avg_latency_generation_ms"):
        print("-- Latence generation (ms) par verdict --")
        for v in ("VALID", "PARTIAL", "INVALID", "UNKNOWN"):
            ms = stats["avg_latency_generation_ms"].get(v)
            if ms is not None:
                print(f"  {v:8s}  {ms:>7.1f} ms")
        print()


def main():
    ap = argparse.ArgumentParser(description="Aggrege les jugements humains de qa_logs.")
    ap.add_argument("--since", type=str, default=None,
                    help="Filtre sur created_at >= YYYY-MM-DD")
    ap.add_argument("--save", action="store_true",
                    help="Ecrit le rapport en evaluation/results/<date>.json")
    args = ap.parse_args()

    since = None
    if args.since:
        since = datetime.strptime(args.since, "%Y-%m-%d").date()

    logs = fetch_reviewed_logs(since=since)
    stats = aggregate(logs)
    print_report(stats)

    if args.save:
        out_dir = BASE_DIR / "evaluation" / "results"
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        out_path = out_dir / f"{ts}.json"
        out_path.write_text(
            json.dumps(stats, indent=2, default=str, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"Sauvegarde : {out_path.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
