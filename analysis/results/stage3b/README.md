# Output of the sealed Stage 3b analysis, 1 January 2027

The plan is `analysis/plans/stage3b-sealed.md`. The order is that of decision
X132. All commands ran in the root of the repository.

1. Scores and session rows (commit `163d1e0`), before the key was opened:

       /usr/bin/python3 -B -m runner.stage3b_sessions records/stage3b > FILE

   `FILE` then replaced `records/stage3b/sessions.jsonl`. The same program
   writes `final_texts.jsonl` and each `score.json` and `inventory.json`.

2. Blind summary (commit `0e2e867`), before the key was opened:

       /usr/bin/python3 analysis/stage3b_analysis.py --records records/stage3b \
           > analysis/results/stage3b/blind-summary.txt

3. The key and its seed were copied to `records/stage3b/`. Both fit
   `records/stage3b/seal.txt`. Then the analysis, run once from `0e2e867`:

       /usr/bin/python3 analysis/stage3b_analysis.py --records records/stage3b \
           --key records/stage3b/key.csv --blocks 11 \
           --out analysis/results/stage3b/results.json \
           > analysis/results/stage3b/output.txt

The seed of the analysis is the default of the program, 20270101. The program
wrote nothing to standard error and ended with status 0. The output files are
unchanged.

SHA-256 of the input, the programs and the output:

| File | SHA-256 |
|---|---|
| `records/stage3b/sessions.jsonl` | `9afb5a8bc7cf229e881f387322cea2597bfde485be4bf40a01519614c504346f` |
| `records/stage3b/final_texts.jsonl` | `65c2e80b1a5ea5435addcd6f43ce58fbf98143e5dd4620cef2c914f64f150d13` |
| `records/stage3b/key.csv` | `7b5a718f78ba86ab1b270c434a055565a6c0511a2d6e1148520777a675dd6d66` |
| `analysis/stage3b_analysis.py` | `6665303398b1a566982654a15974787a03ccbd612d9c5c27209abdb830df195d` |
| `analysis/stage3b_rules.py` | `d98db433017cad78a0d975edd883d32d010cb62b09761c6391bc4bd6785c1fbe` |
| `analysis/results/stage3b/blind-summary.txt` | `f1f4c8baefbbc7d93ca35406a430a809f65c1adf7a51ddf787414caa30640e14` |
| `analysis/results/stage3b/output.txt` | `0c0323fe8a2b7e56887ad2e1a27e6dcc980deebe96f966d58ad2a97721536593` |
| `analysis/results/stage3b/results.json` | `660c5fa0df2c16aa6a36a5fc66332c69a0cbb787869f9cd7b00184f64d08fa1e` |
