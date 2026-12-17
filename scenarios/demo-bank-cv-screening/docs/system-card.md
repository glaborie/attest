# System card: CV-Screen v2.4.1

Fictional artefact for the Alpenrose Bank AG (fictional) demo scenario.

## Purpose and scope
CV-Screen reads applications from the applicant tracking system, ranks them for each open role and
drafts a candidate status notice. It does not reject a candidate; an HR Business Partner decides.

## Model and data
Self-hosted Qwen3-14B behind an internal OpenAI-compatible gateway. Inputs: CV text, job description,
structured application fields. No training on candidate data. OCR by an internal service.

## Classification
High-risk under Regulation (EU) 2024/1689 Art. 6(2) and Annex III point 4(a) (employment:
recruitment or selection), as amended by Regulation (EU) 2026/1744. Provider and deployer roles are
both held by Alpenrose Bank AG (fictional). No Art. 6(3) derogation is claimed.

## Known limitations
- Works best on CVs in one of the three supported formats; scanned handwriting degrades ranking.
- Score is calibrated on 2025-2027 Swiss retail-banking roles and untested for senior specialist roles.
- The model has no access to internal mobility data.

## Human oversight
Recommendation only. Adverse actions require an HR Business Partner review and approval in the
oversight console; the reviewer can override or stop the workflow at any point.
