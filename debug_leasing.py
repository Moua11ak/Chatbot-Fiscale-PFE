"""
Diagnostic : dump the full chunks the LLM received for the leasing question.
"""
from retrieval.hybrid_retriever import HybridRetriever

QUESTION = (
    "Une société souhaite acquérir un local commercial par voie de leasing. "
    "Quels sont les droits d'enregistrement applicables au contrat de leasing "
    "et lors du transfert de propriété en fin de contrat ?"
)

retriever = HybridRetriever()
chunks = retriever.retrieve(QUESTION, top_n=8)

print(f"\n{'='*80}\nQUESTION : {QUESTION}\n{'='*80}\n")
print(f"{len(chunks)} chunks retournes au LLM\n")

for i, c in enumerate(chunks, 1):
    print(f"\n{'-'*80}")
    print(f"CHUNK {i}  |  rrf={c.get('rrf_score', 0):.4f}  |  source={c.get('source_file')}")
    print(f"hierarchie : {c.get('doc_type')} > {c.get('title')} > {c.get('chapitre')} > {c.get('section')} > {c.get('article_num')}")
    print(f"abroge : {c.get('est_abroge')}")
    print(f"{'-'*80}")
    print(c.get("text", ""))
