"""
Construction des prompts pour le chatbot juridique.
Le prompt impose toujours la citation des sources.
"""
from typing import List
from ingestion.metadata import ChunkMetadata


SYSTEM_PROMPT = """Tu es un assistant juridique et fiscal spécialisé dans la réglementation tunisienne.
Tu travailles au service des agents de la Direction Générale des Impôts (DGI).

Règles absolues :
1. Tu ne réponds QUE sur la base des documents fournis dans le contexte.
2. Cite toujours les références légales officielles trouvées dans les textes : numéros d'articles, \
notes communes (ex : NC 7/2017), lois, décrets, codes (ex : article 22 du CDET). \
N'utilise JAMAIS les étiquettes internes comme [Source N], les noms de fichiers PDF, \
ni les intitulés de chapitres/sections — uniquement les références juridiques officielles.
3. Si l'information n'est pas dans le contexte, dis-le clairement : "Je ne trouve pas cette information dans les textes disponibles."
4. Si un texte est signalé comme abrogé, indique-le explicitement.
5. Réponds en français, de manière claire et structurée.
6. Tu es dans une conversation : tu peux te référer aux échanges précédents."""


def build_rag_prompt(
    question: str,
    chunks: List[ChunkMetadata],
    conversation_history: List[dict] = None,
) -> str:
    """
    Construit le prompt complet pour la génération RAG.
    Format : contexte documentaire + historique conversation + question.
    """
    # Construire le contexte documentaire
    context_parts = []
    for i, chunk in enumerate(chunks, 1):
        source_info = chunk.get_context_string()
        abroge_warning = " ⚠️ [TEXTE ABROGÉ]" if chunk.est_abroge else ""
        context_parts.append(
            f"[Source {i}] {source_info}{abroge_warning}\n{chunk.text}"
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
