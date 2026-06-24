"""
Moteur de conversation — gère le contexte multi-tours et orchestre le pipeline RAG complet.
"""
from typing import List, Dict
from loguru import logger
from generation.llm_client import get_llm_response
from generation.prompt_builder import build_rag_prompt, chunk_context_string, SYSTEM_PROMPT


class ChatEngine:
    """
    Gère une session de conversation complète avec mémoire multi-tours.
    Utilisé par l'API FastAPI pour chaque session utilisateur.
    """
    def __init__(self, retriever=None):
        self.conversation_history: List[dict] = []
        self.retriever = retriever  # injecté depuis l'API

    def chat(self, question: str) -> dict:
        """
        Traite une question utilisateur et retourne la réponse avec les sources.
        """
        logger.info(f"Question reçue : {question[:80]}...")

        # 1. Récupération des chunks pertinents
        if self.retriever:
            chunks: List[Dict] = self.retriever.retrieve(question)
        else:
            chunks = []
            logger.warning("Aucun retriever configuré — réponse sans contexte documentaire")

        # 2. Construction du prompt
        prompt = build_rag_prompt(question, chunks, self.conversation_history)

        # 3. Génération de la réponse
        response = get_llm_response(prompt, system_prompt=SYSTEM_PROMPT)

        # 4. Mise à jour de l'historique
        self.conversation_history.append({"role": "user", "content": question})
        self.conversation_history.append({"role": "assistant", "content": response})

        # 5. Extraire les sources utilisées (chunks sont des dicts)
        sources = [
            {
                "source": chunk_context_string(c),
                "article": c.get("article_num"),
                "est_abroge": c.get("est_abroge", False),
            }
            for c in chunks
        ]

        return {
            "question": question,
            "response": response,
            "sources": sources,
            "n_chunks_used": len(chunks),
        }

    def reset(self):
        """Réinitialise l'historique de conversation (nouvelle session)."""
        self.conversation_history = []
        logger.info("Session réinitialisée")


