# FREEZE.md: what is committed, and what is optional to regenerate

Status: **FROZEN v5 across all 5 hypotheses (`H1`–`H5`, 27 Dec 2026).**
- **Aggregate v5 (`H1`–`H5`):** **34 paper-hypothesis rows (23 unique PMIDs), 171 findings (`6 contradicting`), 327 verified stats** (`253 printed_in_text`, `40 visual_only` legend-grounded figure-star inequalities, `34 estimated_from_figure` `~` bar estimates; `0` unverified pixel-only exact P-values).
  - **`H1` (`data/H1/`):** 4 papers, 15 findings (0 contradicting), 37 stats (`33 printed_in_text`, `2 visual_only`, `2 estimated_from_figure`).
  - **`H2` (`data/H2/`):** 8 papers, 56 findings (0 contradicting), 114 stats (`92 printed_in_text`, `11 visual_only`, `11 estimated_from_figure`).
  - **`H3` (`data/H3/`):** 4 papers, 21 findings (0 contradicting), 39 stats (`31 printed_in_text`, `6 visual_only`, `2 estimated_from_figure`).
  - **`H4` (`data/H4/`):** 6 papers, 24 findings (1 contradicting), 52 stats (`31 printed_in_text`, `11 visual_only`, `10 estimated_from_figure`).
  - **`H5` (`data/`):** 12 papers, 55 findings (5 contradicting), 85 stats (`66 printed_in_text`, `10 visual_only`, `9 estimated_from_figure`).
All **26 frozen files** across `data/` and `data/H1..H4/` are SHA-256-pinned in `data/FREEZE.json`, `make verify` passes **0 FAIL, 0 WARN** offline, and all 5 workbooks pass `official/resources/validate_submission.py --strict`.

## Verify path (needs nothing but Python 3 and this repo)

```sh
make test      # offline unit tests
make verify    # SHA-256, schema, report, ID, and CLAIMS.md checks on data/ and data/H1..H4/
make validate  # official organizer validator --strict
```

## Frozen manifest (`data/FREEZE.json`, 26 files)

| Committed in `data/` | Purpose | Status |
|---|---|---|
| `data/dd/{report.json,pool_H5.json,screen_H5.json,ft_H5.json,widen_run.log}` | Early H1/H5 widening benchmark counts & logs | Frozen |
| `data/{extracted.json,dry_run.xlsx,id_verification.json,fulltext_report.json,verify_sample.md,validator_output.txt}` | Flagship `H5 v5` (`12` papers, `55` findings, `--strict` PASS) | Frozen (v5) |
| `data/H1/{extracted.json,dry_run_H1.xlsx,id_verification.json}` | `H1 v5` (`4` papers, `15` findings, `--strict` PASS) | Frozen (v5) |
| `data/H2/{extracted.json,dry_run_H2.xlsx,id_verification.json,fulltext_report.json,verify_sample.md,validator_output.txt}` | `H2 v5` (`8` papers, `56` findings, `--strict` PASS) | Frozen (v5) |
| `data/H3/{extracted.json,dry_run_H3.xlsx,id_verification.json}` | `H3 v5` (`4` papers, `21` findings, `--strict` PASS) | Frozen (v5) |
| `data/H4/{extracted.json,dry_run_H4.xlsx,id_verification.json}` | `H4 v5` (`6` papers, `24` findings, `--strict` PASS) | Frozen (v5) |
| **not committed** | `out/fulltext/` (gitignored OA XML/HTML/JSON blocks per publisher licences) & `out/release_method.json` | Excluded |
