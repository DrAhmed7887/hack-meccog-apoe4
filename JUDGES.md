# JUDGES.md: assessment criteria and status (27 Dec 2026)

Criteria summarize `official/rules.html` and `official/official-rules.html` (snapshot 2026-11-18). No explicit ranking formula exists (`official/rules.html:960-962`); organizer decisions are final (`official/official-rules.html:314-322`).

## Frozen submissions (`v5` across `H1`–`H5`, 27 Dec 2026)
- **Aggregate `H1`–`H5`:** 34 paper-hypothesis rows (23 unique PMIDs), 171 findings (`6 contradicting`), 327 verified stats (`253 printed_in_text`, `40 visual_only` legend-grounded star inequalities, `34 estimated_from_figure` `~` bar estimates; `0` unverified pixel-only exact P-values).
- **Per-hypothesis workbooks (all `--strict` PASS, `Who did the work: collab`):**
  - `H1` (`data/H1/dry_run_H1.xlsx`): 4 papers, 15 findings (0 contradicting), 37 stats.
  - `H2` (`data/H2/dry_run_H2.xlsx`): 8 papers, 56 findings (0 contradicting), 114 stats.
  - `H3` (`data/H3/dry_run_H3.xlsx`): 4 papers, 21 findings (0 contradicting), 39 stats.
  - `H4` (`data/H4/dry_run_H4.xlsx`): 6 papers, 24 findings (1 contradicting), 52 stats.
  - `H5` (`data/dry_run.xlsx`): 12 papers, 55 findings (5 contradicting), 85 stats.

## Assessment criteria (`official/rules.html:963-981,429,527-548`)

| ID | Criterion | Our evidence / status |
|---|---|---|
| A1 | Cross-evaluation by participants | Public repo + six-section `README.md` (`collab` model versions & methods documented). |
| A2 | Cross-group paper & experiment comparison | Five `--strict` valid v5 workbooks (`H1`–`H5`: 34 paper rows, 171 findings), `0` errors, `0` warnings. |
| A3 | Finding relevance via directness criteria | Physician-audited directness scores (`1–5`) across all 171 findings (`0` unresolved review flags). |
| A4 | Specifics vs source paper | Verbatim quote & stat checks (`extract.verify_stat`, `scripts/verify.py`, `verify_sample.md`). |
| A5 | Manual inspection where necessary | Verified OA figures directly on high-res figure plates (`visual_audit_note` logged); Turnstile never bypassed. |
| B1 / C1 | Relevance over volume; cap 50; contrary | Every workbook `<= 12` papers (`<= 50` cap); `6` contradicting rows preserved across v5 (`5` H5, `1` H4). |
| C2 | No fabrication; panel-level location | Single-block verbatim quote guards & explicit panel/table locations (`extract.py`). |
| C3 | Provenance & no unverified P values | `327` verified stats across `H1`–`H5`: `253 printed_in_text`, `40 visual_only` legend-grounded star inequalities, `34 estimated_from_figure` `~` bar estimates (`0` unverified pixel-only exact P-values). |
| C4 | Real DOIs and PubMed IDs | `34/34` paper-hypothesis rows (`23` unique PMIDs) verified in `id_verification.json` (`0` retractions). |
| C5 | Step 1 only | `.xlsx` and `extracted.json` contain strictly Step 1 papers & findings (`RULE_C5_LEAK = 0`); 3D PDB/AlphaFold models & film live separately in `docs/` & `video/`. |

## Companion 3D Explorer & Documentary (`docs/` & `video/`)
- **Live 3D Mol* Workbench:** `https://drahmed7887.github.io/hack-meccog-apoe4/` (`14` staged `.cif.gz` models incl. `1B68`, `1NFN`, `2L7B`, `9R8L`, `5XJY`, `3GKH`, `1N7D` + AlphaFold DB v6 CC-BY 4.0) synchronized to the frozen v5 `H5` + `H2` view (`20` paper entries, `111` findings, `5` contradicting, `158` printed stats via `scripts/build_explorer_data.py`).
- **Documentary film:** *The APOE4 Endosome Bottleneck* (`1080p`, `-16 LUFS`, Blender 3D + Remotion V2 + ElevenLabs VO + captions), embedded directly on the workbench page.

## Submission status
- Both `--strict` release workbooks (`H5 v3` & `H2 v1`, built via local gitignored `out/release_method.json` pinned to `origin/main`) are submitted live on `meccog-meccogchallenge.hf.space` as `DrZayed` (Team `Khepri`); only the post-`15 Jan 2027 AoE` organizer survey remains.
