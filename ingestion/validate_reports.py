"""
Validation automatique des test reports de chunking.

Détecte les problèmes sans lecture manuelle :
  - Structure hiérarchique incorrecte (roman > num > letter)
  - Sections manquantes (gap dans la numérotation : 1, 3 → 2 absent)
  - Chunks trop courts (contenu probablement perdu)
  - Trop peu de chunks pour un document multi-sections
  - Chunks sans chapitre alors que le doc en a
  - Chunks avec article_num générique (chunker non mis à jour)
  - Marqueurs de footnote résiduels dans le texte des chunks
  - Chunks dépassant MAX_CHUNK_LENGTH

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
MIN_CHUNK_LEN    = 60     # chunk plus court → suspect
MIN_CHUNKS_DOC   = 4      # moins de 4 chunks pour un doc multi-sections → suspect
MAX_CHUNK_LEN    = 1500   # chunk trop long (hors refs/fallback qui restent entiers)

# article_num génériques = le chunker_ar n'a pas extrait la valeur réelle (bug).
# Note : chunker_dgi (fr) utilise ces noms intentionnellement → seulement vérifié en ar.
GENERIC_ARTICLE_NUMS = {"num", "para", "roman", "letter"}

# Patterns pour classifier les article_num réels
_PAT_ROMAN  = re.compile(r'^(?:I{1,3}|IV|VI{0,3}|IX|X{1,3}|XI{1,3}|XIV|XV)$')
_PAT_NUM    = re.compile(r'^\d+$')
_PAT_PARA   = re.compile(r'^(?:§\d+|\d+\.\d[\d.]*)$')
_PAT_LETTER = re.compile(r'^[أبجدهوزحط]$')
_PAT_SPEC   = re.compile(r'^(?:refs|fallback)$')


def classify_article(article_num: str) -> str:
    """Retourne 'roman'|'num'|'para'|'letter'|'refs'|'fallback'|'unknown'."""
    if not article_num:
        return "unknown"
    s = str(article_num).strip()
    if _PAT_ROMAN.match(s):  return "roman"
    if _PAT_NUM.match(s):    return "num"
    if _PAT_PARA.match(s):   return "para"
    if _PAT_LETTER.match(s): return "letter"
    if _PAT_SPEC.match(s):   return s
    return "unknown"


def extract_section_numbers(chunks: list) -> list:
    """Extrait les numéros entiers des chunks de type 'num' (article_num = "1", "2", …)."""
    numbers = []
    for c in chunks:
        art = str(c.get("article_num") or "").strip()
        if _PAT_NUM.match(art):
            numbers.append(int(art))
    return sorted(set(numbers))


def find_section_gaps(numbers: list) -> list:
    """Retourne les numéros manquants dans une séquence."""
    if len(numbers) < 2:
        return []
    return [n for n in range(numbers[0], numbers[-1] + 1) if n not in numbers]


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

    # ── 1. Aucun chunk ────────────────────────────────────────────────────────
    if n_chunks == 0:
        issues.append("AUCUN CHUNK — document entièrement perdu")
        return _make_result(status_from(issues, warnings), source, langue,
                            n_chunks, avg_len, issues, warnings)

    # ── 2. Fallback = aucune section détectée ────────────────────────────────
    if n_chunks == 1:
        art = (chunks[0].get("article_num") or "")
        if art == "fallback":
            issues.append("Fallback chunk unique — aucune section détectée par le chunker")
        else:
            warnings.append(f"1 seul chunk (article_num={art}) — structure peut-être non détectée")

    # ── 3. Trop peu de chunks ────────────────────────────────────────────────
    elif n_chunks < MIN_CHUNKS_DOC:
        warnings.append(
            f"Seulement {n_chunks} chunks — structure incomplète ? "
            f"(attendu >= {MIN_CHUNKS_DOC} pour une fiche DGI)"
        )

    # ── 4. article_num génériques — seulement pour Arabic (chunker_dgi fr est intentionnel)
    if langue == "ar":
        generic = [c for c in chunks if (c.get("article_num") or "") in GENERIC_ARTICLE_NUMS]
        if generic:
            types = {c.get("article_num") for c in generic}
            issues.append(
                f"{len(generic)} chunk(s) avec article_num generique {types} "
                f"— _extract_article_num n'a pas extrait la valeur reelle"
            )

    # ── 5. article_num inconnus (valeurs inattendues)
    if langue == "ar":
        unknown = [
            c for c in chunks
            if classify_article(c.get("article_num")) == "unknown"
            and not re.match(r'^\d{4}$', str(c.get("article_num") or ""))  # ignorer les années
        ]
        if unknown:
            vals = {c.get("article_num") for c in unknown}
            warnings.append(f"article_num inconnus : {vals}")

    # ── 6. Chunks trop courts (hors refs) ────────────────────────────────────
    short = [
        c for c in chunks
        if classify_article(c.get("article_num")) not in ("refs", "fallback")
        and len((c.get("text") or "").strip()) < MIN_CHUNK_LEN
    ]
    for c in short:
        warnings.append(
            f"Chunk court ({len((c.get('text') or '').strip())} chars) "
            f"article_num='{c.get('article_num')}' "
            f"section='{(c.get('section') or '')[:45]}'"
        )

    # ── 7. Chunks trop longs (hors refs/fallback qui sont des listes légales complètes) ──
    oversized = [
        c for c in chunks
        if classify_article(c.get("article_num")) not in ("refs", "fallback")
        and len((c.get("text") or "")) > MAX_CHUNK_LEN
    ]
    if oversized:
        for c in oversized:
            warnings.append(
                f"Chunk trop long ({len(c.get('text',''))} chars > {MAX_CHUNK_LEN}) "
                f"article_num='{c.get('article_num')}' "
                f"section='{(c.get('section') or '')[:45]}'"
            )

    # ── 8. Marqueurs de footnote résiduels ───────────────────────────────────
    bleed = [
        c for c in chunks
        if re.search(r'\n[ \t]*\d{1,2}[ \t]*\n', c.get("text") or "")
    ]
    if bleed:
        issues.append(
            f"{len(bleed)} chunk(s) contiennent des marqueurs de footnote residuels "
            f"(\\n<N>\\n) — _clean_chunk_text n'a pas fonctionne"
        )

    # ── 9. Vérification hiérarchie roman > num > letter ──────────────────────
    classified = [(c, classify_article(c.get("article_num"))) for c in chunks]
    has_roman  = any(t == "roman"  for _, t in classified)
    has_num    = any(t in ("num", "para") for _, t in classified)
    has_letter = any(t == "letter" for _, t in classified)

    if has_roman and has_num:
        # Les chunks num/para doivent avoir chapitre = un titre romain (non null)
        num_no_chapitre = [
            c for c, t in classified
            if t in ("num", "para") and not c.get("chapitre")
        ]
        if num_no_chapitre:
            issues.append(
                f"{len(num_no_chapitre)} chunk(s) num/para sans chapitre romain "
                f"— hierarchy logic incorrecte"
            )

    if has_letter:
        if has_roman:
            # Les chunks letter doivent avoir chapitre romain non null
            letter_no_chapitre = [
                c for c, t in classified
                if t == "letter" and not c.get("chapitre")
            ]
            if letter_no_chapitre:
                issues.append(
                    f"{len(letter_no_chapitre)} chunk(s) letter sans chapitre "
                    f"— hierarchy logic incorrecte"
                )
        elif has_num:
            # Sans roman, letter doit avoir chapitre = num label (chapitre non null)
            letter_no_chapitre = [
                c for c, t in classified
                if t == "letter" and not c.get("chapitre")
            ]
            if letter_no_chapitre:
                warnings.append(
                    f"{len(letter_no_chapitre)} chunk(s) letter sans chapitre "
                    f"(doc sans roman — num doit jouer le role de chapitre)"
                )

    # ── 10. Gap dans la numérotation des sections num ────────────────────────
    # Vérifie par chapitre (les sections -1/-2 recommencent sous chaque chapitre romain).
    if langue == "ar":
        chapitres = {}
        for c in chunks:
            art = str(c.get("article_num") or "").strip()
            if _PAT_NUM.match(art):
                chap = c.get("chapitre") or "__global__"
                chapitres.setdefault(chap, []).append(int(art))
        for chap, nums in chapitres.items():
            nums = sorted(set(nums))
            gaps = find_section_gaps(nums)
            if gaps:
                warnings.append(
                    f"GAP sections numerotees sous '{str(chap)[:40]}' : "
                    f"trouve {nums} — manquant(s) : {gaps}"
                )

    # ── 11. Chunk sans texte ──────────────────────────────────────────────────
    empty = [c for c in chunks if not (c.get("text") or "").strip()]
    if empty:
        issues.append(f"{len(empty)} chunk(s) avec texte vide")

    # ── 12. avg_chunk_len très bas ────────────────────────────────────────────
    if n_chunks > 1 and avg_len < 80:
        warnings.append(
            f"avg_chunk_len bas ({avg_len:.0f} chars) — fragmentation ou sections vides ?"
        )

    # ── 13. Aucun chunk structurel (doc probablement mal parsé) ───────────────
    structural = [c for c, t in classified if t in ("roman", "num", "para", "letter")]
    if n_chunks > 1 and not structural:
        warnings.append("Aucun chunk structure (roman/num/para/letter) — seulement refs ou fallback")

    return _make_result(status_from(issues, warnings), source, langue,
                        n_chunks, avg_len, issues, warnings)


def status_from(issues, warnings) -> str:
    if issues:   return "[ERREUR]"
    if warnings: return "[WARN]  "
    return "[OK]    "


def _make_result(status, source, langue, n_chunks, avg_len, issues, warnings) -> dict:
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

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    reports_dir = Path(args.dir)
    paths = sorted(reports_dir.glob("*_report.json"))

    if not paths:
        print(f"Aucun rapport trouve dans {reports_dir}")
        sys.exit(1)

    results = [validate_report(p) for p in paths]

    # ── Tableau récapitulatif ─────────────────────────────────────────────────
    sep = "-" * 95
    print("\n" + sep)
    print(f"{'STATUT':<12} {'LANG':<4} {'CK':>3} {'AVG':>5}  FICHIER")
    print(sep)
    for r in results:
        name = r["source"][:60]
        print(f"{r['status']}  {r['langue']:<4} {r['n_chunks']:>3}  {r['avg_len']:>5.0f}  {name}")
    print(sep)

    # ── Détail des problèmes ─────────────────────────────────────────────────
    has_problems = any(r["issues"] or r["warnings"] for r in results)
    if has_problems:
        print("\nDETAIL DES PROBLEMES\n")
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
    print(f"Resume : {n_ok} OK  |  {n_warn} warnings  |  {n_err} erreurs  "
          f"({len(results)} documents)\n")

    sys.exit(1 if n_err else 0)


if __name__ == "__main__":
    main()
