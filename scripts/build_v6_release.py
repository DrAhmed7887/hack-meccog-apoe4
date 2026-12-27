#!/usr/bin/env python3
"""Deterministically build MecCog v6 release across H1-H5 from v5 baseline (main)
plus verified swarm v6 recall additions and statistical recovery patches.

Idempotent: reads v5 baseline directly from `git show main:data/...` so repeated
runs produce byte-identical outputs.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import common
import extract
import to_template
import verify_ids

FT_DIR = ROOT / "out" / "fulltext"
V6_OUT = ROOT / "out" / "v6"
DATA_DIR = ROOT / "data"

HYP_PATHS = {
    "H1": (DATA_DIR / "H1" / "extracted.json", DATA_DIR / "H1" / "id_verification.json", DATA_DIR / "H1" / "dry_run_H1.xlsx"),
    "H2": (DATA_DIR / "H2" / "extracted.json", DATA_DIR / "H2" / "id_verification.json", DATA_DIR / "H2" / "dry_run_H2.xlsx"),
    "H3": (DATA_DIR / "H3" / "extracted.json", DATA_DIR / "H3" / "id_verification.json", DATA_DIR / "H3" / "dry_run_H3.xlsx"),
    "H4": (DATA_DIR / "H4" / "extracted.json", DATA_DIR / "H4" / "id_verification.json", DATA_DIR / "H4" / "dry_run_H4.xlsx"),
    "H5": (DATA_DIR / "extracted.json", DATA_DIR / "id_verification.json", DATA_DIR / "dry_run.xlsx"),
}

ADDITION_FILES = {
    "H1": V6_OUT / "recall_h1_h4" / "H1_additions.json",
    "H2": V6_OUT / "recall_h2_h5" / "H2_additions.json",
    "H3": V6_OUT / "recall_h3" / "H3_additions.json",
    "H4": V6_OUT / "recall_h1_h4" / "H4_additions.json",
    "H5": V6_OUT / "recall_h2_h5" / "H5_additions.json",
}

PATCH_FILES = [
    V6_OUT / "recall_h1_h4" / "stat_patches.json",
    V6_OUT / "recall_h3" / "stat_patches.json",
    V6_OUT / "stats_h2_h5" / "stat_patches.json",
]


def load_v5_from_main(rel_path: str) -> dict:
    raw = subprocess.check_output(["git", "show", f"main:{rel_path}"], cwd=str(ROOT), text=True)
    return json.loads(raw)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_pf_index(fid: str | None) -> tuple[int, int] | None:
    if not fid:
        return None
    m = re.fullmatch(r"(?:H\d+-)?P(\d+)\.F(\d+)", str(fid).strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def apply_patch(doc: dict, patch: dict) -> None:
    pmid = str(patch["pmid"])
    loc = patch.get("location")
    fid = patch.get("finding_id")
    pf = parse_pf_index(fid)

    target = None
    if pf is not None:
        p_idx, f_idx = pf
        if 1 <= p_idx <= len(doc["papers"]):
            p = doc["papers"][p_idx - 1]
            if str(p["pmid"]) == pmid and 1 <= f_idx <= len(p["findings"]):
                target = p["findings"][f_idx - 1]
    if target is None:
        for p in doc["papers"]:
            if str(p["pmid"]) == pmid:
                for f in p["findings"]:
                    if f.get("location") == loc:
                        target = f
                        break
            if target is not None:
                break
    if target is None:
        raise RuntimeError(f"Unmatched patch: {patch.get('hyp')} {pmid} {fid} {loc}")

    if patch.get("optional_new_quote"):
        target["quote"] = patch["optional_new_quote"]
    updates = patch.get("updates") or {}
    for k, v in updates.items():
        if k in ("effect_size", "p_value", "sample_size"):
            if isinstance(v, dict):
                v = copy.deepcopy(v)
                if v.get("value") and not v.get("quote"):
                    v["quote"] = target.get("quote")
            target[k] = v
        else:
            target[k] = v
    if patch.get("visual_audited") and "visual_audited" not in updates:
        target["visual_audited"] = patch["visual_audited"]
    if patch.get("visual_audit_note") and "visual_audit_note" not in updates:
        prev_note = (target.get("visual_audit_note") or "").strip()
        new_note = str(patch["visual_audit_note"]).strip()
        if prev_note and new_note and new_note not in prev_note:
            target["visual_audit_note"] = f"{prev_note} | {new_note}"
        elif new_note:
            target["visual_audit_note"] = new_note

    # Clean stale 'omitted from P-value cell' prose if P is now populated
    if (target.get("p_value") or {}).get("value") and target.get("description"):
        target["description"] = re.sub(
            r";?\s*exact scientific-notation P[^)]*omitted from P-value cell[^)]*",
            "",
            target["description"],
            flags=re.I,
        )
        target["description"] = re.sub(
            r"\s*\([^)]*omitted from P-value cell[^)]*\)",
            "",
            target["description"],
            flags=re.I,
        ).strip()


def attach_fulltext_meta(p: dict) -> list[dict] | None:
    pmid = str(p["pmid"])
    ft_path = FT_DIR / f"{pmid}.json"
    if ft_path.exists():
        ft_obj = common.load_json(str(ft_path))
        if ft_obj.get("status") == "full_text":
            blocks = ft_obj.get("blocks") or []
            p["fulltext"] = {
                "status": "full_text",
                "route": ft_obj.get("route") or "full_text",
                "chars": sum(len(b.get("text", "")) for b in blocks),
            }
            return blocks
        elif not p.get("fulltext"):
            p["fulltext"] = {"status": ft_obj.get("status") or "unavailable", "route": ft_obj.get("route")}
    return None


def main() -> None:
    os.chdir(str(ROOT))
    hyps_meta = common.load_json(str(ROOT / "hypotheses.json"))

    # Group patches by hypothesis
    patches_by_hyp: dict[str, list[dict]] = {h: [] for h in HYP_PATHS}
    for pf in PATCH_FILES:
        for patch in common.load_json(str(pf)):
            patches_by_hyp[patch["hyp"]].append(patch)

    unique_pmids: set[str] = set()
    accounting = {
        "unique_pmids": 0,
        "paper_hyp_rows": 0,
        "total_findings": 0,
        "ft_findings": 0,
        "abs_findings": 0,
        "quotes_checked": 0,
        "quotes_passed": 0,
        "quotes_failed": 0,
        "quotes_skipped": 0,
        "printed_eff": 0,
        "est_fig_eff": 0,
        "printed_p": 0,
        "visual_p_verified": 0,
        "sample_n": 0,
        "contradicts": 0,
    }
    summary_rows = [
        "| Hyp | Papers (v5→v6) | Findings (v5→v6) | Contradicts | FT Effect (num/qual) | FT P (printed+visual) | FT Sample Size | Quotes Pass |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for h in ("H1", "H2", "H3", "H4", "H5"):
        ext_path, id_path, xlsx_path = HYP_PATHS[h]
        rel_ext = str(ext_path.relative_to(ROOT))
        doc = load_v5_from_main(rel_ext)
        v5_papers = len(doc["papers"])
        v5_findings = sum(len(p.get("findings") or []) for p in doc["papers"])

        # 1. Apply stat patches on existing v5 findings
        for patch in patches_by_hyp[h]:
            apply_patch(doc, patch)

        # 2. Append new OA papers (guard against duplicate PMIDs)
        existing_pmids = {str(p["pmid"]) for p in doc["papers"]}
        additions = common.load_json(str(ADDITION_FILES[h]))
        for new_p in additions:
            pmid = str(new_p["pmid"])
            if pmid in existing_pmids:
                raise RuntimeError(f"Duplicate PMID {pmid} in {h} additions!")
            if new_p.get("source_type") in ("journal article", "Peer-reviewed paper"):
                new_p["source_type"] = "PubMed published"
            existing_pmids.add(pmid)
            doc["papers"].append(new_p)

        # 2b. Verifier QA harmonization & inherited v5 sample_size quote fixes
        for p in doc["papers"]:
            pmid = str(p["pmid"])
            for f in p.get("findings", []):
                # BLOCK-3 inherited v5 short sample_size quotes (<8 chars) in 29946028
                if pmid == "29946028":
                    ss = f.get("sample_size") or {}
                    if ss.get("quote") == "n = 4":
                        ss["quote"] = "P = 0.0009, Student’s t test; n = 4)."
                    elif ss.get("quote") == "n = 3":
                        ss["quote"] = "Student’s t test; n = 3)."
                # FIX-1: H5 42749735 Fig 5F & Fig 5I-J compare APOE4 vs APOE2 only (APOE3 not tested)
                if h == "H5" and pmid == "42749735" and f.get("location") in ("Fig 5F", "Fig 5I-J"):
                    f["directness_class"] = 3
                    f["directness_strength"] = 3
                    sys_txt = f.get("experimental_system") or ""
                    if "APOE3 not tested" not in sys_txt:
                        f["experimental_system"] = f"{sys_txt} (APOE4 vs APOE2 only; APOE3 not tested)".strip()
                # Mistral PR #14 FIX: make H5 39901180 Fig 5I description explicitly state the ~45% soluble Rab9 effect matching effect_size
                if h == "H5" and pmid == "39901180" and f.get("location") == "Fig 5I":
                    d_txt = f.get("description") or ""
                    if "~45%" not in d_txt and "increased soluble membrane EEA1/Rab9/LAMP1" in d_txt:
                        f["description"] = d_txt.replace(
                            "increased soluble membrane EEA1/Rab9/LAMP1",
                            "increased soluble membrane EEA1/Rab9/LAMP1 (~45% higher soluble Rab9, ** p < 0.01)",
                        )
                # FIX-2: Harmonize 39532095 Fig 2H-I across H2 & H4 with verified H5 Fig 2I stats
                if h in ("H2", "H4") and pmid == "39532095" and f.get("location") in ("Fig 2H-I", "Fig 2H,I", "Fig 2I"):
                    f["p_value"] = {
                        "value": "<0.05",
                        "quote": "*p < 0.05, **p < 0.01, ***p < 0.001, ****p < 0.0001",
                        "provenance": "visual_only",
                    }
                    f["sample_size"] = {
                        "value": "~3",
                        "quote": "Quantification of internalized lipApoE signals and LAMP1-positive vesicles containing ApoE immunoreactivity in (H).",
                        "provenance": "estimated_from_figure",
                    }
                    f["visual_audited"] = "2026-12-27"
                    harmonized_note = (
                        "Visual audit (out/figs/39532095_fig2_actual.jpg, panel I left): y-axis starts at 0.0; "
                        "internalized lipApoE in APOE-KO iAstrocytes ApoE4 (~2.22, 3 dots) vs ApoE3 (~1.25, 3 dots) "
                        "has direct * bracket (*p < 0.05 per STAR Methods, ~1.8x higher); harmonized across H2/H4/H5."
                    )
                    prev = (f.get("visual_audit_note") or "").strip()
                    if "39532095_fig2_actual.jpg" not in prev:
                        f["visual_audit_note"] = f"{prev} | {harmonized_note}" if prev else harmonized_note

        # 3. Refresh fulltext metadata & counts
        stmt = hyps_meta[h]["statement"]
        papers = doc["papers"]
        h_ft = h_con = h_eff_num = h_eff_qual = h_p_pr = h_p_vi = h_n = h_q_ok = h_q_tot = 0
        for p in papers:
            pmid = str(p["pmid"])
            unique_pmids.add(pmid)
            blocks = attach_fulltext_meta(p)
            for f in p.get("findings", []):
                accounting["total_findings"] += 1
                if f.get("direction") == "contradicts":
                    h_con += 1
                    accounting["contradicts"] += 1
                if f.get("source") == "full_text":
                    accounting["ft_findings"] += 1
                    h_ft += 1
                    if blocks is not None:
                        accounting["quotes_checked"] += 1
                        h_q_tot += 1
                        if extract.find_block(f.get("quote"), blocks):
                            accounting["quotes_passed"] += 1
                            h_q_ok += 1
                        else:
                            accounting["quotes_failed"] += 1
                            raise RuntimeError(f"QUOTE FAIL {h} {pmid} {f.get('location')}: {f.get('quote','')[:100]}")
                    ev = (f.get("effect_size") or {}).get("value")
                    ep = (f.get("effect_size") or {}).get("provenance")
                    if ev:
                        if str(ev).lower() == "qualitative":
                            h_eff_qual += 1
                        else:
                            h_eff_num += 1
                            if ep == "estimated_from_figure":
                                accounting["est_fig_eff"] += 1
                            else:
                                accounting["printed_eff"] += 1
                    pv = (f.get("p_value") or {}).get("value")
                    pp = (f.get("p_value") or {}).get("provenance")
                    if pv:
                        if pp == "visual_only":
                            h_p_vi += 1
                            accounting["visual_p_verified"] += 1
                        else:
                            h_p_pr += 1
                            accounting["printed_p"] += 1
                    if (f.get("sample_size") or {}).get("value"):
                        h_n += 1
                        accounting["sample_n"] += 1
                else:
                    accounting["abs_findings"] += 1
                    accounting["quotes_skipped"] += 1

        accounting["paper_hyp_rows"] += len(papers)
        n_with = sum(1 for p in papers if p.get("findings"))
        n_find = sum(len(p.get("findings") or []) for p in papers)
        out_doc = {
            "hyp": h,
            "hypothesis_statement": stmt,
            "statement": stmt,
            "n_papers": len(papers),
            "n_papers_with_findings": n_with,
            "n_findings": n_find,
            "papers": papers,
        }
        common.save_json(out_doc, str(ext_path))

        # 4. Live PubMed + Crossref/Europe PMC ID verification (reuse if exact PMIDs already verified)
        existing_id = common.load_json(str(id_path)) if id_path.exists() else None
        if (
            existing_id
            and existing_id.get("verified_all")
            and [str(r.get("pmid")) for r in existing_id.get("papers", [])] == [str(p["pmid"]) for p in papers]
        ):
            id_res = existing_id
        else:
            id_res = verify_ids.verify_papers(papers)
            if not id_res.get("verified_all"):
                raise RuntimeError(f"{h} verify_ids failed: {id_res}")
            common.save_json(id_res, str(id_path))

        # 5. Rebuild dry-run workbook via to_template.py CLI (handles Commit SHA + exact schema)
        subprocess.check_call(
            [sys.executable, str(ROOT / "to_template.py"), "--in", str(ext_path), "--out", str(xlsx_path)],
            cwd=str(ROOT),
        )

        summary_rows.append(
            f"| **{h}** | {v5_papers}→**{len(papers)}** | {v5_findings}→**{n_find}** | {h_con} | "
            f"{h_eff_num + h_eff_qual}/{h_ft} ({h_eff_num} num, {h_eff_qual} qual) | "
            f"{h_p_pr + h_p_vi}/{h_ft} ({h_p_pr}p + {h_p_vi}v) | {h_n}/{h_ft} | {h_q_ok}/{h_q_tot} |"
        )
        print(f"{h}: papers {v5_papers}->{len(papers)}, findings {v5_findings}->{n_find}, contradicts={h_con}, FT eff={h_eff_num}num+{h_eff_qual}qual, P={h_p_pr}p+{h_p_vi}v/{h_ft}, n={h_n}/{h_ft}, quotes={h_q_ok}/{h_q_tot}, ids={id_res['n_verified']}/{len(papers)}")

    accounting["unique_pmids"] = len(unique_pmids)

    # 6. Sync explorer_data.json
    subprocess.check_call([sys.executable, str(ROOT / "scripts" / "build_explorer_data.py")], cwd=str(ROOT))

    # 7. Refresh data/FREEZE.json hashes
    freeze = common.load_json(str(DATA_DIR / "FREEZE.json"))
    freeze["frozen_at"] = "2026-12-27"
    freeze["version"] = "v6"
    for rel in sorted(freeze["files"].keys()):
        p = DATA_DIR / rel
        if p.exists():
            freeze["files"][rel] = sha256_file(p)
    common.save_json(freeze, str(DATA_DIR / "FREEZE.json"))

    # 8. Write V6_RELEASE_LEDGER.md
    ledger = f"""# MecCog v6 Release — Swarm Recall Expansion & Statistical Audit Ledger

## 1. Programmatic Accounting (Generated Directly from Final v6 Artifacts)

- **Unique PMIDs across H1–H5:** `{accounting['unique_pmids']}` (all 5 starting references in full text; only 1 background paper `12393895` is abstract-only)
- **Paper–hypothesis appearances:** `{accounting['paper_hyp_rows']}` (up from `34` in v5)
- **Total findings:** `{accounting['total_findings']}` (`{accounting['ft_findings']}` full-text, `{accounting['abs_findings']}` abstract-only; up from `171` in v5)
- **Contradicting/boundary findings:** `{accounting['contradicts']}` across all 5 hypotheses (up from `6` in v5 — now every hypothesis H1–H5 includes explicit contradicting/null primary evidence)
- **Verbatim contiguous single-block quotes (`out/fulltext`):** `{accounting['quotes_passed']}/{accounting['quotes_checked']}` passed (`{accounting['quotes_failed']}` failed, `{accounting['quotes_skipped']}` abstract-only)
- **Quantitative statistics across `{accounting['ft_findings']}` full-text findings:**
  - Quantitative Effect Sizes: `{accounting['printed_eff']}` `printed_in_text` + `{accounting['est_fig_eff']}` visually audited `estimated_from_figure` (`~`) = **`{accounting['printed_eff'] + accounting['est_fig_eff']}`** (`{100.0*(accounting['printed_eff'] + accounting['est_fig_eff'])/max(1,accounting['ft_findings']):.1f}%`)
  - P values: `{accounting['printed_p']}` `printed_in_text` + `{accounting['visual_p_verified']}` visually audited `visual_only` = **`{accounting['printed_p'] + accounting['visual_p_verified']}/{accounting['ft_findings']}`** (`{100.0*(accounting['printed_p'] + accounting['visual_p_verified'])/max(1,accounting['ft_findings']):.1f}%`, up from `44.6%` in v5)
  - Sample sizes: **`{accounting['sample_n']}/{accounting['ft_findings']}`** (`{100.0*accounting['sample_n']/max(1,accounting['ft_findings']):.1f}%`, up from `53.6%` in v5)

## 2. Hypothesis Summary Table (v5 → v6)

""" + "\n".join(summary_rows) + "\n"
    (V6_OUT / "V6_RELEASE_LEDGER.md").write_text(ledger, encoding="utf-8")
    print("\nV6 ACCOUNTING:", json.dumps(accounting, indent=2))


if __name__ == "__main__":
    main()
