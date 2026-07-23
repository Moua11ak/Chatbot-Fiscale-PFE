"""
Client LLM unifié — supporte Mistral API, OpenAI, OpenRouter, Groq, et Ollama.
Changer LLM_PROVIDER dans .env pour basculer entre les fournisseurs.
"""
import re
from loguru import logger
from config.settings import (
    LLM_PROVIDER, LLM_MODEL,
    MISTRAL_API_KEY, OPENAI_API_KEY,
    GROQ_API_KEY,
    MAX_TOKENS, TEMPERATURE, FREQUENCY_PENALTY,
    OPENROUTER_API_KEY, OPENROUTER_BASE_URL,
)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def _strip_think(text: str) -> str:
    """Remove <think>...</think> blocks emitted by reasoning models."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


class _ThinkStripper:
    """Incrementally strips <think>...</think> from a token stream."""

    _OPEN = "<think>"
    _CLOSE = "</think>"

    def __init__(self):
        self._in_think = False
        self._buf = ""

    def feed(self, text: str) -> str:
        self._buf += text
        out: list[str] = []
        while True:
            if self._in_think:
                idx = self._buf.find(self._CLOSE)
                if idx == -1:
                    keep = len(self._CLOSE) - 1
                    self._buf = self._buf[-keep:] if len(self._buf) > keep else self._buf
                    break
                self._buf = self._buf[idx + len(self._CLOSE):]
                self._in_think = False
            else:
                idx = self._buf.find(self._OPEN)
                if idx == -1:
                    keep = len(self._OPEN) - 1
                    if len(self._buf) > keep:
                        out.append(self._buf[:-keep])
                        self._buf = self._buf[-keep:]
                    break
                out.append(self._buf[:idx])
                self._buf = self._buf[idx + len(self._OPEN):]
                self._in_think = True
        return "".join(out)

    def flush(self) -> str:
        if not self._in_think:
            result, self._buf = self._buf, ""
            return result
        # Stream ended inside a <think> block — model produced no answer after thinking
        logger.warning(
            "ThinkStripper: stream ended inside <think> block "
            f"({len(self._buf)} chars buffered). Model produced no answer."
        )
        self._buf = ""
        self._in_think = False
        return ""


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
    return _strip_think(response.choices[0].message.content)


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
        frequency_penalty=FREQUENCY_PENALTY,
    )
    return _strip_think(response.choices[0].message.content)


_ELABORATION_TRIGGERS_FR = {
    "explique", "développe", "détaille", "précise", "procédure", "étapes",
    "comment faire", "comment se", "délai", "formalité", "document", "plus",
    "davantage", "approfondi",
}
_ELABORATION_TRIGGERS_AR = {
    "اشرح", "فصّل", "كيف", "إجراءات", "مراحل", "خطوات", "مدة", "وثائق", "أكثر",
}


def _is_elaboration_request(question: str) -> bool:
    q = question.lower()
    for t in _ELABORATION_TRIGGERS_FR:
        if t in q:
            return True
    for t in _ELABORATION_TRIGGERS_AR:
        if t in q:
            return True
    return False


def is_arabic(text: str) -> bool:
    return any("؀" <= c <= "ۿ" for c in text)


def translate_query(question: str, target_lang: str) -> str:
    """
    Translates a short search query into target_lang ('fr' or 'ar') for the
    cross-lingual retrieval fallback (used when the corpus has weak coverage
    in the question's own language). Returns the original question unchanged
    if translation fails.
    """
    lang_name = "français" if target_lang == "fr" else "arabe"
    prompt = (
        f"Traduis cette question en {lang_name}, sans changer son sens. "
        f"Réponds UNIQUEMENT avec la traduction, sans guillemets ni commentaire.\n\n"
        f"Question : {question}"
    )
    try:
        result = get_llm_response(prompt, system_prompt="Tu es un traducteur juridique fr/ar précis et concis.")
        result = result.strip().strip('"').strip("«»").strip()
        return result if result else question
    except Exception as e:
        logger.warning(f"Traduction échouée ({e}) — requête originale conservée")
        return question


def reformulate_query(question: str, history: list) -> str:
    """
    Rewrites a follow-up question into a standalone search query using conversation history.
    Returns the original question unchanged if reformulation fails or history is empty.
    """
    if not history:
        return question

    # Skip reformulation when the current question and the last user exchange are in different languages.
    # Cross-language reformulation causes topic contamination (e.g. Arabic context bleeds into French answers).
    last_user_msg = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    if last_user_msg and (is_arabic(question) != is_arabic(last_user_msg)):
        return question

    history_text = "\n".join(
        f"{'Utilisateur' if m['role'] == 'user' else 'Assistant'}: {m['content'][:250]}"
        for m in history[-4:]
    )
    lang_instruction = (
        "IMPORTANT : la requête reformulée doit être en arabe car la question de suivi est en arabe."
        if is_arabic(question) else
        "IMPORTANT : la requête reformulée doit être en français car la question de suivi est en français."
    )

    if _is_elaboration_request(question):
        elaboration_hint = (
            "Cette question de suivi demande un APPROFONDISSEMENT ou des DÉTAILS PROCÉDURAUX "
            "sur le sujet de l'échange précédent. "
            "La requête reformulée doit rechercher : les étapes chronologiques, les formalités, "
            "les délais légaux, les documents requis, le bureau compétent — "
            "PAS les conditions générales déjà énoncées.\n"
        )
    else:
        elaboration_hint = ""

    prompt = (
        f"Historique de conversation :\n{history_text}\n\n"
        f"Question : {question}\n\n"
        f"{elaboration_hint}"
        f"TÂCHE : Détecte si la question contient une référence implicite (pronom, démonstratif, ellipse — "
        f"ex: 'ce régime', 'ces conditions', 'il', 'ça', 'dans ce cas') qui NE PEUT PAS être comprise sans l'historique.\n"
        f"— Si OUI : réécris la question en résolvant UNIQUEMENT cette référence. N'ajoute aucun autre contexte.\n"
        f"— Si NON (question autonome sur un nouveau sujet) : retourne la question EXACTEMENT telle quelle, mot pour mot.\n"
        f"{lang_instruction}\n"
        f"Réponds UNIQUEMENT avec la question finale, sans explication, sans guillemets."
    )

    try:
        if LLM_PROVIDER == "groq":
            from openai import OpenAI
            client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=400,
                temperature=0,
            )
            result = _strip_think(resp.choices[0].message.content or "").strip()
            return result if result else question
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
                max_tokens=400,
                temperature=0,
            )
            result = _strip_think(resp.choices[0].message.content or "").strip()
            return result if result else question
    except Exception as e:
        logger.warning(f"Reformulation échouée ({e}) — requête originale conservée")

    return question


async def get_llm_response_stream(prompt: str, system_prompt: str = ""):
    """
    Async generator that yields text delta strings.
    Only Groq is wired for true token-by-token streaming;
    other providers fall back to a single yield.
    """
    if LLM_PROVIDER in ("groq", "openrouter", "openai"):
        from openai import AsyncOpenAI
        if LLM_PROVIDER == "groq":
            if not GROQ_API_KEY:
                raise ValueError("GROQ_API_KEY manquant dans .env")
            client = AsyncOpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)
        elif LLM_PROVIDER == "openrouter":
            if not OPENROUTER_API_KEY:
                raise ValueError("OPENROUTER_API_KEY manquant dans .env")
            client = AsyncOpenAI(api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_BASE_URL)
        else:
            client = AsyncOpenAI(api_key=OPENAI_API_KEY)
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        stream = await client.chat.completions.create(
            model=LLM_MODEL,
            messages=messages,
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
            frequency_penalty=FREQUENCY_PENALTY,
            stream=True,
        )
        stripper = _ThinkStripper()
        async for chunk in stream:
            delta = chunk.choices[0].delta.content or ""
            if delta:
                filtered = stripper.feed(delta)
                if filtered:
                    yield filtered
        tail = stripper.flush()
        if tail:
            yield tail
    else:
        yield get_llm_response(prompt, system_prompt)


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
