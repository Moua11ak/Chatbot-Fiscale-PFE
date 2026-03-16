# RAG Fiscal DGI 🏛️
Assistant conversationnel juridique et fiscal basé sur une architecture RAG hybride.
Développé dans le cadre d'un projet de modernisation de la DGI Tunisie / GIZ.

## Architecture
- **Ingestion** : PyMuPDF + Tesseract → Chunking hiérarchique → multilingual-e5-large → FAISS
- **Retrieval** : Dense (pgvectors) + BM25 + GraphRAG (Neo4j) → RRF Fusion → BGE-Reranker
- **Génération** : Mistral API (dev) → Mistral local (production)
- **Évaluation** : RAGAS

## Setup

```bash
git clone <repo>
cd rag-fiscal-dgi
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env      # puis remplir les API keys
```

## Structure
```
rag-fiscal-dgi/
├── data/               # NE PAS COMMITTER (.gitignore)
│   ├── raw/            # Documents sources (PDF, Word)
│   └── processed/      # Chunks JSON + index PgVector 
├── ingestion/          # Parser, Chunker, Embedder, Pipeline
├── retrieval/          # Dense, BM25, Graph, Hybrid, Reranker
├── generation/         # LLM client, Prompt builder, Chat engine
├── evaluation/         # RAGAS evaluation
├── api/                # FastAPI
├── config/             # Settings centralisés
├── notebooks/          # Exploration et expérimentations
└── scripts/            # Ingestion CLI, mise à jour corpus
```

## Démarrage rapide
```bash
# 1. Placer les documents dans data/raw/
# 2. Lancer l'ingestion
python scripts/ingest.py

# 3. Lancer l'API
uvicorn api.main:app --reload

# 4. Tester dans les notebooks
jupyter notebook notebooks/01_data_exploration.ipynb
```

## Ordre de travail recommandé
1. `notebooks/01_data_exploration.ipynb` — Explorer les données
2. `notebooks/02_chunking_experiments.ipynb` — Affiner le chunker
3. `notebooks/03_retrieval_experiments.ipynb` — Tester la récupération
4. `notebooks/04_rag_pipeline_test.ipynb` — Test end-to-end
