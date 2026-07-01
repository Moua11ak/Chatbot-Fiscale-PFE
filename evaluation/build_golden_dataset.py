"""
Génère un golden dataset synthétique pour évaluer le retrieval.

Output : evaluation/ground_truth.json
    [{"query": "...", "relevant_chunk_ids": ["id1", "id2"], "n_relevant": 2}, ...]

Fonctionnement :
  1. Charge les chunks + embeddings déjà stockés dans PostgreSQL (pas de re-embedding)
  2. Calcule la similarité cosine entre tous les chunks
  3. Groupe les chunks proches (seed + voisins)
  4. Demande au LLM (Groq) de générer une question FR à partir du groupe
     et de lister uniquement les chunks vraiment nécessaires à la réponse
  5. Sauvegarde ground_truth.json

Usage :
    python evaluation/build_golden_dataset.py
    python evaluation/build_golden_dataset.py --n 80 --out evaluation/ground_truth.json
    python evaluation/build_golden_dataset.py --theme "enregistrement" --n 40
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import json
import random
import re
import time
import argparse
import numpy as np
import psycopg2
import psycopg2.extras
from tqdm.auto import tqdm
from loguru import logger

from config.settings import POSTGRES_URL, GROQ_API_KEY, LLM_MODEL

GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# ── 1. Chargement des chunks + embeddings depuis PostgreSQL ───────────────────

def load_chunks(theme: str = None, langue: str = None) -> list[dict]:
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    sql = """
        SELECT chunk_id, text, source_file, section, chapitre, theme, langue, embedding
        FROM chunks
        WHERE est_abroge = FALSE
          AND text IS NOT NULL
          AND LENGTH(text) > 40
          AND embedding IS NOT NULL
    """
    params = []
    if theme:
        sql += " AND theme ILIKE %s"
        params.append(f"%{theme}%")
    if langue:
        sql += " AND langue = %s"
        params.append(langue)
    sql += " ORDER BY chunk_id"

    cur.execute(sql, params)
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    conn.close()
    logger.info(f"{len(rows)} chunks chargés depuis PostgreSQL")
    return rows


def parse_embedding(raw) -> np.ndarray:
    """Convertit le type pgvector (string ou list) en numpy float32."""
    if isinstance(raw, list):
        return np.array(raw, dtype=np.float32)
    if isinstance(raw, str):
        clean = raw.strip().lstrip("[").rstrip("]")
        return np.array(clean.split(","), dtype=np.float32)
    return np.array(raw, dtype=np.float32)


# ── 2. Similarité cosine sur les embeddings stockés ──────────────────────────

def build_similarity_matrix(chunks: list[dict]) -> np.ndarray:
    logger.info("Calcul de la matrice de similarité cosine...")
    embeddings = np.stack([parse_embedding(c["embedding"]) for c in chunks])
    # Les embeddings sont déjà normalisés (normalize_embeddings=True à l'ingestion)
    sim = embeddings @ embeddings.T
    logger.info(f"Matrice {sim.shape} calculée")
    return sim


# ── 3. Construction des groupes ───────────────────────────────────────────────

def build_groups(
    chunks: list[dict],
    sim: np.ndarray,
    n: int,
    seed: int = 42,
) -> list[list[int]]:
    """
    Crée n groupes de chunks proches, JAMAIS mélangés entre langues.
    Un groupe est composé uniquement de chunks de la même langue que le seed —
    sinon le LLM génère une question dans une langue alors que le chunk pertinent
    est dans l'autre, et la question devient invérifiable par le retriever
    (le BM25/embedding FR ne matche pas un chunk AR, et inversement).
    Distribution volontairement mixte : single-chunk ET multi-chunk.
    """
    random.seed(seed)
    np.random.seed(seed)

    SIZE_DIST = [1, 2, 2, 3, 3, 3, 4, 5]
    n_chunks = len(chunks)
    langues = np.array([(c.get("langue") or "fr") for c in chunks])
    groups = []

    for _ in range(n):
        seed_idx = random.randrange(n_chunks)
        seed_lang = langues[seed_idx]
        group_size = random.choice(SIZE_DIST)

        # Masque : seuls les chunks de la même langue que le seed sont éligibles
        masked_sim = np.where(langues == seed_lang, sim[seed_idx], -np.inf)
        neighbors = np.argsort(-masked_sim)[:group_size]

        seen = set()
        group = []
        for idx in neighbors:
            if int(idx) not in seen:
                seen.add(int(idx))
                group.append(int(idx))
        groups.append(group)

    single = sum(1 for g in groups if len(g) == 1)
    multi = len(groups) - single
    n_fr = sum(1 for g in groups if langues[g[0]] == "fr")
    n_ar = len(groups) - n_fr
    logger.info(
        f"{len(groups)} groupes : {single} single-chunk, {multi} multi-chunk "
        f"| {n_fr} FR, {n_ar} AR"
    )
    return groups


# ── 4. Appel LLM ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT_FR = (
    "Tu es un expert en droit fiscal tunisien qui construit un dataset d'évaluation "
    "pour un système de recherche documentaire. Tu réponds UNIQUEMENT en français. "
    "Tu produis uniquement du JSON valide."
)

SYSTEM_PROMPT_AR = (
    "أنت خبير في القانون الجبائي التونسي تقوم ببناء مجموعة بيانات تقييم لنظام بحث وثائقي. "
    "يجب أن تجيب باللغة العربية فقط. أنتج فقط JSON صالح."
)

QUESTION_PROMPT_FR = """\
Voici des extraits numérotés de fiches documentaires fiscales tunisiennes, EN FRANÇAIS :

{passages}

TÂCHE : Rédige UNE question fiscale précise EN FRANÇAIS qu'un contribuable ou un agent DGI
pourrait poser, et à laquelle on ne peut répondre correctement qu'en consultant les extraits listés.

Règles :
- La question doit être naturelle (comme posée à un assistant), PAS une paraphrase des extraits.
- Si un seul extrait suffit vraiment à répondre, c'est correct — n'en liste qu'un.
- Liste UNIQUEMENT les numéros d'extraits indispensables. Retire ceux qui sont accessoires.
- La question DOIT être rédigée en français, sans aucun mot arabe.

Réponds UNIQUEMENT avec ce JSON, sans markdown, sans commentaire :
{{"question": "...", "required_passages": [<numéros entiers>]}}"""

QUESTION_PROMPT_AR = """\
فيما يلي مقتطفات مرقمة من بطاقات وثائقية جبائية تونسية، باللغة العربية:

{passages}

المهمة: اكتب سؤالاً جبائياً دقيقاً باللغة العربية يمكن أن يطرحه مكلف بالضريبة أو عون بالإدارة
الجبائية، ولا يمكن الإجابة عليه بشكل صحيح إلا بالرجوع إلى المقتطفات المذكورة.

القواعد:
- يجب أن يكون السؤال طبيعياً (كما لو طُرح على مساعد)، وليس إعادة صياغة للمقتطفات.
- إذا كان مقتطف واحد كافياً فعلاً للإجابة، فهذا صحيح — اذكر رقمه فقط.
- اذكر فقط أرقام المقتطفات الضرورية. احذف أي مقتطف غير أساسي.
- يجب أن يكون السؤال مكتوباً باللغة العربية بالكامل، دون أي كلمة فرنسية.

أجب فقط بهذا JSON، دون markdown ودون أي تعليق:
{{"question": "...", "required_passages": [<أرقام صحيحة>]}}"""


def call_groq(passages_text: str, langue: str = "fr", retries: int = 2) -> str | None:
    from openai import OpenAI
    client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)

    if langue == "ar":
        system_prompt = SYSTEM_PROMPT_AR
        prompt = QUESTION_PROMPT_AR.format(passages=passages_text)
    else:
        system_prompt = SYSTEM_PROMPT_FR
        prompt = QUESTION_PROMPT_FR.format(passages=passages_text)

    for attempt in range(retries + 1):
        try:
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user",   "content": prompt},
                ],
                max_tokens=300,
                temperature=0.5,
            )
            return resp.choices[0].message.content
        except Exception as e:
            if attempt < retries:
                logger.warning(f"Groq erreur (tentative {attempt+1}) : {e} — retry dans 3s")
                time.sleep(3)
            else:
                logger.error(f"Groq échec définitif : {e}")
                return None


def parse_llm_output(raw: str, group: list[int], chunks: list[dict], langue: str) -> dict | None:
    """Parse la sortie JSON du LLM et retourne l'entrée golden ou None si invalide."""
    try:
        clean = re.sub(r"```json|```", "", raw or "").strip()
        parsed = json.loads(clean)
        question = (parsed.get("question") or "").strip()
        req = parsed.get("required_passages", [])

        if not question or not isinstance(req, list):
            return None

        relevant_ids = []
        for i in req:
            if isinstance(i, int) and 0 <= i < len(group):
                relevant_ids.append(chunks[group[i]]["chunk_id"])

        if not question or not relevant_ids:
            return None

        return {
            "query":               question,
            "relevant_chunk_ids":  relevant_ids,
            "n_relevant":          len(relevant_ids),
            "langue":              langue,
        }
    except Exception as e:
        logger.debug(f"Parse JSON échoué : {e} | raw={raw[:100]}")
        return None


# ── 5. Pipeline principal ─────────────────────────────────────────────────────

def build_dataset(
    n: int = 100,
    theme: str = None,
    langue: str = None,
    out_path: str = None,
    delay: float = 0.3,
) -> list[dict]:

    if out_path is None:
        out_path = os.path.join(os.path.dirname(__file__), "ground_truth.json")

    # Chargement
    chunks = load_chunks(theme=theme, langue=langue)
    if len(chunks) < 2:
        raise ValueError(f"Pas assez de chunks ({len(chunks)}) pour générer un dataset.")

    # Similarité
    sim = build_similarity_matrix(chunks)

    # Groupes
    groups = build_groups(chunks, sim, n=n)

    # Génération
    dataset = []
    skipped = 0

    for group in tqdm(groups, desc="Génération questions"):
        group_langue = chunks[group[0]].get("langue") or "fr"

        passages = "\n\n".join(
            f"[{i}] (source: {chunks[idx]['source_file']} | section: {(chunks[idx].get('section') or '')[:60]})\n"
            f"{(chunks[idx].get('text') or '')[:400]}"
            for i, idx in enumerate(group)
        )

        raw = call_groq(passages, langue=group_langue)
        entry = parse_llm_output(raw, group, chunks, langue=group_langue)

        if entry:
            dataset.append(entry)
        else:
            skipped += 1

        if delay > 0:
            time.sleep(delay)

    # Sauvegarde
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(dataset, f, indent=2, ensure_ascii=False)

    single = sum(1 for d in dataset if d["n_relevant"] == 1)
    multi  = len(dataset) - single
    n_fr   = sum(1 for d in dataset if d["langue"] == "fr")
    n_ar   = len(dataset) - n_fr
    logger.success(
        f"\n{'='*60}\n"
        f"  {len(dataset)} questions générées ({skipped} ignorées)\n"
        f"  single-chunk : {single}  |  multi-chunk : {multi}\n"
        f"  FR : {n_fr}  |  AR : {n_ar}\n"
        f"  Fichier      : {out_path}\n"
        f"{'='*60}"
    )
    return dataset


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Génère le golden dataset pour l'évaluation retrieval.")
    parser.add_argument("--n",      type=int,   default=100,   help="Nombre de questions à générer (défaut: 100)")
    parser.add_argument("--theme",  type=str,   default=None,  help="Filtre par thème (ex: enregistrement)")
    parser.add_argument("--langue", type=str,   default=None,  choices=["fr", "ar"], help="Filtre par langue (défaut: fr+ar mélangés, jamais dans le même groupe)")
    parser.add_argument("--out",    type=str,   default=None,  help="Chemin de sortie (défaut: evaluation/ground_truth.json)")
    parser.add_argument("--delay",  type=float, default=0.3,   help="Délai entre appels Groq en secondes (défaut: 0.3)")
    args = parser.parse_args()

    build_dataset(n=args.n, theme=args.theme, langue=args.langue, out_path=args.out, delay=args.delay)
