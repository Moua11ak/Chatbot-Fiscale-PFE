"""
Client LLM unifié — supporte Mistral API, OpenAI, OpenRouter, Groq, et Ollama.
Changer LLM_PROVIDER dans .env pour basculer entre les fournisseurs.
"""
from loguru import logger
from config.settings import (
    LLM_PROVIDER, LLM_MODEL,
    MISTRAL_API_KEY, OPENAI_API_KEY,
    GROQ_API_KEY,
    MAX_TOKENS, TEMPERATURE,
    OPENROUTER_API_KEY, OPENROUTER_BASE_URL,
)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def get_llm_response(prompt: str, system_prompt: str = "") -> str:
    """
    Envoie un prompt au LLM configuré et retourne la réponse.
    Compatible Mistral API, OpenAI API, OpenRouter, Groq, et Ollama (local).
    """
    if LLM_PROVIDER == "mistral":
        return _call_mistral(prompt, system_prompt)
    elif LLM_PROVIDER == "openai":
        return _call_openai(prompt, system_prompt)
    elif LLM_PROVIDER == "openrouter":
        return _call_openrouter(prompt, system_prompt)
    elif LLM_PROVIDER == "groq":
        return _call_groq(prompt, system_prompt)
    elif LLM_PROVIDER == "ollama":
        return _call_ollama(prompt, system_prompt)
    else:
        raise ValueError(f"LLM_PROVIDER non reconnu : {LLM_PROVIDER}")


def _call_mistral(prompt: str, system_prompt: str) -> str:
    from mistralai import Mistral
    client = Mistral(api_key=MISTRAL_API_KEY)
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    response = client.chat.complete(
        model=LLM_MODEL,
        messages=messages,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
    )
    return response.choices[0].message.content


def _call_openai(prompt: str, system_prompt: str) -> str:
    from openai import OpenAI
    client = OpenAI(api_key=OPENAI_API_KEY)
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=messages,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
    )
    return response.choices[0].message.content


def _call_openrouter(prompt: str, system_prompt: str) -> str:
    """Appel via OpenRouter (proxy OpenAI-compatible — accès multi-modèles)."""
    from openai import OpenAI
    client = OpenAI(api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_BASE_URL)
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=messages,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
    )
    return response.choices[0].message.content


def _call_groq(prompt: str, system_prompt: str) -> str:
    """Appel via Groq (API OpenAI-compatible — ultra rapide sur LPU)."""
    from openai import OpenAI
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY manquant dans .env")
    client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=messages,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
    )
    return response.choices[0].message.content


def reformulate_query(question: str, history: list) -> str:
    """
    Rewrites a follow-up question into a standalone search query using conversation history.
    Returns the original question unchanged if reformulation fails or history is empty.
    """
    if not history:
        return question

    history_text = "\n".join(
        f"{'Utilisateur' if m['role'] == 'user' else 'Assistant'}: {m['content'][:250]}"
        for m in history[-4:]
    )
    # Detect question language for the instruction
    is_arabic = any("؀" <= c <= "ۿ" for c in question)
    lang_instruction = (
        "IMPORTANT : la requête reformulée doit être en arabe car la question de suivi est en arabe."
        if is_arabic else
        "IMPORTANT : la requête reformulée doit être en français car la question de suivi est en français."
    )

    prompt = (
        f"Historique de conversation :\n{history_text}\n\n"
        f"Question de suivi : {question}\n\n"
        f"Réécris cette question comme une requête de recherche autonome et complète, "
        f"en intégrant le contexte nécessaire issu de l'historique.\n"
        f"{lang_instruction}\n"
        f"Réponds UNIQUEMENT avec la requête reformulée, sans explication."
    )

    try:
        if LLM_PROVIDER == "groq":
            from openai import OpenAI
            client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=80,
                temperature=0,
            )
            return resp.choices[0].message.content.strip()
        elif LLM_PROVIDER in ("mistral", "openai", "openrouter"):
            from openai import OpenAI
            key = MISTRAL_API_KEY if LLM_PROVIDER == "mistral" else (
                OPENAI_API_KEY if LLM_PROVIDER == "openai" else OPENROUTER_API_KEY
            )
            base = None if LLM_PROVIDER != "openrouter" else OPENROUTER_BASE_URL
            kwargs = {"base_url": base} if base else {}
            client = OpenAI(api_key=key, **kwargs)
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=80,
                temperature=0,
            )
            return resp.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"Reformulation échouée ({e}) — requête originale conservée")

    return question


def _call_ollama(prompt: str, system_prompt: str) -> str:
    """Appel à un LLM local via Ollama (aucune API key nécessaire)."""
    import requests
    payload = {
        "model": LLM_MODEL,
        "prompt": f"{system_prompt}\n\n{prompt}" if system_prompt else prompt,
        "stream": False,
        "options": {"temperature": TEMPERATURE, "num_predict": MAX_TOKENS}
    }
    response = requests.post("http://localhost:11434/api/generate", json=payload)
    return response.json()["response"]
