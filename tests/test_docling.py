"""
Test Docling sur un document arabe DGI.

Vérifie deux choses :
  1. Le texte arabe est-il correctement extrait (pas de caractères garbled) ?
  2. La structure est-elle détectée (titres, sections, paragraphes) ?

Usage (depuis la racine du projet) :
    uv run tests/test_docling.py
    uv run tests/test_docling.py "data/raw/ar/06- 07 تسجيل.pdf"
"""
import sys
from pathlib import Path

# Chemin par défaut — premier PDF arabe trouvé si aucun argument
DEFAULT_PDF = Path(__file__).parent.parent / "data" / "raw" / "ar" / "01 المبادئ العامة للتسجيل.pdf"

pdf_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PDF

if not pdf_path.exists():
    print(f"❌ Fichier introuvable : {pdf_path}")
    sys.exit(1)

print(f"📄 Fichier : {pdf_path.name}")
print("⏳ Chargement Docling (premier lancement = téléchargement des modèles ~500MB)...\n")

try:
    from docling.document_converter import DocumentConverter
except ImportError:
    print("❌ Docling non installé. Lance : pip install docling")
    sys.exit(1)

converter = DocumentConverter()
result = converter.convert(str(pdf_path))
doc = result.document

# ── 1. Résumé de la structure détectée ────────────────────────────────────────
print("=" * 60)
print("STRUCTURE DÉTECTÉE PAR DOCLING")
print("=" * 60)

from docling_core.types.doc import DocItemLabel  # noqa

label_counts: dict[str, int] = {}
for item, _ in doc.iterate_items():
    label = str(item.label) if hasattr(item, "label") else type(item).__name__
    label_counts[label] = label_counts.get(label, 0) + 1

for label, count in sorted(label_counts.items(), key=lambda x: -x[1]):
    print(f"  {label:30s} : {count}")

# ── 2. Aperçu des titres/sections détectés ────────────────────────────────────
print("\n" + "=" * 60)
print("TITRES ET SECTIONS")
print("=" * 60)

title_labels = {"title", "section_header", "heading"}
titles_found = []
for item, _ in doc.iterate_items():
    label = str(item.label).lower() if hasattr(item, "label") else ""
    if any(t in label for t in title_labels):
        text = item.text if hasattr(item, "text") else ""
        titles_found.append((label, text.strip()))

if titles_found:
    for label, text in titles_found[:30]:  # premiers 30
        print(f"  [{label}] {text[:80]}")
else:
    print("  ⚠️  Aucun titre détecté par Docling")

# ── 3. Export markdown (aperçu du texte arabe) ────────────────────────────────
print("\n" + "=" * 60)
print("APERÇU MARKDOWN (premiers 3000 chars)")
print("=" * 60)
md = doc.export_to_markdown()
print(md[:3000])

# ── 4. Vérification qualité du texte arabe ────────────────────────────────────
import re
arabic_chars = len(re.findall(r'[\u0600-\u06FF]', md))
total_chars = len(md.replace(' ', '').replace('\n', ''))
ratio = arabic_chars / total_chars if total_chars else 0

print("\n" + "=" * 60)
print("QUALITÉ DU TEXTE")
print("=" * 60)
print(f"  Caractères arabes : {arabic_chars} / {total_chars} ({ratio:.0%})")
if ratio > 0.3:
    print("  ✅ Texte arabe correctement extrait")
else:
    print("  ❌ Texte arabe garbled — même problème qu'avec PyMuPDF")
