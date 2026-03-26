"""
Pré-conversion PDF → DOCX via Word OCR (Windows uniquement).
À exécuter dans Windows CMD ou PowerShell — PAS dans WSL.

Comportement incrémental : seuls les nouveaux PDFs sont convertis.
Les fichiers déjà en cache sont ignorés automatiquement.

Usage :
    python scripts\preconvert_windows.py              # convertit les nouveaux PDFs
    python scripts\preconvert_windows.py --force      # reconvertit tout
    python scripts\preconvert_windows.py "08 TOURISME.pdf"  # un seul fichier

Après cette étape, lancez l'ingestion normalement depuis WSL :
    python scripts/ingest.py
"""
import subprocess
import sys
import time
from pathlib import Path


def kill_word() -> None:
    """Tue tout processus WINWORD.EXE résiduel avant d'ouvrir un nouveau document."""
    subprocess.run(
        ["taskkill", "/F", "/IM", "WINWORD.EXE"],
        capture_output=True
    )

PDF_DIR   = Path(__file__).parent.parent / "data" / "raw"
CACHE_DIR = Path(__file__).parent.parent / "data" / "docx_cache"


def unblock_file(path: Path) -> None:
    """Retire la marque Zone.Identifier qui déclenche le mode protégé de Word."""
    try:
        subprocess.run(
            ["powershell", "-Command", f'Unblock-File -Path "{path}"'],
            capture_output=True, timeout=10
        )
    except Exception:
        pass  # non-bloquant si PowerShell indisponible


def save_doc(doc, out_path: str) -> None:
    """SaveAs2 si disponible, sinon SaveAs (Word < 2010)."""
    try:
        doc.SaveAs2(out_path, FileFormat=16)
    except AttributeError:
        doc.SaveAs(out_path, FileFormat=16)


def convert(pdf_path: Path, force: bool = False) -> bool:
    out = CACHE_DIR / (pdf_path.stem + ".docx")

    if out.exists() and not force:
        print(f"  [skip]    {pdf_path.name}  (déjà converti)")
        return True

    if out.exists() and force:
        out.unlink()

    print(f"  [convert] {pdf_path.name} ...", end=" ", flush=True)

    # Retire la marque "téléchargé d'internet" pour éviter le mode protégé
    unblock_file(pdf_path)

    kill_word()   # ferme tout WINWORD résiduel d'une conversion précédente ratée
    time.sleep(1)

    word = None
    try:
        import win32com.client
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        word.DisplayAlerts = False

        pdf_str = str(pdf_path.resolve())

        word.Documents.Open(
            pdf_str,
            ConfirmConversions=False,
            ReadOnly=False,
            AddToRecentFiles=False,
        )

        # Si Word a ouvert en mode protégé, forcer l'édition
        if word.ProtectedViewWindows.Count > 0:
            word.ProtectedViewWindows.Item(1).Edit()

        time.sleep(2)  # laisser Word terminer le rendu OCR

        # Utiliser ActiveDocument — fiable dans tous les cas (normal ou protégé)
        doc = word.ActiveDocument
        save_doc(doc, str(out.resolve()))
        doc.Close(SaveChanges=False)
        word.Quit()
        word = None

        print("OK")
        return True

    except ImportError:
        print("\n\nERREUR : pywin32 non installé.")
        print("Dans Windows CMD : pip install pywin32")
        sys.exit(1)
    except Exception as e:
        print(f"ERREUR : {e}")
        return False
    finally:
        if word:
            try:
                word.Quit()
            except Exception:
                pass


def main():
    args = sys.argv[1:]
    force = "--force" in args
    targets = [a for a in args if not a.startswith("--")]

    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    if targets:
        pdfs = []
        for t in targets:
            p = PDF_DIR / t
            if not p.exists():
                p = Path(t)
            if p.exists():
                pdfs.append(p)
            else:
                print(f"Fichier introuvable : {t}")
    else:
        # Exclut les fichiers verrou Word (~$...) et les fichiers cachés
        pdfs = sorted(
            p for p in PDF_DIR.glob("*.pdf")
            if not p.name.startswith("~$") and not p.name.startswith(".")
        )

    if not pdfs:
        print(f"Aucun PDF trouvé dans {PDF_DIR}")
        sys.exit(1)

    already = sum(1 for p in pdfs if (CACHE_DIR / (p.stem + ".docx")).exists() and not force)
    new_count = len(pdfs) - already
    print(f"\n{len(pdfs)} PDF(s) | {already} déjà en cache | {new_count} à convertir\n")

    ok = fail = 0
    for pdf in pdfs:
        if convert(pdf, force=force):
            ok += 1
        else:
            fail += 1

    print(f"\n{'─'*50}")
    print(f"Terminé : {ok} OK, {fail} échec(s)")
    print(f"Cache DOCX : {CACHE_DIR}")
    print(f"\nLancez maintenant depuis WSL : python scripts/ingest.py")


if __name__ == "__main__":
    main()
