"""
Interface Streamlit — RAG Fiscal DGI
Lancer : streamlit run app.py
"""
import os
import sys
from pathlib import Path
from typing import List, Dict, Generator

sys.path.insert(0, str(Path(__file__).parent))

import streamlit as st
from openai import OpenAI

from retrieval.hybrid_retriever import HybridRetriever
from generation.prompt_builder import SYSTEM_PROMPT
from config.settings import TOP_K_RETRIEVAL, TOP_N_RERANK, LLM_MODEL

OPENROUTER_API_KEY   = os.getenv("OPENROUTER_API_KEY", "")
GROQ_API_KEY         = os.getenv("GROQ_API_KEY", "")
LLM_PROVIDER         = os.getenv("LLM_PROVIDER", "openrouter")
REASONING_MAX_TOKENS = 500

PROVIDER_CONFIG = {
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "key": lambda: OPENROUTER_API_KEY},
    "groq":       {"base_url": "https://api.groq.com/openai/v1", "key": lambda: GROQ_API_KEY},
}

# ── Config page ───────────────────────────────────────────────────────────────

st.set_page_config(page_title="RAG Fiscal DGI", layout="centered")
st.title("RAG Fiscal DGI")
st.caption(f"Modele : {LLM_MODEL}")

# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.header("Parametres")
    langue_choice = st.selectbox("Langue du corpus", ["fr", "ar", "les deux"], index=0)
    top_k = st.slider("Candidats par moteur (top_k)", 3, 20, TOP_K_RETRIEVAL)
    top_n = st.slider("Chunks finaux (top_n)", 1, 10, TOP_N_RERANK)
    exclude_abroge = st.checkbox("Exclure les textes abroges", value=False)
    show_chunks = st.checkbox("Afficher les extraits recuperes", value=True)

    if st.button("Nouvelle session"):
        st.session_state.history = []
        st.session_state.messages = []
        st.rerun()

# ── Retriever (charge une seule fois) ─────────────────────────────────────────

@st.cache_resource(show_spinner="Chargement du corpus BM25...")
def load_retriever(langue: str):
    lang = None if langue == "les deux" else langue
    return HybridRetriever(langue=lang)

retriever = load_retriever(langue_choice)

# ── Prompt builder ────────────────────────────────────────────────────────────

def build_prompt(question: str, chunks: List[Dict], history: List[Dict]) -> str:
    parts = []
    for chunk in chunks:
        refs = chunk.get("references") or []
        if refs:
            label = " | ".join(" ".join(str(r).split()) for r in refs[:4])
        else:
            doc_type = chunk.get("doc_type", "document").replace("_", " ").title()
            label = f"{doc_type} — {chunk.get('title', '')}".strip(" —")
        abroge = " [ABROGE]" if chunk.get("est_abroge") else ""
        parts.append(f"[{label}]{abroge}\n{chunk.get('text', '')}")

    context = "\n\n---\n\n".join(parts)
    history_text = ""
    if history:
        lines = [
            f"{'Agent' if m['role'] == 'user' else 'Assistant'}: {m['content']}"
            for m in history[-6:]
        ]
        history_text = "\n".join(lines)

    return (
        f"DOCUMENTS JURIDIQUES DISPONIBLES :\n{context}\n\n"
        + (f"HISTORIQUE :\n{history_text}\n\n" if history_text else "")
        + f"QUESTION DE L'AGENT :\n{question}\n\nREPONSE (avec citations obligatoires) :"
    )

# ── Streaming LLM (OpenRouter ou Groq) ───────────────────────────────────────

def stream_openrouter(prompt: str, system_prompt: str) -> Generator[str, None, None]:
    cfg = PROVIDER_CONFIG.get(LLM_PROVIDER, PROVIDER_CONFIG["openrouter"])
    client = OpenAI(api_key=cfg["key"](), base_url=cfg["base_url"])

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    kwargs = dict(model=LLM_MODEL, messages=messages, max_tokens=1000,
                  temperature=0.1, stream=True)

    # Limite le thinking pour les modeles raisonnants (OpenRouter uniquement)
    if LLM_PROVIDER == "openrouter":
        if any(x in LLM_MODEL.lower() for x in ("qwen3", "r1", "thinking")):
            kwargs["extra_body"] = {"reasoning": {"max_tokens": REASONING_MAX_TOKENS}}

    # Fallbacks selon le provider
    fallbacks = {
        "openrouter": ["meta-llama/llama-3.3-70b-instruct:free", "google/gemma-3-27b-it:free"],
        "groq":       ["llama-3.1-70b-versatile", "gemma2-9b-it"],
    }
    models_to_try = [LLM_MODEL] + fallbacks.get(LLM_PROVIDER, [])

    for model in models_to_try:
        try:
            kwargs["model"] = model
            response = client.chat.completions.create(**kwargs)
            if model != LLM_MODEL:
                yield f"*(modele de secours : {model})*\n\n"
            for chunk in response:
                content = getattr(chunk.choices[0].delta, "content", None)
                if content:
                    yield content
            return
        except Exception as e:
            err = str(e)
            if "429" in err or "rate" in err.lower() or "400" in err:
                continue
            raise

    yield "Tous les modeles sont temporairement limites. Reessaye dans quelques secondes."

# ── References legales ────────────────────────────────────────────────────────

def get_refs(chunks: List[Dict]) -> List[str]:
    seen, refs = set(), []
    for c in chunks:
        for r in (c.get("references") or []):
            r = " ".join(str(r).split())
            if r and r not in seen:
                seen.add(r)
                refs.append(r)
    return refs

# ── Session state ─────────────────────────────────────────────────────────────

if "history" not in st.session_state:
    st.session_state.history = []
if "messages" not in st.session_state:
    st.session_state.messages = []

# ── Affichage historique ──────────────────────────────────────────────────────

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ── Input ─────────────────────────────────────────────────────────────────────

question = st.chat_input("Votre question fiscale...")

if question:
    # Message utilisateur
    with st.chat_message("user"):
        st.markdown(question)
    st.session_state.messages.append({"role": "user", "content": question})

    # Retrieval
    with st.spinner("Recherche dans le corpus..."):
        chunks = retriever.retrieve(
            question, top_k=top_k, top_n=top_n, exclude_abroge=exclude_abroge
        )

    # Extraits recuperes
    if show_chunks and chunks:
        with st.expander(f"{len(chunks)} extrait(s) recupere(s)", expanded=False):
            for i, c in enumerate(chunks, 1):
                score  = c.get("rrf_score") or c.get("score") or 0
                titre  = c.get("title") or ""
                lang   = c.get("langue", "")
                text   = " ".join((c.get("text") or "").split())[:200]
                abroge = "  ABROGE" if c.get("est_abroge") else ""

                st.markdown(f"**[{i}]** `{lang}` — score `{score:.3f}`{abroge}")
                if titre:
                    st.markdown(f"*{titre}*")
                st.text(text + "…")
                if i < len(chunks):
                    st.divider()

    # Generation (streaming)
    prompt = build_prompt(question, chunks, st.session_state.history)

    with st.chat_message("assistant"):
        if not chunks:
            answer = "Je ne trouve pas cette information dans les textes disponibles."
            st.markdown(answer)
        else:
            try:
                answer = st.write_stream(stream_openrouter(prompt, SYSTEM_PROMPT))
            except Exception as e:
                answer = "Service temporairement indisponible. Reessaye dans quelques secondes."
                st.warning(answer)
                st.caption(f"Erreur : {e}")

    # References
    refs = get_refs(chunks)
    if refs:
        st.caption("References : " + " | ".join(refs[:6]))

    # Mise a jour historique
    st.session_state.history.append({"role": "user",      "content": question})
    st.session_state.history.append({"role": "assistant", "content": answer})
    st.session_state.messages.append({"role": "assistant", "content": answer})
