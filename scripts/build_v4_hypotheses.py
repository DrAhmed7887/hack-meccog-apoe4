#!/usr/bin/env python3
"""Build curated v4 MecCog submissions for H1, H2, H3, H4, and H5.

Applies ERR-2026-138 lessons:
- High-precision, high-recall paper sets (prunes peripheral bloat, adds snowballed landmarks)
- Full-text extraction via extract.py + cross-block Figure Legend grounding
- Deterministic Figure-Legend stat enrichment via enrich_legend_stats.py
- Strict verbatim quote + schema + official validator checks
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import common  # noqa: E402
import extract  # noqa: E402
from scripts import enrich_legend_stats  # noqa: E402

CURATED_POOLS = {
    "H5": {
        "keep_from": "out/H5_enriched.json",
        "keep_pmids": [
            "37777962",  # Lee 2023 Cell Rep (start ref)
            "34919811",  # de Leeuw 2022 Stem Cell Rep
            "35750033",  # Tcw 2022 Cell
            "38480892",  # Haney 2024 Nature
            "29861287",  # Lin 2018 Neuron
            "40457456",  # 2025 iMG lysosomal + contrary autophagy
            "32517777",  # Larramona-Arcas 2020 Mol Neurodegener
            "40675218",  # 2025 neuronal endolysosomal
            "39532095",  # 2025 lipofuscinosis
        ],
        "add_pmids": [
            "33658354",  # Sienski 2021 Sci Transl Med
            "33406436",  # Qi 2021 Cell Rep
            "34450034",  # Lee 2021 Cell Rep
            "29311783",  # Nuriel 2017 endosomal-lysosomal
            "35931030",  # Victor 2022 Cell Stem Cell
            "41103078",  # 2025 lysosomal proteomics APOE4
        ],
    },
    "H2": {
        "keep_from": "out/H2_enriched.json",
        "keep_pmids": [
            "29946028",  # Prasad & Rao 2018 PNAS
            "30375977",  # Xian 2018 eLife
            "20547867",  # Chen 2010 PNAS
            "34617884",  # Pohlkamp 2021 eLife
            "23132858",  # Li 2012 J Neurosci
            "38217595",  # 2024 impaired receptor trafficking
        ],
        "add_pmids": [
            "31641056",  # Rawat 2019 J Neurosci (upgraded H2 start ref from cache!)
            "28957663",  # Zhao 2017 Neuron (insulin receptor trapping)
            "33027662",  # Narayan 2020 Cell Rep (PICALM rescues endocytic defects)
        ],
    },
    "H1": {
        "keep_from": None,
        "keep_pmids": [],
        "add_pmids": [
            "29946028",  # Prasad & Rao 2018 PNAS (start ref)
            "30375977",  # Xian 2018 eLife (NHE6/pH)
            "34617884",  # Pohlkamp 2021 eLife (NHE6 depletion)
            "32517777",  # Larramona-Arcas 2020 Mol Neurodegener (V-ATPase/acidic organelle)
            "29311783",  # Nuriel 2017 (endosomal-lysosomal dysregulation)
            "40457456",  # 2025 (lysosomal pH/permeabilization in human iMG)
            "40675218",  # 2025 (neuronal endolysosomal alterations)
        ],
    },
    "H3": {
        "keep_from": None,
        "keep_pmids": [],
        "add_pmids": [
            "39419029",  # Kaji 2024 Immunity (start ref)
            "31641056",  # Rawat 2019 J Neurosci (ApoE4 & ABCA1 aggregation in endosomes)
            "29600961",  # Liao 2018 JCI (nonlipidated aggregated apoE)
            "12393895",  # Morrow 2002 JBC (ApoE4 molten globule at acidic pH)
            "16890957",  # Hatters 2006 JBC (ApoE4 aggregation into neurotoxic fibrils)
        ],
    },
    "H4": {
        "keep_from": None,
        "keep_pmids": [],
        "add_pmids": [
            "30375977",  # Xian 2018 eLife (start ref)
            "20547867",  # Chen 2010 PNAS (ApoE4 suppresses surface Apoer2)
            "34617884",  # Pohlkamp 2021 eLife (NHE6/Apoer2 trapping)
            "28957663",  # Zhao 2017 Neuron (ApoE4 traps insulin receptor in endosomes)
            "31641056",  # Rawat 2019 J Neurosci (ApoE4 binds ABCA1 and impedes recycling)
            "29946028",  # Prasad & Rao 2018 PNAS (LRP1 endosomal trapping)
            "23132858",  # Li 2012 J Neurosci (endocytic trafficking)
        ],
    },
}


def fetch_epmc_meta(pmid: str) -> dict:
    u = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=EXT_ID:{pmid}&format=json&resultType=core"
    with urllib.request.urlopen(u, timeout=20) as r:
        res = json.load(r).get("resultList", {}).get("result", [])
    if not res:
        raise RuntimeError(f"PMID {pmid} not found in EuropePMC")
    x = res[0]
    return {
        "pmid": str(pmid),
        "doi": x.get("doi") or "",
        "pmcid": x.get("pmcid") or "",
        "year": str(x.get("pubYear") or ""),
        "journal": (x.get("journalInfo") or {}).get("journal", {}).get("title") or x.get("journalTitle") or "",
        "title": re.sub(r"<[^>]+>", "", x.get("title") or "").strip(),
        "abstract": re.sub(r"<[^>]+>", "", x.get("abstractText") or "").strip(),
        "source_type": "PubMed published",
    }


def apply_manual_verified_fixes(hyp: str, papers: list[dict]):
    """Apply exact, verbatim-verified fixes for panels explicitly flagged in MecCog_feedback_Khepri.pdf
    and resolve exact panel IDs for multi-panel/single-panel figures."""
    panel_overrides = {
        ("H1", "29946028"): {
            "Endosomal pH in ApoE4 astrocytes": "Fig 3B",
            "Lysosomal pH was elevated": "Fig 3C",
            "Cytoplasmic pH showed no significant": "Fig 3D",
            "Western blot analysis of NHE6 protein": "Fig 4C",
            "Monensin treatment": "Fig 3E",
            "HDAC inhibition by TSA treatment": "Fig 5D",
        },
        ("H1", "34617884"): {
            "Vesicular pH measured using a standard curve": "Fig 2E",
        },
        ("H3", "16890957"): {
            "Thioflavin T-reactive material": "Fig 5 (single panel)",
        },
        ("H4", "30375977"): {
            "ApoE3 and ApoE4 bind Apoer2 with similar affinity": "Fig 1A,B",
        },
        ("H4", "20547867"): {
            "Whereas ApoE2 (lane 2) and ApoE3 (lane 3)": "Fig 1B",
            "(H and I) ApoE4 reduces GluA1": "Fig 2H,I",
        },
        ("H4", "31641056"): {
            "Greater colocalization of ABCA1 with the late endosome": "Fig 2A-D",
        },
        ("H4", "23132858"): {
            "Both apoE isoforms enhanced": "Fig 6 (single panel)",
        },
    }
    for p in papers:
        pmid = str(p.get("pmid"))
        ov = panel_overrides.get((hyp, pmid), {})
        for f in p.get("findings", []):
            q = f.get("quote") or ""
            for prefix, new_loc in ov.items():
                if prefix in q:
                    f["location"] = new_loc
                    if "imprecise_data_location" in (f.get("physician_review_reasons") or []):
                        f["physician_review_reasons"] = [r for r in f["physician_review_reasons"] if r != "imprecise_data_location"]
                        f["physician_review"] = bool(f["physician_review_reasons"])
        if pmid == "32517777":
            for f in p.get("findings", []):
                if f.get("location") == "Fig 7G" and not (f.get("sample_size") or {}).get("value"):
                    f["sample_size"] = {
                        "value": "3",
                        "quote": "(N = 3, 30 to 40 cells quantified)",
                        "provenance": "printed_in_text",
                    }
        elif pmid == "20547867":
            for f in p.get("findings", []):
                if f.get("location") == "Fig 1B" and not (f.get("p_value") or {}).get("value"):
                    f["p_value"] = {
                        "value": "<0.01",
                        "quote": "*P < 0.05; **P < 0.01, compared with control, unpaired t test.",
                        "provenance": "visual_only",
                    }
                elif f.get("location") == "Fig 1C" and not (f.get("p_value") or {}).get("value"):
                    f["p_value"] = {
                        "value": "<0.001",
                        "quote": "*P < 0.05; **P < 0.01; ***P < 0.001.",
                        "provenance": "visual_only",
                    }
                    if not (f.get("sample_size") or {}).get("value"):
                        f["sample_size"] = {
                            "value": "4",
                            "quote": "from four independent experiments are shown",
                            "provenance": "printed_in_text",
                        }


def extract_one_paper(pmid: str, hyp_stmt: str, ft_dir: Path, budget_min: float = 12.0) -> dict:
    meta = fetch_epmc_meta(pmid)
    ft_path = ft_dir / f"{pmid}.json"
    deadline = time.monotonic() + budget_min * 60
    if ft_path.exists():
        ft = common.load_json(str(ft_path))
    else:
        ft = {"status": "unavailable", "blocks": []}
    if ft.get("status") == "full_text" and ft.get("blocks"):
        print(f"  Extracting FULL TEXT for PMID {pmid} ({meta['title'][:60]})...", flush=True)
        ft_res = extract.extract_fulltext(meta, ft, hyp_stmt, deadline, allow_figure_estimates=False)
        meta["findings"] = ft_res["findings"][:12]
        meta["extraction_stats"] = {k: v for k, v in ft_res.items() if k != "findings"}
        meta["source"] = "full_text"
    else:
        print(f"  Extracting ABSTRACT for PMID {pmid} ({meta['title'][:60]})...", flush=True)
        instr = extract.INSTRUCTION.format(hyp=hyp_stmt)
        reply = extract.ask_with_backoff(instr, f"PMID {pmid}\nTITLE: {meta['title']}\n---\n{meta['abstract']}")
        items = reply.get("findings", []) if isinstance(reply, dict) else []
        cleaned = []
        for f in items:
            c = extract.clean_finding(f, meta["abstract"])
            if c:
                c["location"] = "Abstract"
                c["source"] = "abstract"
                cleaned.append(c)
        meta["findings"] = cleaned
        meta["source"] = "abstract"
    print(f"    -> PMID {pmid}: kept {len(meta['findings'])} findings", flush=True)
    return meta


def build_hyp(hyp: str, ft_dir: Path, out_root: Path):
    hyps = common.load_json(str(ROOT / "hypotheses.json"))
    hyp_stmt = hyps[hyp]["statement"]
    cfg = CURATED_POOLS[hyp]
    papers = []
    seen = set()
    if cfg["keep_from"] and Path(cfg["keep_from"]).exists():
        old = common.load_json(cfg["keep_from"])
        by_pmid = {str(p["pmid"]): p for p in old.get("papers", [])}
        for pmid in cfg["keep_pmids"]:
            if pmid in by_pmid:
                papers.append(by_pmid[pmid])
                seen.add(pmid)
    out_dir = out_root / hyp
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = out_root / "_paper_cache" / hyp
    cache_dir.mkdir(parents=True, exist_ok=True)
    for pmid in cfg["add_pmids"]:
        if pmid in seen:
            continue
        p_cache = cache_dir / f"{pmid}.json"
        if p_cache.exists():
            rec = common.load_json(str(p_cache))
            print(f"  [cached] {hyp} PMID {pmid}: {len(rec.get('findings', []))} findings", flush=True)
        else:
            rec = extract_one_paper(pmid, hyp_stmt, ft_dir)
            common.save_json(rec, str(p_cache))
        if rec.get("findings"):
            papers.append(rec)
            seen.add(pmid)
    apply_manual_verified_fixes(hyp, papers)
    out_json = out_dir / "extracted.json"
    common.save_json({"hyp": hyp, "statement": hyp_stmt, "papers": papers}, str(out_json))
    enrich_legend_stats.enrich_file(out_json, out_json, ft_dir, verbose=True)
    return out_json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hyps", nargs="+", default=["H5", "H2", "H1", "H3", "H4"])
    ap.add_argument("--fulltext", default="out/fulltext")
    ap.add_argument("--out", default="out/v4")
    a = ap.parse_args()
    ft_dir = Path(a.fulltext)
    out_root = Path(a.out)
    for hyp in a.hyps:
        print(f"\n==================== BUILDING {hyp} ====================", flush=True)
        build_hyp(hyp, ft_dir, out_root)


if __name__ == "__main__":
    main()
