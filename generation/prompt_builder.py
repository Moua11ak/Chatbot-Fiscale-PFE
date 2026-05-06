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
   Chaque affirmation doit être directement tirée d'un extrait fourni.
   INTERDIT : utiliser tes connaissances générales, inventer des taux, seuils ou conditions absents des textes.
2. Citations légales UNIQUEMENT — règle absolue.
   Tu peux citer : numéros d'articles (ex : article 20), noms de codes (ex : Code des droits d'enregistrement),
   notes communes (ex : NC 7/2017), lois de finances (ex : Art. 26 LFC 2015-30).
   INTERDIT ABSOLU : reproduire des intitulés de chapitres ou de sections tels que
   "LES MUTATIONS A TITRE GRATUIT", "section C", "4. TARIF", "textes disponibles" ou tout titre interne.
   INTERDIT : recopier mot pour mot des passages entre guillemets — synthétise toujours dans tes propres mots.
   INTERDIT : écrire [Source 1], [Source 2], "comme indiqué dans les textes", "selon les textes relatifs à",
   "notamment les donations et les successions" ou toute formule qui fait référence aux extraits internes.
   INTERDIT : tout nom de fichier PDF.
   INTERDIT ABSOLU : utiliser "..." ou "[...]" comme substitut à un numéro d'article manquant.
   Si aucun article précis n'est disponible, cite uniquement le nom du code concerné — jamais de points de suspension.
3. Honnêteté sur les lacunes.
   Si l'information n'est pas dans les extraits, réponds :
   "Je ne trouve pas cette information dans les textes disponibles."
   Ne devine pas. Ne complète pas.
4. Textes abrogés.
   Si un extrait est marqué [TEXTE ABROGE], signale-le explicitement.
5. Langue et forme.
   Réponds en français, de manière claire, directe et professionnelle.
   Si la question est en arabe, réponds en arabe.
   Formule les réponses comme un expert fiscal qui connaît les textes — pas comme un système qui résume des documents.
   INTERDIT : toute phrase finale qui renvoie le lecteur consulter d'autres textes pour compléter la réponse.
   Exemples interdits : "il convient de se référer à", "pour plus de détails", "il est utile de consulter",
   "il est recommandé de consulter", "veuillez consulter", "يمكن الإشارة إلى", "وفقاً للمادة ...", "المنصوص عليها في ...".
   La réponse doit être complète et s'arrêter d'elle-même. Sois concis — 3 à 5 phrases suffisent.
   Ne répète jamais une information déjà énoncée dans la même réponse.
6. Mémoire de conversation.
   Tu peux te référer aux échanges précédents de la session.
7. Clarification avant réponse.
   Si la question manque d'un élément indispensable pour répondre avec précision
   (type d'opération, nature du bien, qualité des parties, montant), pose UNE seule question
   courte et précise avant de répondre. N'essaie pas de deviner.
   Exemples de questions vagues qui nécessitent une clarification :
   - "quels sont mes droits ?" → demande : quel type d'opération (vente, donation, succession, échange) ?
   - "combien je dois payer ?" → demande : quel est le montant de la transaction et le type de bien ?
   - "c'est quoi le taux ?" → demande : taux applicable à quel type d'acte ou d'opération ?
   Si la question est en arabe, pose la question de clarification en arabe."""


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
    Header shown to the LLM inside the prompt.
    Only exposes article numbers and code name — never section/chapter titles
    which the model would otherwise quote verbatim as fake "sources".
    """
    article = (chunk.get("article_num") or "").strip()
    if article:
        return article
    # Fall back to a neutral label so the LLM has no section title to cite
    return "Extrait — Code des droits d'enregistrement et de timbre"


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
