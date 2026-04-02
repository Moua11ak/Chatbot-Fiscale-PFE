"""
Validation automatique des test reports de chunking.

Détecte les problèmes sans lecture manuelle :
  - Sections manquantes (gap dans la numérotation : 1, 3 → 2 absent)
  - Chunks trop courts (contenu probablement perdu)
  - Trop peu de chunks pour un document multi-sections
  - Footnotes suspects (trop peu ou trop nombreuses)
  - Chunks sans texte

Usage :
    python ingestion/validate_reports.py
    python ingestion/validate_reports.py --dir data/processed/chunks/test_reports
"""

import json
import re
import sys
from pathlib import Path

REPORTS_DIR = Path(__file__).parent.parent / "data" / "processed" / "chunks" / "test_reports"

# Seuils
MIN_CHUNK_LEN       = 80    # chunk plus court → suspect (contenu perdu ?)
MIN_CHUNKS_DOC      = 2     # moins de 2 chunks pour un doc multi-pages → suspect
SECTION_GAP_WARN    = True  # détecter les gaps dans la numérotation des sections


def extract_section_numbers(chunks: list) -> list[int]:
    """Extrait les numéros de sections depuis les labels de chunks."""
    numbers = []
    for c in chunks:
        section = c.get("section", "") or ""
        article = c.get("article_num", "") or ""
        if article in ("refs", "fallback", "roman"):
            continue
        # Cherche un entier au début du label : "1 التنصيصات...", "-2 وجوبية...", "3 ..."
        m = re.search(r'-?(\d+)', section.split('\n')[0])
        if m:
            numbers.append(int(m.group(1)))
    return sorted(set(numbers))


def find_section_gaps(numbers: list[int]) -> list[int]:
    """Retourne les numéros manquants dans une séquence."""
    if len(numbers) < 2:
        return []
    gaps = []
    for expected in range(numbers[0], numbers[-1] + 1):
        if expected not in numbers:
            gaps.append(expected)
    return gaps


def validate_report(path: Path) -> dict:
    """Valide un seul rapport, retourne un dict de résultats."""
    with open(path, encoding="utf-8") as f:
        report = json.load(f)

    issues   = []
    warnings = []

    source   = report.get("source_file", path.name)
    langue   = report.get("langue", "?")
    chunks   = report.get("chunks", [])
    stats    = report.get("stats", {})
    n_chunks = stats.get("n_chunks", len(chunks))
    avg_len  = stats.get("avg_chunk_len", 0)

    # 1. Aucun chunk
    if n_chunks == 0:
        issues.append("AUCUN CHUNK — document entièrement perdu")

    # 2. Chunk unique pour un doc qui devrait en avoir plusieurs
    elif n_chunks == 1:
        only = chunks[0]
        if only.get("article_num") == "fallback":
            warnings.append("Fallback chunk unique — aucune section détectée")
        else:
            warnings.append(f"1 seul chunk (article_num={only.get('article_num')}) — structure non détectée ?")

    # 3. Chunks trop courts
    short = [c for c in chunks if len((c.get("text") or "").strip()) < MIN_CHUNK_LEN]
    if short:
        for c in short:
            warnings.append(
                f"Chunk court ({len((c.get('text') or '').strip())} chars) "
                f"section='{(c.get('section') or '')[:50]}'"
            )

    # 4. Gap dans la numérotation des sections
    if SECTION_GAP_WARN:
        nums = extract_section_numbers(chunks)
        gaps = find_section_gaps(nums)
        if gaps:
            issues.append(
                f"GAP sections : trouvé {nums} → manquant(s) : {gaps}"
            )

    # 5. Chunk sans texte
    empty = [c for c in chunks if not (c.get("text") or "").strip()]
    if empty:
        issues.append(f"{len(empty)} chunk(s) avec texte vide")

    # 6. Avg chunk très bas (indice de fragmentation excessive)
    if n_chunks > 0 and avg_len < 60:
        warnings.append(f"avg_chunk_len très bas ({avg_len:.0f} chars) — fragmentation OCR ?")

    status = "[ERREUR]" if issues else ("[WARN]  " if warnings else "[OK]    ")

    return {
        "status":   status,
        "source":   source,
        "langue":   langue,
        "n_chunks": n_chunks,
        "avg_len":  avg_len,
        "issues":   issues,
        "warnings": warnings,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default=str(REPORTS_DIR))
    args = parser.parse_args()

    # Force UTF-8 output on Windows consoles
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    reports_dir = Path(args.dir)
    paths = sorted(reports_dir.glob("*_report.json"))

    if not paths:
        print(f"Aucun rapport trouvé dans {reports_dir}")
        sys.exit(1)

    results = [validate_report(p) for p in paths]

    # ── Tableau récapitulatif ─────────────────────────────────────────────────
    sep = "-" * 90
    print("\n" + sep)
    print(f"{'STATUT':<12} {'LANG':<4} {'CK':>3} {'AVG':>5}  FICHIER")
    print(sep)

    for r in results:
        name = r["source"][:55]
        print(f"{r['status']}  {r['langue']:<4} {r['n_chunks']:>3}  {r['avg_len']:>5.0f}  {name}")

    print(sep)

    # ── Détail des problèmes ─────────────────────────────────────────────────
    has_problems = any(r["issues"] or r["warnings"] for r in results)
    if has_problems:
        print("\nDÉTAIL DES PROBLÈMES\n")
        for r in results:
            if not r["issues"] and not r["warnings"]:
                continue
            print(f"  {r['source']}")
            for msg in r["issues"]:
                print(f"    [ERREUR]  {msg}")
            for msg in r["warnings"]:
                print(f"    [WARN]    {msg}")
            print()
    else:
        print("\nTous les documents sont valides.\n")

    # ── Résumé chiffré ───────────────────────────────────────────────────────
    n_ok   = sum(1 for r in results if r["status"].startswith("[OK]"))
    n_warn = sum(1 for r in results if r["status"].startswith("[WARN]"))
    n_err  = sum(1 for r in results if r["status"].startswith("[ERREUR]"))
    print(f"Résumé : {n_ok} OK  |  {n_warn} warnings  |  {n_err} erreurs  "
          f"({len(results)} documents)\n")

    sys.exit(1 if n_err else 0)


if __name__ == "__main__":
    main()
