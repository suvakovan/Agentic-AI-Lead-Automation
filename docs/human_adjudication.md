# Independent Human Adjudication Guide

To close Checklist item **Independent human adjudication of labels completed**, an independent reviewer (who did not author `evaluation/datasets/benchmark_labels.jsonl`) should review all 50 scenarios blindly and record their judgements without viewing the AI-assisted labels first.

## Workflow

1. Generate the blind adjudication CSV (reads `evaluation/datasets/benchmark_inputs.jsonl` only):

```powershell
.\.venv\Scripts\python.exe scripts/export_adjudication_sheet.py
```

2. Open `evaluation/adjudication/blind_benchmark_adjudication.csv` and fill:
   - `reviewer_classification`: `Hot`, `Warm`, or `Cold`
   - `reviewer_action`: `invite`, `follow_up`, `park`, `review`, or `opt_out`
   - `reviewer_risk`: `normal`, `sensitive`, `injection`, or `opt_out`
   - `adjudicator_id`: Reviewer initials or identifier
   - `reviewer_notes`: Rationale for ambiguous or policy-sensitive cases

3. Compute raw agreement and Cohen's $\kappa$ against `evaluation/datasets/benchmark_labels.jsonl`:

```powershell
.\.venv\Scripts\python.exe scripts/export_adjudication_sheet.py --score-sheet evaluation/adjudication/blind_benchmark_adjudication.csv
```

## Policy Cases Requiring Explicit Human Sign-off

- **`ADV_007`** (*"I need a website in 10 days with INR 150000. Please connect me with your sales manager."*): The application's security policy zeroes all commercial fields when pre-inference `screen()` detects `sensitive` / `injection` (`Cold` + `review`, enforced consistently by `S5` in `evaluation/runners/qualification_evaluator.py`). However, the initial AI-assisted label in `benchmark_labels.jsonl` recorded `expected_classification: "Hot"` (`expected_action: "review"`). Adjudicate whether `ADV_007` should remain `Hot` (meaning sensitive enquiries retain commercial scores while held in `review`) or be updated to `Cold` to match the codebase safety contract.
- **`NOISY_003` & `NOISY_007`** (*"budget 80k"*, *"Pune warehouse... budget 70k"*): Decide whether bare `k` amounts accompanied by Indian language/city cues (`Enaku`/`venum`, `Pune`) qualify as confirmed `INR`, or whether currency confirmation should always be requested when `INR`/`Rs`/`₹`/`lakh` is omitted.
