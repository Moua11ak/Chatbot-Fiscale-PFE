"""
Script de test réel sur tes données — bilingue fr/ar.
Lance depuis la racine du projet :

    python ingestion/test_chunker_parser.py                    # nouveaux PDFs seulement (fr + ar + others)
    python ingestion/test_chunker_parser.py --all             # (re)teste tous les PDFs
    python ingestion/test_chunker_parser.py --force           # idem --all
    python ingestion/test_chunker_parser.py nom.pdf           # teste un fichier (cherche dans fr/, ar/, others/)
    python ingestion/test_chunker_parser.py fr/nom.pdf        # teste un fichier français précis
    python ingestion/test_chunker_parser.py ar/nom.pdf        # teste un fichier arabe précis
    python ingestion/test_chunker_parser.py others/nom.pdf    # teste un autre document
    python ingestion/test_chunker_parser.py --first           # 1er nouveau PDF uniquement

Logique incrémentale :
    Un PDF est "déjà traité" si son rapport JSON existe dans
    data/processed/chunks/test_reports/.
    Par défaut seuls les nouveaux fichiers (sans rapport) sont traités.
    Utilise --force / --all pour forcer le re-traitement de tout.
"""
import sys
import json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from ingestion.parser_dgi import parse_fiche_dgi
from ingestion.parser_ar import parse_fiche_ar
from ingestion.chunker_dgi import chunk_fiche_dgi
from ingestion.chunker_ar import chunk_fiche_ar
from ingestion.chunker_other import chunk_document_other
from ingestion.chunker_llm import chunk_with_llm
from ingestion.chunker_docling import chunk_with_docling
from config.settings import DATA_RAW_FR_DIR, DATA_RAW_AR_DIR, DATA_RAW_OTHERS_DIR, DATA_CHUNKS_DIR

# Routing par langue / type de document
LANG_CONFIG = {
    "fr":     {"parser": parse_fiche_dgi,      "chunker": chunk_fiche_dgi,       "label": "Français",       "doc_type": "fiche_dgi"},
    "ar":     {"parser": parse_fiche_ar,        "chunker": chunk_fiche_ar,        "label": "Arabe",          "doc_type": "fiche_dgi_ar"},
    "others": {"parser": parse_fiche_dgi,       "chunker": chunk_document_other,  "label": "Autre document", "doc_type": "document_autre"},
}

# Routing Docling (activé via --docling) — détection visuelle des titres arabes
LANG_CONFIG_DOCLING = {
    "fr":     {"parser": parse_fiche_dgi,  "chunker": chunk_with_docling, "label": "Français (Docling)",       "doc_type": "fiche_dgi"},
    "ar":     {"parser": parse_fiche_ar,   "chunker": chunk_with_docling, "label": "Arabe (Docling)",           "doc_type": "fiche_dgi_ar"},
    "others": {"parser": parse_fiche_dgi,  "chunker": chunk_with_docling, "label": "Autre document (Docling)",  "doc_type": "document_autre"},
}

# Routing LLM OpenRouter (activé via --llm)
LANG_CONFIG_LLM = {
    "fr":     {"parser": parse_fiche_dgi,  "chunker": chunk_with_llm, "label": "Français (LLM)",       "doc_type": "fiche_dgi"},
    "ar":     {"parser": parse_fiche_ar,   "chunker": chunk_with_llm, "label": "Arabe (LLM)",           "doc_type": "fiche_dgi_ar"},
    "others": {"parser": parse_fiche_dgi,  "chunker": chunk_with_llm, "label": "Autre document (LLM)",  "doc_type": "document_autre"},
}


def save_test_report(pdf_path: str, langue: str, parsed, chunks) -> Path:
    """Sauvegarde un rapport JSON complet pour inspection manuelle."""
    report_dir = Path(DATA_CHUNKS_DIR) / "test_reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    src_name = Path(pdf_path).stem
    report_path = report_dir / f"{src_name}_report.json"

    report = {
        "source_file": Path(pdf_path).name,
        "langue": langue,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "metadata": parsed.metadata,
        "stats": {
            "n_footnotes": len(parsed.footnotes),
            "n_highlights": len(parsed.highlights),
            "n_chunks": len(chunks),
            "avg_chunk_len": (
                sum(len(c.text) for c in chunks) / len(chunks) if chunks else 0
            ),
        },
        "footnotes_preview": [
            {
                "number": fn.number,
                "text": fn.text,
                "page_num": fn.page_num,
                "legal_refs": fn.legal_refs,
            }
            for fn in parsed.footnotes
        ],
        "chunks": [
            {
                "chunk_id": c.chunk_id,
                "langue": getattr(c, "langue", langue),
                "context": c.get_context_string(),
                "text": c.text,
                "text_len": len(c.text),
                "references": c.references,
                "source_file": c.source_file,
                "doc_type": c.doc_type,
                "title": c.title,
                "chapitre": c.chapitre,
                "section": c.section,
                "article_num": c.article_num,
                "alinea_num": c.alinea_num,
            }
            for c in chunks
        ],
    }

    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report_path


def test_single_file(pdf_path: str, langue: str) -> list:
    config = LANG_CONFIG[langue]
    print("\n" + "="*65)
    print(f"FICHIER [{config['label']}] : {Path(pdf_path).name}")
    print("="*65)

    # ── 1. Parsing ──────────────────────────────────────────────────
    print(f"\n[1/3] Parsing du PDF ({config['label']})...")
    try:
        parsed = config["parser"](pdf_path)
    except Exception as e:
        print(f"  ❌ Erreur parsing : {e}")
        return []

    print(f"\n  Métadonnées :")
    for k, v in parsed.metadata.items():
        print(f"    {k:20s} : {v}")

    print(f"\n  Footnotes détectées : {len(parsed.footnotes)}")
    for fn in parsed.footnotes[:5]:
        print(f"    [{fn.number:>2}] {fn.text[:65]}...")
        if fn.legal_refs:
            print(f"          refs : {fn.legal_refs[:2]}")

    if langue == "fr":
        print(f"\n  Surlignages : {len(parsed.highlights)}")
        for hl in parsed.highlights[:3]:
            print(f"    {hl.color_hex} → \"{hl.text[:55]}\"")

    # ── 2. Aperçu texte ─────────────────────────────────────────────
    if langue == "fr":
        print("\n[2/3] Vérification fusion footnotes...")
        enriched = parsed.enriched_text
        note_pos = enriched.find("[NOTE")
        if note_pos >= 0:
            start = max(0, note_pos - 120)
            print("  ✅ Footnote fusionnée trouvée :")
            print("-"*65)
            print(enriched[start: note_pos + 250])
            print("-"*65)
            if "m [NOTE" in enriched:
                print("  ⚠️  BUG DÉTECTÉ : m² parsé comme superscript !")
            else:
                print("  ✅ m² correctement préservé")
        else:
            print("  ⚠️  Aucune NOTE fusionnée — footnotes non détectées.")
            print(f"     Extrait du texte brut :\n{enriched[:500]}")
    elif langue == "ar":
        print("\n[2/3] Vérification du texte arabe extrait...")
        print(f"  Longueur texte : {len(parsed.enriched_text)} caractères")
        import re as _re
        remaining = _re.findall(r'\n[ \t]*(\d{1,2})[ \t]*\n', parsed.enriched_text)
        if remaining:
            print(f"  ⚠️  {len(remaining)} marqueur(s) de note isolé(s) encore présents : {remaining[:5]}")
        else:
            print("  ✅ Aucun marqueur de note isolé dans le texte")
        print(f"  Extrait :\n{parsed.enriched_text[:400]}")
    else:  # others
        print("\n[2/3] Aperçu du texte extrait...")
        print(f"  Longueur texte : {len(parsed.enriched_text)} caractères")
        print(f"  Extrait :\n{parsed.enriched_text[:500]}")

    # ── 3. Chunking ─────────────────────────────────────────────────
    print("\n[3/3] Chunking...")
    doc_meta = {
        "source_file": Path(pdf_path).name,
        "doc_type":    LANG_CONFIG[langue]["doc_type"],
        "title":       parsed.metadata.get("theme", Path(pdf_path).stem),
        "date_publication": parsed.metadata.get("date_maj"),
    }
    try:
        needs_path = getattr(config["chunker"], "__name__", "") == "chunk_with_docling"
        extra_kwargs = {"pdf_path": pdf_path} if needs_path else {}
        chunks = config["chunker"](parsed, doc_meta, **extra_kwargs)
    except Exception as e:
        print(f"  ❌ Erreur chunking : {e}")
        return []

    print(f"\n  Total chunks : {len(chunks)}")

    if langue in ("fr", "others"):
        with_chapitre = sum(1 for c in chunks if c.chapitre)
        print(f"  Chunks avec chapitre renseigné : {with_chapitre}/{len(chunks)}")
        if langue == "fr" and with_chapitre == 0:
            print("  ⚠️  BUG : chapitre toujours null — pattern roman non détecté")
        if langue == "others":
            window_chunks = sum(1 for c in chunks if c.article_num == "window")
            struct_chunks = len(chunks) - window_chunks
            if window_chunks:
                print(f"  ⚠️  {window_chunks} chunk(s) via sliding window (structure non détectée)")
            else:
                print(f"  ✅ {struct_chunks} chunk(s) via structure détectée (articles/sections/titres)")

    print(f"\n  Détail des chunks :\n")
    for i, c in enumerate(chunks):
        chapitre_str = f"[{c.chapitre[:30]}]" if c.chapitre else "[sans chapitre]"
        print(f"  [{i+1:02d}] {chapitre_str}")
        print(f"       Section  : {c.section}")
        print(f"       Texte    : {c.text[:85].strip()}...")
        if c.references:
            print(f"       Refs     : {c.references[:3]}")
        print()

    # ── Résumé ──────────────────────────────────────────────────────
    avg = sum(len(c.text) for c in chunks) / len(chunks) if chunks else 0
    refs_all = [r for c in chunks for r in c.references]
    unique_refs = set(refs_all)

    print("="*65)
    print("RÉSUMÉ")
    print("="*65)
    print(f"  Langue        : {config['label']}")
    print(f"  Thème         : {parsed.metadata.get('theme', 'N/A')}")
    print(f"  Chunks        : {len(chunks)}")
    print(f"  Footnotes     : {len(parsed.footnotes)} fusionnées inline")
    if langue == "fr":
        print(f"  Surlignages   : {len(parsed.highlights)}")
    print(f"  Taille moy.   : {avg:.0f} chars/chunk")

    if langue == "ar" and chunks:
        import re as _re
        sizes = [len(c.text) for c in chunks]
        oversized = [c for c in chunks if len(c.text) > 1500]
        bleed = [c for c in chunks if _re.search(r'\n[ \t]*\d{1,2}[ \t]*\n', c.text)]
        placeholder_nums = [c for c in chunks if c.article_num in ("num", "para", "roman", "letter", "refs")]
        print(f"  Taille min/max: {min(sizes)} / {max(sizes)} chars")
        print(f"  {'⚠️ ' + str(len(oversized)) + ' chunk(s) > 1500 chars' if oversized else '✅ Tous les chunks ≤ 1500 chars'}")
        print(f"  {'⚠️ ' + str(len(bleed)) + ' chunk(s) avec marqueurs de note résiduels' if bleed else '✅ Aucun marqueur de note dans les chunks'}")
        print(f"  {'⚠️ ' + str(len(placeholder_nums)) + ' chunk(s) avec article_num générique' if placeholder_nums else '✅ article_num renseigné sur tous les chunks'}")

    print(f"  Refs légales  : {len(unique_refs)} uniques")
    for r in sorted(unique_refs)[:6]:
        print(f"    → {r.strip()}")
    print("="*65)

    # ── Sauvegarde rapport JSON ──────────────────────────────────────
    try:
        report_path = save_test_report(pdf_path, langue, parsed, chunks)
        print(f"\n📄 Rapport JSON : {report_path}")
    except Exception as e:
        print(f"\n⚠️  Rapport non sauvegardé : {e}")

    return chunks


def report_exists(pdf_path: Path) -> bool:
    """Retourne True si le rapport JSON existe déjà pour ce PDF."""
    report_dir = Path(DATA_CHUNKS_DIR) / "test_reports"
    return (report_dir / f"{pdf_path.stem}_report.json").exists()


def _collect_pdfs() -> list:
    """
    Collecte tous les PDFs dans data/raw/fr/, data/raw/ar/ et data/raw/others/,
    y compris dans leurs sous-dossiers (ex: fr/enregistrement/, ar/تسجيل/).
    Retourne une liste de (pdf_path, langue).
    """
    collected = []
    for lang, raw_dir in [("fr", DATA_RAW_FR_DIR), ("ar", DATA_RAW_AR_DIR), ("others", DATA_RAW_OTHERS_DIR)]:
        raw_dir = Path(raw_dir)
        if not raw_dir.exists():
            print(f"  ⚠️  Dossier inexistant, ignoré : {raw_dir}")
            continue
        pdfs = sorted(
            p for p in raw_dir.rglob("*.pdf")
            if not p.name.startswith("~$") and not p.name.startswith(".")
        )
        for pdf in pdfs:
            collected.append((pdf, lang))
    return collected


def _resolve_explicit_target(arg: str) -> tuple:
    """
    Résout un argument fichier en (path, langue).
    Accepte : "nom.pdf", "fr/nom.pdf", "ar/nom.pdf",
    ainsi que des chemins avec sous-dossiers (ex: "fr/enregistrement/nom.pdf").
    Les antislashs (chemins Windows collés depuis l'explorateur) sont normalisés.
    """
    arg = arg.replace("\\", "/")

    # Préfixe explicite : fr/..., ar/..., others/... (sous-dossiers inclus)
    for prefix, raw_dir in [("fr/", DATA_RAW_FR_DIR), ("ar/", DATA_RAW_AR_DIR), ("others/", DATA_RAW_OTHERS_DIR)]:
        if arg.startswith(prefix):
            candidate = Path(raw_dir) / arg[len(prefix):]
            return (candidate, prefix.rstrip("/")) if candidate.exists() else (None, None)

    # Juste le nom (ou un chemin partiel) : recherche récursive dans fr/, ar/, others/
    target_name = Path(arg).name
    for lang, raw_dir in [("fr", DATA_RAW_FR_DIR), ("ar", DATA_RAW_AR_DIR), ("others", DATA_RAW_OTHERS_DIR)]:
        raw_dir = Path(raw_dir)
        if not raw_dir.exists():
            continue
        matches = list(raw_dir.rglob(target_name))
        if matches:
            return matches[0], lang

    return None, None


def main():
    force       = "--force"   in sys.argv or "--all" in sys.argv
    use_llm     = "--llm"     in sys.argv
    use_docling = "--docling" in sys.argv

    global LANG_CONFIG
    if use_docling:
        LANG_CONFIG = LANG_CONFIG_DOCLING
        print("🔍 Mode Docling activé (détection visuelle des titres)")
    elif use_llm:
        LANG_CONFIG = LANG_CONFIG_LLM
        print("🤖 Mode LLM activé (OpenRouter)")

    # Cible explicite passée en argument ?
    explicit = [a for a in sys.argv[1:] if not a.startswith("--")]

    if explicit:
        path, lang = _resolve_explicit_target(explicit[0])
        if path is None:
            print(f"❌ Fichier introuvable : {explicit[0]}")
            print("   Utilise fr/nom.pdf, ar/nom.pdf ou others/nom.pdf pour être précis.")
            sys.exit(1)
        test_single_file(str(path), lang)
        return

    # Mode batch : tous les PDFs de fr/ et ar/
    all_pdfs = _collect_pdfs()
    if not all_pdfs:
        print("❌ Aucun PDF trouvé dans data/raw/fr/, data/raw/ar/ ou data/raw/others/")
        print("   Crée les dossiers et dépose tes PDFs dedans.")
        sys.exit(1)

    new_pdfs  = [(p, l) for p, l in all_pdfs if not report_exists(p)]
    done_pdfs = [(p, l) for p, l in all_pdfs if report_exists(p)]

    print(f"✅ {len(all_pdfs)} PDF(s) trouvés :")
    for p, l in done_pdfs:
        print(f"   ✔ [{l}] {p.name}  (déjà traité)")
    for p, l in new_pdfs:
        print(f"   ★ [{l}] {p.name}  (nouveau)")

    if force:
        targets = all_pdfs
        print(f"\n  → Mode --force : (re)traitement de tous les PDFs.")
    elif new_pdfs:
        targets = new_pdfs
        print(f"\n  → {len(new_pdfs)} nouveau(x) PDF(s) à traiter.")
        if done_pdfs:
            print(f"     (utilise --force pour re-traiter les {len(done_pdfs)} déjà faits)")
    else:
        print(f"\n  ✅ Tous les PDFs ont déjà été traités.")
        print(f"     Utilise --force pour les re-traiter.")
        sys.exit(0)

    if "--first" in sys.argv:
        targets = targets[:1]
        print(f"  → Mode --first : test du 1er fichier uniquement.")

    # Lancer les tests
    all_chunks = []
    for pdf, lang in targets:
        chunks = test_single_file(str(pdf), lang)
        all_chunks.extend(chunks)

    if len(targets) > 1:
        print(f"\n{'='*65}")
        print(f"TOTAL : {len(all_chunks)} chunks sur {len(targets)} fichiers")
        print(f"{'='*65}")


if __name__ == "__main__":
    main()
