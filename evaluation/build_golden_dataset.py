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

def load_chunks(theme: str = None) -> list[dict]:
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    sql = """
        SELECT chunk_id, text, source_file, section, chapitre, theme, embedding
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
    Crée n groupes de chunks proches.
    Distribution volontairement mixte : single-chunk ET multi-chunk.
    """
    random.seed(seed)
    np.random.seed(seed)

    # Distribution des tailles : plus de multi-chunk que single
    SIZE_DIST = [1, 2, 2, 3, 3, 3, 4, 5]
    n_chunks = len(chunks)
    groups = []

    for _ in range(n):
        seed_idx = random.randrange(n_chunks)
        group_size = random.choice(SIZE_DIST)
        # Top voisins par similarité (seed est son propre meilleur voisin)
        neighbors = np.argsort(-sim[seed_idx])[:group_size]
        # Déduplique en gardant l'ordre
        seen = set()
        group = []
        for idx in neighbors:
            if int(idx) not in seen:
                seen.add(int(idx))
                group.append(int(idx))
        groups.append(group)

    single = sum(1 for g in groups if len(g) == 1)
    multi = len(groups) - single
    logger.info(f"{len(groups)} groupes : {single} single-chunk, {multi} multi-chunk")
    return groups


# ── 4. Appel LLM ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = (
    "Tu es un expert en droit fiscal tunisien qui construit un dataset d'évaluation "
    "pour un système de recherche documentaire. Tu produis uniquement du JSON valide."
)

QUESTION_PROMPT = """\
Voici des extraits numérotés de fiches documentaires fiscales tunisiennes :

{passages}

TÂCHE : Rédige UNE question fiscale précise qu'un contribuable ou un agent DGI pourrait poser,
et à laquelle on ne peut répondre correctement qu'en consultant les extraits listés.

Règles :
- La question doit être naturelle (comme posée à un assistant), PAS une paraphrase des extraits.
- Si un seul extrait suffit vraiment à répondre, c'est correct — n'en liste qu'un.
- Liste UNIQUEMENT les numéros d'extraits indispensables. Retire ceux qui sont accessoires.
- La question doit être en français (ou arabe si les extraits sont en arabe).

Réponds UNIQUEMENT avec ce JSON, sans markdown, sans commentaire :
{{"question": "...", "required_passages": [<numéros entiers>]}}"""


def call_groq(passages_text: str, retries: int = 2) -> str | None:
    from openai import OpenAI
    client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)
    prompt = QUESTION_PROMPT.format(passages=passages_text)

    for attempt in range(retries + 1):
        try:
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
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


def parse_llm_output(raw: str, group: list[int], chunks: list[dict]) -> dict | None:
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
        }
    except Exception as e:
        logger.debug(f"Parse JSON échoué : {e} | raw={raw[:100]}")
        return None


# ── 5. Pipeline principal ─────────────────────────────────────────────────────

def build_dataset(
    n: int = 100,
    theme: str = None,
    out_path: str = None,
    delay: float = 0.3,
) -> list[dict]:

    if out_path is None:
        out_path = os.path.join(os.path.dirname(__file__), "ground_truth.json")

    # Chargement
    chunks = load_chunks(theme=theme)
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
        passages = "\n\n".join(
            f"[{i}] (source: {chunks[idx]['source_file']} | section: {(chunks[idx].get('section') or '')[:60]})\n"
            f"{(chunks[idx].get('text') or '')[:400]}"
            for i, idx in enumerate(group)
        )

        raw = call_groq(passages)
        entry = parse_llm_output(raw, group, chunks)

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
    logger.success(
        f"\n{'='*60}\n"
        f"  {len(dataset)} questions générées ({skipped} ignorées)\n"
        f"  single-chunk : {single}  |  multi-chunk : {multi}\n"
        f"  Fichier      : {out_path}\n"
        f"{'='*60}"
    )
    return dataset


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Génère le golden dataset pour l'évaluation retrieval.")
    parser.add_argument("--n",     type=int,   default=100,   help="Nombre de questions à générer (défaut: 100)")
    parser.add_argument("--theme", type=str,   default=None,  help="Filtre par thème (ex: enregistrement)")
    parser.add_argument("--out",   type=str,   default=None,  help="Chemin de sortie (défaut: evaluation/ground_truth.json)")
    parser.add_argument("--delay", type=float, default=0.3,   help="Délai entre appels Groq en secondes (défaut: 0.3)")
    args = parser.parse_args()

    build_dataset(n=args.n, theme=args.theme, out_path=args.out, delay=args.delay)
