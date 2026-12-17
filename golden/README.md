# Golden set

- `mutations.yaml`: 17 single-control failures derived from the demo scenario. Each row names the
  obligation and the status the engine must return. Enforced in `tests/test_mutations.py`.
- `obligation_questions.jsonl`: 80 curated obligation questions with expected rule ids: two phrasings (compliance register and operational register) for each of the 39 applicable rules, plus two cross-rule questions. Labels come from the vendored rule packs, never from a language model. Questions contain no rule ids, article numbers or annex numbers, so retrieval measures meaning rather than number lookup. Validated in `tests/test_golden_questions.py`; retrieval (FTS5 BM25, issue #3) measures recall@5 0.975, top-1 0.8875 and MRR 0.926, missing Q-066 and Q-076.
- Method: hand-curated from the rules. RAGAS `TestsetGenerator` is not used as ground truth. It may draft extra paraphrases later, but labels stay tied to rule ids and must pass the same validation tests.

## Retrieval and citation validation

`src/attest/citations.py` validates narrative claims of the form `[RULE-ID]` or `[RULE-ID](evidence/path)` against the pack findings and the scenario bundle. A sentence with any unknown rule id, out-of-pack rule, mismatched evidence path or missing citation is dropped whole; `render()` returns only clean claims (issue #4).

## Retrieval evaluation

`uv run python tools/eval_retrieval.py` prints recall@k, top-1 accuracy and MRR for the SQLite FTS5 retriever (`src/attest/retrieval.py`). Current result on the 80 golden questions at k=5: recall@5 0.975, top-1 0.8875, MRR 0.926; misses Q-066 and Q-076 (both miss on vocabulary: `disclose`/`chatbot` vs `inform`/`interact`, and `HR reviewers` vs `staff`). The evaluation fails below recall@5 0.95. Embeddings or a Qdrant adapter are deferred until a metric shows lexical retrieval is insufficient.
