"""
Modèle de métadonnées pour chaque chunk juridique.
C'est la structure centrale qui traverse tout le pipeline.
"""
from dataclasses import dataclass, field, asdict
from typing import Optional
from datetime import date
import hashlib
import json


@dataclass
class DocumentMetadata:
    """Métadonnées du document source."""
    doc_id: str                          # identifiant unique stable (hash du contenu ou ref officielle)
    source_file: str                     # nom du fichier original
    doc_type: str                        # code_fiscal | loi_finances | decret | arrete | circulaire | note_dgi
    title: str                           # titre officiel du document
    date_publication: Optional[str] = None
    date_application: Optional[str] = None
    est_abroge: bool = False             # True si le texte est abrogé
    version: int = 1                     # version du document (incrémentée à chaque mise à jour)
    langue: str = "fr"                   # fr | ar


@dataclass
class ChunkMetadata:
    """Métadonnées d'un chunk (unité d'indexation)."""
    chunk_id: str                        # identifiant unique du chunk
    doc_id: str                          # référence au document parent
    source_file: str
    doc_type: str
    title: str

    # ── Position hiérarchique dans le document ──
    livre: Optional[str] = None
    titre: Optional[str] = None
    chapitre: Optional[str] = None
    section: Optional[str] = None
    article_num: Optional[str] = None   # ex: "Article 52"
    alinea_num: Optional[int] = None    # numéro d'alinéa si applicable

    # ── Contenu ────────────────────────────────
    text: str = ""                       # texte brut du chunk
    parent_text: Optional[str] = None   # texte du parent (pour Small-to-Big)

    # ── Statut juridique ───────────────────────
    date_publication: Optional[str] = None
    date_application: Optional[str] = None
    est_abroge: bool = False
    version: int = 1

    # ── Relations (pour GraphRAG) ──────────────
    references: list = field(default_factory=list)  # articles cités dans ce chunk

    # ── Langue ─────────────────────────────────
    langue: str = "fr"                               # fr | ar

    # ── Thème (domaine) ─────────────────────────
    theme: str = ""                                  # ex: 'enregistrement', 'impot_societes'

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    def get_context_string(self) -> str:
        """Représentation textuelle du contexte hiérarchique — utilisée pour enrichir l'embedding."""
        parts = [self.doc_type.replace("_", " ").title(), self.title]
        if self.livre:    parts.append(f"Livre {self.livre}")
        if self.titre:    parts.append(f"Titre {self.titre}")
        if self.chapitre: parts.append(f"Chapitre {self.chapitre}")
        if self.section:  parts.append(f"Section {self.section}")
        if self.article_num: parts.append(self.article_num)
        return " > ".join(parts)


def make_chunk_id(doc_id: str, article_num: str, alinea_num: Optional[int] = None) -> str:
    """Génère un identifiant stable et unique pour un chunk."""
    key = f"{doc_id}_{article_num}_{alinea_num or 0}"
    return hashlib.md5(key.encode()).hexdigest()[:16]


def make_doc_id(source_file: str) -> str:
    """Génère un identifiant stable pour un document basé sur son nom de fichier."""
    return hashlib.md5(source_file.encode()).hexdigest()[:12]
