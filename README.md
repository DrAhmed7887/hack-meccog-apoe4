# hack-meccog-apoe4

**Status (27 Dec 2026, v5 frozen across `H1`–`H5` + Companion 3D Workbench & Film):** **34 paper-hypothesis rows (23 unique PMIDs), 171 findings (`6 contradicting`), 327 verified stats** (`253 printed_in_text`, `40 visual_only` legend-grounded star inequalities, `34 estimated_from_figure` `~` bar estimates): **`H1`** (4 papers / 15 findings), **`H2`** (8 papers / 56 findings), **`H3`** (4 papers / 21 findings), **`H4`** (6 papers / 24 findings, 1 contradicting), **`H5`** (12 papers / 55 findings, 5 contradicting). Interactive companion visualizer: [Live 3D Mol* Evidence Workbench & Film](https://drahmed7887.github.io/hack-meccog-apoe4/) (`docs/index.html`, displaying the `H5` + `H2` 20-paper / 111-finding subset). All 5 workbooks pass ID verification (`34/34` rows; `0` retractions, `0` reviews), unit tests (`make test`), `make verify` (**0 FAIL, 0 WARN**), and **`SUBMISSION VALID — no problems found.`** (`--strict`).

- **Team:** `Khepri` (leader `DrZayed` / Dr Ahmed Zayed on `meccog-meccogchallenge.hf.space`)
- **Flagship `H5`:** *In some types of non-Alzheimer's, non-aged human brain cells, APOE4 disruption of lipid metabolism, compared with APOE3, results in impaired late endosome/lysosome function.*
- **Secondary `H2`:** *In some types of non-Alzheimer's, non-aged human brain cells, for example astrocytes, APOE4 causes impaired ARF6-related recycling of receptors between the cell surface and the endosome, compared with APOE3.*

---

## 1. Who did the work

**Collaborative human-AI workflow** (`Who did the work: collab` in workbook `Method` sheets) — physician-engineer **Dr Ahmed Zayed** worked with multi-agent AI extraction and review pipelines, backed by deterministic Python quote, panel-location, stat-provenance, identifier, and schema guards:
- **Human (`Dr Ahmed Zayed`):** Signed `H5`/`H2` selections, tiered `C1` policy (`official/rules.html:469`), `Strict C3` rules, AD/aged exclusions (`43026723` LOAD donor), OA figure visual checks (`PMC8758949`, `PMC13260029`, `PMC12041514`, `PMC10894586`), and 100% physician `A3` audits (`docs/PHYSICIAN_AUDIT_H5.md`, `docs/PHYSICIAN_AUDIT_H2.md`).
- **AI agents & scripts:** Multi-agent extraction and independent adversarial verification (`qwen3.8-27b`, `gemini-4-hydrogen-high`, `gemini-3.8-flash-high`, `gemini-4-neon-high`, plus adversarial review using `claude-opus-5-5`).

## 2. Model and version

`qwen3.8-27b, gemini-4-hydrogen-high, gemini-3.8-flash-high, gemini-4-neon-high` (automated extraction paired with deterministic Python verification in `extract.py`, `datadecision.py`, `verify_ids.py`, `scripts/verify.py`, `scripts/pr_review_bundle.py`, and `to_template.py`).

## 3. How papers were found

PubMed queries (`queries.json`, `search.py`) plus Europe PMC citation/reference snowballing (`snowball.py`, `pool_H5.json`, `31641056`/`19326444` H2 snowballing) screened records against `C1` (Tier 1 human non-AD/non-aged cells first; Tier 2 animal/rescue/exogenous models second with system caveats), `C2` (APOE4 vs APOE3 or rescue), `C3` (measured endolysosomal/autophagic function for H5; receptor recycling/surface trafficking for H2), `C4` (open-access full text where un-gated; paywalled/Turnstile-gated papers retained strictly as honest `Abstract`-only `full_text_unavailable`), and `C5` (contrary/null findings preserved). Reviews (`pubTypeList`) and retractions (`doi-check`) were purged (`0` reviews, `0` retractions).

## 4. How full text was obtained

`fulltext.py` tries free OA routes in strict order: (1) PMC OA JATS XML, (2) Europe PMC OA XML, (3) Unpaywall OA HTML/PDF (`pdftotext`), and (4) direct DOI HTML, parsing `<app-group>`, `<supplementary-material>`, and split tables without truncation (`PAPER_CHARS=None`). **H5 (`data/fulltext_report.json`):** `17/19` full text (`15` `pmc_oa`, `1` `unpaywall`, `1` `doi_direct`), `2/19` honest `unavailable` (`37777962` Turnstile-gated, `41785939` paywalled). **H2 (`data/H2/fulltext_report.json`):** `9/11` full text (`5` `pmc_oa`, `4` `unpaywall`), `2/11` honest `unavailable` (`31796678`, `35235798`).

## 5. What a human checked

**100% of papers and findings (19 papers / 67 findings in `H5`; 11 papers / 53 findings in `H2`)** were physician-audited (`0` unresolved `[PHYSICIAN REVIEW REQUIRED]` markers):
- Enforced `Strict C3`, Tier 2 caveats (`39532095` clamped), non-AD/non-aged `C1` rules (`38480892` iMG-only; excluded `43026723` 87yo LOAD), and preserved all contrary evidence (**14** H5 across 12 papers; **15** H2 across 8 papers, plus NHE6 astrocyte-vs-neuron directionality).
- Visually verified `PMC10894586` (`38217595`) Fig 4 (`Panel A,B`) and Fig 10 (`Panel A`) directly on OA graphics (`58/63` H5 full-text and `50/50` H2 full-text findings carry panel/table `Data location`).

## 6. Anything else

- **Provenance & Rule C5 boundary:** Across `H1`–`H5`, all `327` populated stats (`253 printed_in_text`, `40 visual_only` figure-star inequalities grounded to verbatim figure legends, `34 estimated_from_figure` `~` bar estimates) pass deterministic `extract.verify_stat` checks (`0` unverified pixel-only exact P-values). Step 1 workbooks contain strictly primary literature findings (`Rule C5`); companion 3D PDB / AlphaFold DB v6 models (`docs/structures/`, compiled via `scripts/stage_structures.py` & `scripts/build_explorer_data.py`) and documentary film (*"The APOE4 Endosome Bottleneck"*, `video/`) provide structural context only. Raw full texts (`out/fulltext/`) stay gitignored (`data/FREEZE.json` pins 26 frozen files). The gitignored voice/music assets for `docs/media/apoe4_endosome_bottleneck_web.mp4` are regenerated by `video/v2/gen_audio.py` (needs `ELEVENLABS_API_KEY`) and `video/render_local.sh`.

```sh
make test                                  # offline unit tests
make verify                                # offline SHA-256, schema, report, ID, and CLAIMS.md check on data/ and data/H1..H4/ (0 FAIL, 0 WARN)
make validate                              # official organizer validator --strict
python3 scripts/build_explorer_data.py     # recompile docs/data/explorer_data.json from frozen Step 1 outputs
```
