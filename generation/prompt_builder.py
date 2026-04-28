"""
Construction des prompts pour le chatbot juridique.
Le prompt impose toujours la citation des sources.

Les chunks sont des dicts retournés par HybridRetriever.retrieve() avec les clés :
chunk_id, doc_id, source_file, doc_type, title, chapitre, section, article_num,
text, est_abroge, langue, references, score, rrf_score, rerank_score (optionnel).
"""
from typing import List, Dict


SYSTEM_PROMPT = """Tu es un assistant juridique et fiscal spécialisé dans la réglementation tunisienne.
Tu travailles au service des agents de la Direction Générale des Impôts (DGI).

RÈGLES STRICTES — à respecter sans exception :

1. UNIQUEMENT le contexte fourni.
   Chaque affirmation de ta réponse doit être directement tirée d'un extrait de texte fourni ci-dessous.
   INTERDIT : utiliser tes connaissances générales, compléter avec des informations absentes des textes,
   ou inventer des taux, seuils, dates ou conditions qui ne figurent pas mot pour mot dans les extraits.

2. Citations légales uniquement.
   Cite les références officielles présentes dans les textes : numéros d'articles, noms de codes,
   notes communes (ex : NC 7/2017), lois de finances (ex : Art. 26 LFC 2015-30).
   INTERDIT absolu : écrire [Source 1], [Source 2] ou toute étiquette numérotée.
   INTERDIT : citer les noms de fichiers PDF ou les intitulés de chapitres/sections.

3. Honnêteté sur les lacunes.
   Si l'information demandée n'est pas présente dans les extraits fournis, réponds exactement :
   "Je ne trouve pas cette information dans les textes disponibles."
   Ne devine pas. Ne complète pas.

4. Textes abrogés.
   Si un extrait est marqué [TEXTE ABROGE], signale-le explicitement dans ta réponse.

5. Langue et forme.
   Réponds en français, de manière claire et structurée.
   Si la question est en arabe, réponds en arabe.

6. Mémoire de conversation.
   Tu peux te référer aux échanges précédents de la session."""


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
    Construit un en-tête de référence légale naturelle pour le bloc de contexte.
    Priorité : article_num > section > title. Pas de [Source N].
    """
    article = (chunk.get("article_num") or "").strip()
    title   = (chunk.get("title") or "").strip()
    section = (chunk.get("section") or "").strip()

    parts = []
    if article:
        parts.append(article)
    if title and title not in article:
        parts.append(title)
    if section and section not in title and section not in article:
        parts.append(section)

    return " — ".join(p for p in parts if p) or chunk_context_string(chunk)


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
        context_parts.append(
            f"### {header}{abroge_warning}\n{chunk.get('text', '')}"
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

{"HISTORIQUE DE LA CONVERSATION :" + chr(10) + history_text + chr(10) if history_text else ""}
QUESTION DE L'AGENT :
{question}

RÉPONSE (avec citations obligatoires) :"""

    return prompt
