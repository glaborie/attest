# Instructions for use: CV-Screen

Intended users: HR Business Partners and talent-acquisition specialists.
Intended purpose: ranking and shortlist assistance for open roles in Alpenrose Bank AG (fictional).

## Declared accuracy
- Top-1 match with human panel on the pre-registered test set (n=1200): 0.78.
- Human baseline on the same set: 0.74.
- Group fairness ratios (minimum 0.90): sex 0.94, age band 0.92, nationality region 0.96.

## Known limitations
- Scanned handwriting and unsupported CV formats lower ranking quality.
- No senior-specialist calibration; treat rankings as advisory there.
- The model does not explain reasons beyond the extracted criteria listed in the interface.

## Oversight and stopping
Reviewers must record a decision for every adverse action. The workflow can be stopped from the
console; the fallback is the manual screening SOP.
