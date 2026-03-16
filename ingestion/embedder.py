"""
Génération des embeddings pour les chunks juridiques.
Modèle par défaut : intfloat/multilingual-e5-large
Stratégie : encoder le texte du chunk enrichi avec son contexte hiérarchique.
"""
from sentence_transformers import SentenceTransformer
from typing import List
import numpy as np
import faiss
import pickle
import os
from loguru import logger
from ingestion.metadata import ChunkMetadata
from config.settings import EMBEDDING_MODEL, FAISS_INDEX_PATH


_model: SentenceTransformer = None


def get_model() -> SentenceTransformer:
    """Charge le modèle d'embeddings (singleton — chargé une seule fois)."""
    global _model
    if _model is None:
        logger.info(f"Chargement du modèle d'embeddings : {EMBEDDING_MODEL}")
        _model = SentenceTransformer(EMBEDDING_MODEL)
        logger.info("Modèle chargé ✅")
    return _model


def build_embedding_text(chunk: ChunkMetadata) -> str:
    """
    Construit le texte à encoder pour un chunk.
    On enrichit le texte avec le contexte hiérarchique pour améliorer la qualité des embeddings.
    Format : "passage: <contexte> \n <texte>"  (prefix requis par multilingual-e5)
    """
    context = chunk.get_context_string()
    return f"passage: {context}\n{chunk.text}"


def embed_chunks(chunks: List[ChunkMetadata], batch_size: int = 32) -> np.ndarray:
    """
    Génère les embeddings pour une liste de chunks.
    Retourne un array numpy de shape (n_chunks, embedding_dim).
    """
    model = get_model()
    texts = [build_embedding_text(c) for c in chunks]
    logger.info(f"Génération de {len(texts)} embeddings (batch_size={batch_size})...")
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=True,
        normalize_embeddings=True,  # Nécessaire pour la similarité cosinus avec FAISS
    )
    logger.info(f"Embeddings générés : shape={embeddings.shape}")
    return embeddings


def embed_query(query: str) -> np.ndarray:
    """
    Encode une question utilisateur pour la recherche.
    Utilise le prefix "query:" requis par multilingual-e5.
    """
    model = get_model()
    return model.encode(
        f"query: {query}",
        normalize_embeddings=True
    )


def build_faiss_index(embeddings: np.ndarray) -> faiss.IndexFlatIP:
    """
    Construit un index FAISS pour la recherche par similarité cosinus.
    IndexFlatIP = Inner Product (équivalent cosinus si embeddings normalisés).
    """
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings.astype(np.float32))
    logger.info(f"Index FAISS créé : {index.ntotal} vecteurs, dim={dim}")
    return index


def save_index(index: faiss.IndexFlatIP, chunks: List[ChunkMetadata],
               index_path: str = FAISS_INDEX_PATH):
    """Sauvegarde l'index FAISS et les chunks associés sur disque."""
    os.makedirs(os.path.dirname(index_path), exist_ok=True)
    faiss.write_index(index, index_path)
    chunks_path = index_path.replace(".faiss", "_chunks.pkl")
    with open(chunks_path, "wb") as f:
        pickle.dump(chunks, f)
    logger.info(f"Index sauvegardé : {index_path}")
    logger.info(f"Chunks sauvegardés : {chunks_path}")


def load_index(index_path: str = FAISS_INDEX_PATH):
    """Charge un index FAISS et les chunks associés depuis le disque."""
    index = faiss.read_index(index_path)
    chunks_path = index_path.replace(".faiss", "_chunks.pkl")
    with open(chunks_path, "rb") as f:
        chunks = pickle.load(f)
    logger.info(f"Index chargé : {index.ntotal} vecteurs")
    return index, chunks
