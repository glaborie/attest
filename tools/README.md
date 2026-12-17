# Tools

Small, tested scripts that replace repeated manual steps.

| Tool | Purpose | Checked by |
| --- | --- | --- |
| `validate.py` | Validate vendored obligation packs against schema and rule semantics | CI `test` job, `make validate-rules`, `tests/test_rules.py` |
| `lessons.py` | Append, validate, render and check the lessons ledger | CI `test` job, `make lessons`, `tests/test_lessons.py` |
| `eval_retrieval.py` | Measure recall@k, top-1 accuracy and MRR of FTS5 retrieval on the golden obligation questions | `make eval-retrieval`, `tests/test_retrieval.py` |

Rule: if a manual check is done twice, it becomes a tool here with a test. Tools use the standard
library where possible and never call the network in default runs.
