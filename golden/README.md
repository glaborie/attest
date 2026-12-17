# Golden set

- `mutations.yaml`: 17 single-control failures derived from the demo scenario. Each row names the
  obligation and the status the engine must return. Enforced in `tests/test_mutations.py`.
- `obligation_questions.jsonl`: 80 curated obligation questions with expected rule ids: two phrasings (compliance register and operational register) for each of the 39 applicable rules, plus two cross-rule questions. Labels come from the vendored rule packs, never from a language model. Questions contain no rule ids, article numbers or annex numbers, so retrieval measures meaning rather than number lookup. Validated in `tests/test_golden_questions.py`; retrieval recall is measured once the retrieval layer lands (issue #3).
- Method: hand-curated from the rules. RAGAS `TestsetGenerator` is not used as ground truth. It may draft extra paraphrases later, but labels stay tied to rule ids and must pass the same validation tests.

## Retrieval and citation validation

`src/attest/citations.py` validates narrative claims of the form `[RULE-ID]` or `[RULE-ID](evidence/path)` against the pack findings and the scenario bundle. A sentence with any unknown rule id, out-of-pack rule, mismatched evidence path or missing citation is dropped whole; `render()` returns only clean claims (issue #4).
