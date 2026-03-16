"""
Script de test réel sur tes données.
Lance depuis la racine du projet :
    python scripts/test_pipeline.py          # teste le 1er PDF dans data/raw/
    python scripts/test_pipeline.py --all    # teste tous les PDFs
    python scripts/test_pipeline.py nom.pdf  # teste un fichier précis
"""
import sys
import json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from ingestion.parser_dgi import parse_fiche_dgi
from ingestion.chunker_dgi import chunk_fiche_dgi
from config.settings import DATA_RAW_DIR, DATA_CHUNKS_DIR


def save_test_report(pdf_path: str, parsed, chunks) -> Path:
    """Sauvegarde un rapport JSON complet pour inspection manuelle."""
    report_dir = Path(DATA_CHUNKS_DIR) / "test_reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    src_name = Path(pdf_path).stem
    report_path = report_dir / f"{src_name}_report.json"

    report = {
        "source_file": Path(pdf_path).name,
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


def test_single_file(pdf_path: str) -> list:
    print("\n" + "="*65)
    print(f"FICHIER : {Path(pdf_path).name}")
    print("="*65)

    # ── 1. Parsing ──────────────────────────────────────────────────
    print("\n[1/3] Parsing du PDF...")
    try:
        parsed = parse_fiche_dgi(pdf_path)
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

    print(f"\n  Surlignages : {len(parsed.highlights)}")
    for hl in parsed.highlights[:3]:
        print(f"    {hl.color_hex} → \"{hl.text[:55]}\"")

    # ── 2. Aperçu texte enrichi ─────────────────────────────────────
    print("\n[2/3] Vérification fusion footnotes...")
    enriched = parsed.enriched_text
    note_pos = enriched.find("[NOTE")

    if note_pos >= 0:
        start = max(0, note_pos - 120)
        print("  ✅ Footnote fusionnée trouvée :")
        print("-"*65)
        print(enriched[start: note_pos + 250])
        print("-"*65)

        # Vérification bug m² : chercher si m² a été corrompu
        if "m [NOTE" in enriched:
            print("  ⚠️  BUG DÉTECTÉ : m² parsé comme superscript !")
            print("     Cherche 'm [NOTE' dans le texte enrichi.")
        else:
            print("  ✅ m² correctement préservé (pas de fausse footnote)")
    else:
        print("  ⚠️  Aucune NOTE fusionnée — footnotes non détectées.")
        print(f"     Extrait du texte brut :\n{enriched[:500]}")

    # ── 3. Chunking ─────────────────────────────────────────────────
    print("\n[3/3] Chunking hiérarchique...")
    doc_meta = {
        "source_file": Path(pdf_path).name,
        "doc_type": "fiche_dgi",
        "title": parsed.metadata.get("theme", Path(pdf_path).stem),
        "date_publication": parsed.metadata.get("date_maj"),
    }
    try:
        chunks = chunk_fiche_dgi(parsed, doc_meta)
    except Exception as e:
        print(f"  ❌ Erreur chunking : {e}")
        return []

    print(f"\n  Total chunks : {len(chunks)}")

    # Vérifier que chapitre est bien renseigné (bug corrigé)
    with_chapitre = sum(1 for c in chunks if c.chapitre)
    print(f"  Chunks avec chapitre renseigné : {with_chapitre}/{len(chunks)}")
    if with_chapitre == 0:
        print("  ⚠️  BUG : chapitre toujours null — pattern roman non détecté")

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
    print(f"  Thème         : {parsed.metadata.get('theme', 'N/A')}")
    print(f"  Chunks        : {len(chunks)}")
    print(f"  Footnotes     : {len(parsed.footnotes)} fusionnées inline")
    print(f"  Surlignages   : {len(parsed.highlights)}")
    print(f"  Taille moy.   : {avg:.0f} chars/chunk")
    print(f"  Refs légales  : {len(unique_refs)} uniques")
    for r in sorted(unique_refs)[:6]:
        print(f"    → {r.strip()}")
    print("="*65)

    # ── Sauvegarde rapport JSON ──────────────────────────────────────
    try:
        report_path = save_test_report(pdf_path, parsed, chunks)
        print(f"\n📄 Rapport JSON : {report_path}")
    except Exception as e:
        print(f"\n⚠️  Rapport non sauvegardé : {e}")

    return chunks


def main():
    raw_dir = Path(DATA_RAW_DIR)

    if not raw_dir.exists():
        print(f"❌ Dossier introuvable : {raw_dir}")
        print("   → Crée data/raw/ et mets tes PDFs dedans.")
        sys.exit(1)

    # Cible explicite passée en argument ?
    explicit = [a for a in sys.argv[1:] if not a.startswith("--")]
    if explicit:
        targets = [raw_dir / explicit[0]]
        missing = [p for p in targets if not p.exists()]
        if missing:
            print(f"❌ Fichier introuvable : {missing[0]}")
            sys.exit(1)
    else:
        pdfs = sorted(raw_dir.glob("*.pdf"))
        if not pdfs:
            print(f"❌ Aucun PDF dans {raw_dir}")
            sys.exit(1)

        print(f"✅ {len(pdfs)} PDF(s) dans data/raw/ :")
        for p in pdfs:
            print(f"   - {p.name}")

        if "--all" in sys.argv:
            targets = pdfs
        else:
            targets = pdfs[:1]
            if len(pdfs) > 1:
                print(f"\n  → Teste le 1er uniquement. Utilise --all pour tous.")

    # Lancer les tests
    all_chunks = []
    for pdf in targets:
        chunks = test_single_file(str(pdf))
        all_chunks.extend(chunks)

    if len(targets) > 1:
        print(f"\n{'='*65}")
        print(f"TOTAL : {len(all_chunks)} chunks sur {len(targets)} fichiers")
        print(f"{'='*65}")


if __name__ == "__main__":
    main()