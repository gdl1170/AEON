"""RC-10 competence benchmark (frozen, hashed, reproducible).

Package layout
--------------
- ``ontology.py``      : the DECLARED predicate inventory + normalisation rules.
- ``corpus.py``        : hand-authored sources (prose IT, technical doc, noise).
- ``corpus_structured.csv`` : structured records (a distinct source type).
- ``questions.jsonl``  : >=60 questions with the expected outcome.
- ``benchmark.py``     : loads + freezes everything, computes the manifest digest.
- ``scoring.py``       : metrics (recall / precision / answer / abstention / time).
- ``run_node.py``      : subprocess: builds a FRESH isolated node and measures.
- ``README.md``        : the frozen contract an auditor must re-read.

Nothing here is imported by the runtime. Nothing here may be tuned to the
extractor: the ground truth is what a reader extracts from the sentence.
"""
