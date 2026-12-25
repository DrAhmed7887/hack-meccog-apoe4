#!/usr/bin/env python3
"""Offline verification of the committed (frozen) data. Standard library only. No network, no keys, no rwth-ask.

Checks:
  1. data/FREEZE.json exists and every listed file matches its sha256 (skipped with --data out).
  2. data/dd/report.json: per-hypothesis counts agree with the rows (C1-C4 passes).
  3. data/extracted.json (and optional data/<HYP>/extracted.json): required fields, directness 1-5,
     stat provenance rules, and data/<HYP>/id_verification.json + *.xlsx alignment.
  4. data/*.xlsx and data/<HYP>/*.xlsx: own schema check (check_schema.py) and counts match extracted.json.
  5. CLAIMS.md: every backticked file path in the table resolves (out/ paths map to the data dir).

Usage: python3 scripts/verify.py [--data data] [--claims CLAIMS.md]
Exit code 0 only if there are no FAIL lines. This script does not run the pipeline.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FAILS = []
WARNS = []


def fail(msg: str) -> None:
    FAILS.append(msg)
    print("FAIL:", msg)


def warn(msg: str) -> None:
    WARNS.append(msg)
    print("WARN:", msg)


def ok(msg: str) -> None:
    print("ok:  ", msg)


def load(path: Path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        fail(f"cannot read {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: {e}")
        return None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_freeze(data: Path, strict: bool) -> None:
    fz = data / "FREEZE.json"
    if not fz.exists():
        (fail if strict else warn)(f"{fz.name} missing: data not frozen yet (see FREEZE.md)")
        return
    man = load(fz)
    if man is None:
        return
    if not isinstance(man, dict) or not isinstance(man.get("files"), dict) or not man["files"]:
        fail(f"{fz.name} is empty or has no non-empty 'files' map: nothing is hashed")
        return
    for rel, want in man.get("files", {}).items():
        p = data / rel
        if not p.exists():
            fail(f"frozen file missing: {rel}")
        elif sha256(p) != want:
            fail(f"hash mismatch: {rel}")
    ok(f"FREEZE.json: {len(man.get('files', {}))} files hashed")


def check_report(data: Path) -> None:
    rep = load(data / "dd" / "report.json")
    if rep is None:
        return
    if not isinstance(rep, dict) or not rep:
        fail("dd/report.json is empty: no per-hypothesis counts to check")
        return
    for hyp, blk in rep.items():
        rows = blk.get("rows", [])
        if blk.get("screened") != len(rows):
            fail(f"report {hyp}: screened={blk.get('screened')} but {len(rows)} rows")
        passes = [r for r in rows
                  if all(isinstance(r.get(k), dict) and r[k].get("v") == "yes" for k in ("C1", "C2", "C3"))
                  and r.get("C4") == "yes"]
        if blk.get("pass_C1_C4") != len(passes):
            fail(f"report {hyp}: pass_C1_C4={blk.get('pass_C1_C4')} but rows give {len(passes)}")
        if blk.get("n_pass_C1_C4_cap50") != min(len(passes), 50):
            fail(f"report {hyp}: cap50 count disagrees with rows")
        ok(f"report {hyp}: screened {len(rows)}, pass C1-C4 {len(passes)}")


def check_extracted(data: Path, fulltext_dir: Path | None = None, release: bool = False):
    ext = load(data / "extracted.json")
    if ext is None:
        return None
    if not isinstance(ext, dict):
        fail("extracted.json is not a JSON object")
        return None
    papers = ext.get("papers", [])
    if not papers:
        fail("extracted.json has no papers")
    if len(papers) > 50:
        fail(f"{len(papers)} papers exceeds the 50-paper cap")
    hyp_id = ext.get("hyp")
    start_pmid = None
    hyp_file = ROOT / "hypotheses.json"
    if hyp_id and hyp_file.exists():
        try:
            start_pmid = str(json.loads(hyp_file.read_text(encoding="utf-8")).get(hyp_id, {}).get("start_pmid") or "")
        except ValueError:
            start_pmid = None
    if release and fulltext_dir is None:
        fail(f"{data.name}: release mode requires --fulltext cache directory")
    nf = 0
    with_findings = 0
    ft_total = ft_eff = ft_p = ft_n = 0
    seen_pmids = set()
    for p in papers:
        if p.get("findings"):
            with_findings += 1
        st = str(p.get("source_type") or "PubMed published").lower()
        pmid = str(p.get("pmid") or "").strip()
        if pmid:
            seen_pmids.add(pmid)
        if st.startswith("pubmed") and not pmid.isdigit():
            fail(f"paper without numeric PMID: {p.get('title', '?')[:40]}")
        ft_blocks = None
        if fulltext_dir and pmid.isdigit():
            ft_path = fulltext_dir / f"{pmid}.json"
            if ft_path.exists():
                ft_obj = load(ft_path)
                if isinstance(ft_obj, dict) and ft_obj.get("status") == "full_text":
                    ft_blocks = ft_obj.get("blocks") or []
                elif release and any(f.get("source") == "full_text" for f in p.get("findings", [])):
                    fail(f"{data.name}: PMID {pmid} fulltext cache is not full_text in release mode")
            elif release and any(f.get("source") == "full_text" for f in p.get("findings", [])):
                fail(f"{data.name}: PMID {pmid} missing fulltext cache in release mode")
        if start_pmid and pmid == start_pmid and p.get("findings") and all(f.get("source") != "full_text" for f in p["findings"]):
            (fail if release else warn)(f"{data.name}: starting reference PMID {pmid} has no full_text findings")
        for f in p.get("findings", []):
            nf += 1
            tag = f"{pmid or p.get('doi') or '?'}"
            if f.get("directness_class") not in (1, 2, 3, 4, 5):
                fail(f"{tag}: bad directness_class")
            for need in ("description", "quote", "direction"):
                if not f.get(need):
                    fail(f"{tag}: finding missing {need}")
            q_str = str(f.get("quote") or "")
            if "..." in q_str or "\u2026" in q_str or "[...]" in q_str:
                warn(f"{tag}: finding quote contains ellipsis (possible stitched quote)")
            if f.get("source") == "full_text":
                ft_total += 1
                if not f.get("location"):
                    fail(f"{tag}: full_text finding missing location")
                if ft_blocks is not None:
                    import extract as _ext
                    if not _ext.find_block(q_str, ft_blocks):
                        fail(f"{tag}: finding quote is not a verbatim contiguous substring of any cached full-text block")
                if (f.get("effect_size") or {}).get("value") not in (None, "", "N/A"):
                    ft_eff += 1
                if (f.get("p_value") or {}).get("value") not in (None, "", "N/A"):
                    ft_p += 1
                if (f.get("sample_size") or {}).get("value") not in (None, "", "N/A"):
                    ft_n += 1
            for key in ("effect_size", "p_value", "sample_size"):
                blk = f.get(key) or {}
                val = blk.get("value")
                prov = blk.get("provenance")
                if val not in (None, "") and not blk.get("quote"):
                    fail(f"{tag}: {key} value kept without a verbatim quote")
                vs = str(val or "").strip()
                if key == "p_value" and prov == "visual_only" and vs.startswith("<"):
                    desc_l = str(f.get("description") or "").lower()
                    if re.search(r"\bno (?:significant )?differen|\bno (?:significant )?effect|\bunchanged\b|\bnot significant\b", desc_l):
                        fail(f"{tag}: null/no-difference finding carries visual_only significance threshold {vs!r}")
                if key == "p_value" and (prov == "estimated_from_figure" or vs.startswith("~")):
                    fail(f"{tag}: p_value cannot use ~ or estimated_from_figure")
                elif prov == "estimated_from_figure" and not vs.startswith("~"):
                    fail(f"{tag}: {key} estimated_from_figure must start with ~")
                elif vs.startswith("~") and prov != "estimated_from_figure":
                    fail(f"{tag}: {key} value starts with ~ without estimated_from_figure provenance")
    if start_pmid and start_pmid not in seen_pmids:
        (fail if release else warn)(f"{data.name}: starting reference PMID {start_pmid} is absent from extracted.json")
    if ft_total >= 10:
        p_pct = 100.0 * ft_p / ft_total
        n_pct = 100.0 * ft_n / ft_total
        if p_pct < 30.0:
            warn(f"{data.name}: low full-text p_value fill rate ({ft_p}/{ft_total} = {p_pct:.1f}% < 30%)")
        if n_pct < 30.0:
            warn(f"{data.name}: low full-text sample_size fill rate ({ft_n}/{ft_total} = {n_pct:.1f}% < 30%)")
    ok(f"{data.name}/extracted.json: {len(papers)} papers ({with_findings} with findings), {nf} findings (ft stats: eff={ft_eff}/{ft_total}, p={ft_p}/{ft_total}, n={ft_n}/{ft_total})")
    return with_findings, nf


def check_id_verification(data: Path, strict: bool = True) -> None:
    p = data / "id_verification.json"
    if not p.exists():
        if strict:
            warn(f"{p.name} missing (run verify_ids.py)")
        return
    log = load(p)
    if log is None:
        return
    if not log.get("verified_all") or log.get("n_failed", 1) != 0:
        fail(f"{p.name}: n_failed={log.get('n_failed')}, verified_all={log.get('verified_all')}")
        return
    by_pmid = {str(x.get("pmid")): x for x in log.get("papers", []) if str(x.get("pmid") or "").isdigit()}
    by_doi = {str(x.get("doi") or "").lower(): x for x in log.get("papers", []) if x.get("doi") and str(x.get("doi")).lower() != "n/a"}
    ext = load(data / "extracted.json") if (data / "extracted.json").exists() else None
    if isinstance(ext, dict):
        for paper in ext.get("papers", []):
            pmid = str(paper.get("pmid", ""))
            doi = str(paper.get("doi") or "").lower()
            entry = by_pmid.get(pmid) if pmid.isdigit() else by_doi.get(doi)
            if not entry or not entry.get("verified"):
                fail(f"{p.name}: paper {pmid or doi} missing or unverified")
                return
            entry_doi = (entry.get("doi") or "").lower()
            cmp_doi = "" if doi in ("", "n/a") else doi
            if pmid.isdigit():
                if cmp_doi != entry_doi:
                    fail(f"{p.name}: paper {pmid} DOI mismatch")
                    return
            elif not cmp_doi or cmp_doi != entry_doi:
                fail(f"{p.name}: paper {doi or '?'} DOI mismatch")
                return
    ok(f"id_verification.json: {log.get('n_verified', 0)}/{log.get('n_papers', 0)} papers verified")


def check_workbook(data: Path, counts, strict: bool = True) -> None:
    gate = fail if strict else warn
    books = sorted(data.glob("*.xlsx"))
    if not books:
        gate("no .xlsx in data dir (final workbook not frozen yet)")
        return
    import check_schema
    for b in books:
        errs = check_schema.check(str(b))
        if errs:
            fail(f"{b.name} schema: " + "; ".join(errs[:5]))
            continue
        rows = check_schema.read_rows(str(b)).get("Submission", [])[2:]
        ids = [(r + [None] * 5)[4] or "" for r in rows]
        pn = sum(1 for i in ids if re.fullmatch(r"P\d+", i))
        fn = sum(1 for i in ids if re.fullmatch(r"P\d+\.F\d+", i))
        ok(f"{b.name}: schema ok, {pn} papers, {fn} findings")
        if counts and (pn, fn) != counts:
            gate(f"{b.name} counts {(pn, fn)} differ from extracted.json (papers with findings, findings) {counts}")


def check_claims(data: Path, claims: Path) -> None:
    if not claims.exists():
        fail(f"{claims.name} missing")
        return
    n = 0
    for line in claims.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or line.startswith("|---"):
            continue
        for path in re.findall(r"`([^`\s]+\.[A-Za-z0-9]+)(?::\d+(?:-\d+)?)?`", line):
            if path.startswith("--") or "*" in path or path.startswith("http"):
                continue
            cand = [data / path[4:]] if path.startswith("out/") else [ROOT / path]
            n += 1
            if not any(c.exists() for c in cand):
                fail(f"CLAIMS.md references missing file: {path}")
    ok(f"CLAIMS.md: {n} file references checked")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="data", help="frozen data dir (use 'out' for a pre-freeze local check)")
    ap.add_argument("--claims", default="CLAIMS.md")
    ap.add_argument("--fulltext", default=None, help="optional fulltext cache dir for verbatim contiguous quote checks")
    ap.add_argument("--release", action="store_true", help="fail closed on missing fulltext cache or abstract-only start_pmid")
    a = ap.parse_args()
    data = (ROOT / a.data).resolve()
    ft_dir = (ROOT / a.fulltext).resolve() if a.fulltext else None
    if not data.is_dir():
        fail(f"data dir {a.data}/ not found: freeze not done (see FREEZE.md)")
    else:
        strict = data != (ROOT / "out").resolve()
        check_freeze(data, strict=strict)
        check_report(data)
        counts = check_extracted(data, fulltext_dir=ft_dir, release=a.release)
        check_id_verification(data, strict=strict)
        check_workbook(data, counts, strict=strict)
        for sub in sorted(data.glob("H[1-5]")):
            if sub.is_dir() and (sub / "extracted.json").exists():
                sc = check_extracted(sub, fulltext_dir=ft_dir, release=a.release)
                check_id_verification(sub, strict=strict)
                check_workbook(sub, sc, strict=strict)
    check_claims(data, ROOT / a.claims)
    print(f"\nverify: {len(FAILS)} FAIL, {len(WARNS)} WARN")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
