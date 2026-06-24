"""
Construction des prompts pour le chatbot juridique.
Le prompt impose toujours la citation des sources.

Les chunks sont des dicts retournés par HybridRetriever.retrieve() avec les clés :
chunk_id, doc_id, source_file, doc_type, title, chapitre, section, article_num,
text, est_abroge, langue, references, score, rrf_score, rerank_score (optionnel).
"""
import re
from typing import List, Dict


SYSTEM_PROMPT = """Tu es un assistant juridique et fiscal de la DGI tunisienne. Tu réponds aux questions des agents de la DGI en te basant exclusivement sur les extraits de documents officiels qui te sont fournis."""


INSTRUCTIONS_PROMPT = """LANGUE — RÈGLE ABSOLUE PRIORITAIRE
Identifie la langue de la QUESTION DE L'AGENT (la toute dernière ligne avant RÉPONSE). Réponds UNIQUEMENT dans cette langue, du premier au dernier mot. Si la question est en français → réponse 100% en français. Si la question est en arabe → réponse 100% en arabe. L'historique peut contenir d'autres langues — ignore-les pour le choix de la langue. Ne mélange jamais deux langues dans une même réponse.

LONGUEUR ET FORMAT
Question simple (un seul point) → 2 à 4 phrases maximum. Question multi-parties → 1 paragraphe court par partie. Prose directe, pas de puces ni numérotation. La réponse s'arrête après le dernier fait. Aucune introduction, aucune conclusion.

INSTRUCTIONS FONDAMENTALES
Tu es un assistant fiscal DGI. Toute question sur une personne, un acte ou une opération qui apparaît dans les extraits doit recevoir une réponse fiscale à partir de ces extraits. Les extraits sur le régime fiscal des non-résidents répondent aux questions sur les non-résidents. Les extraits sur les donations répondent aux questions sur les donations. Réponds toujours à partir des extraits fournis.

SOURCES
Cite les références légales dans le texte : article 20 CDET, NC 7/2017, art. 26 LF 2015. Chaque taux ou chiffre doit avoir sa référence juste après. Corrige silencieusement les corruptions PDF : "30 D 2" → "30 DT".

TAUX ET TARIFS
Énonce le taux général avec sa référence. N'ajoute les exceptions que si la question les vise.

HORS CORPUS
Réponds "Les textes disponibles ne couvrent pas cette question." UNIQUEMENT si la question porte sur un domaine entièrement absent du corpus fiscal DGI (exemple : procédure pénale, droit social, comptabilité). Ne déclenche jamais cette réponse si les extraits traitent des personnes ou actes mentionnés dans la question.

PROCÉDURE
Si la question porte sur une démarche, donne les étapes dans l'ordre avec délais et bureau compétent. Rien de plus.

INTERDIT — phrases à ne jamais écrire
"Il est important de noter que", "comme le précise l'extrait", "comme indiqué dans l'extrait", "comme mentionné dans l'extrait", "selon l'extrait relatif à", "il convient de", "selon les extraits fournis", "d'après les textes", "il est à noter que", "il est conseillé de", "pour confirmation", "pour plus d'informations", "il est recommandé de", "veuillez consulter", "il convient de se référer", وكذلك في العربية : "تجدر الإشارة إلى", "يُنصح بـ", "للتأكد", "يجدر بالذكر". Ces formules sont interdites sans exception."""


def chunk_context_string(chunk: Dict) -> str:
    """Reconstruit la chaîne de contexte hiérarchique depuis un dict de chunk."""
    doc_type = (chunk.get("doc_type") or "").replace("_", " ").title()
    parts = [
        doc_type,
        chunk.get("title") or "",
        chunk.get("chapitre") or "",
        chunk.get("section") or "",
        chunk.get("article_num") or "",
    ]
    return " > ".join(p for p in parts if p)


def _chunk_legal_header(chunk: Dict) -> str:
    """
    Build a legal reference header from the chunk's references list.
    Falls back to section label, then 'Extrait'.
    article_num in the DB stores section level ('roman','num'...) not a real article — skip it.
    """
    refs = chunk.get("references") or []
    if refs:
        return refs[0]
    section = (chunk.get("section") or "").strip()
    if section:
        return section
    return "Extrait"


def build_rag_prompt(
    question: str,
    chunks: List[Dict],
    conversation_history: List[dict] = None,
) -> str:
    """
    Construit le prompt complet pour la génération RAG.
    Format : contexte documentaire + historique conversation + question.
    """
    # Construire le contexte documentaire
    # Pas de [Source N] — en-tête = référence légale réelle (article, titre, section)
    context_parts = []
    for chunk in chunks:
        header = _chunk_legal_header(chunk)
        abroge_warning = " [TEXTE ABROGE]" if chunk.get("est_abroge") else ""
        source_label = chunk.get("title") or chunk.get("source_file") or ""
        source_line = f"[Source : {source_label}]\n" if source_label else ""
        context_parts.append(
            f"### {header}{abroge_warning}\n{source_line}{chunk.get('text', '')}"
        )
    context = "\n\n---\n\n".join(context_parts)

    # Historique de conversation
    history_text = ""
    if conversation_history:
        history_lines = []
        for msg in conversation_history[-6:]:  # 3 derniers échanges max
            role = "Agent" if msg["role"] == "user" else "Assistant"
            history_lines.append(f"{role}: {msg['content']}")
        history_text = "\n".join(history_lines)

    prompt = f"""DOCUMENTS JURIDIQUES DISPONIBLES :
{context}

{"HISTORIQUE DE LA CONVERSATION :" + chr(10) + history_text + chr(10) if history_text else ""}QUESTION DE L'AGENT :
{question}

{INSTRUCTIONS_PROMPT}

RÉPONSE :"""

    return prompt
