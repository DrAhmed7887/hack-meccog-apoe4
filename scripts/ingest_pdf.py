#!/usr/bin/env python3
"""Ingest a locally downloaded OA/institutional PDF into out/fulltext/<pmid>.json using pdftotext.
Usage: python3 scripts/ingest_pdf.py --pmid 37777962 --pdf out/pdfs/37777962.pdf [--doi 10.1016/j.celrep.2023.113183]
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import common  # noqa: E402
import fulltext  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pmid", required=True)
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--doi", default="")
    ap.add_argument("--cache", default="out/fulltext")
    a = ap.parse_args()
    if not shutil.which("pdftotext"):
        sys.exit("pdftotext not installed (brew install poppler)")
    pdf = Path(a.pdf)
    if not pdf.exists():
        sys.exit(f"PDF not found: {pdf}")
    res = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"],
                         capture_output=True, text=True, timeout=120, check=True)
    blocks = fulltext.parse_pdf_text(res.stdout)
    ok = fulltext.has_real_body(blocks)
    out = {
        "pmid": str(a.pmid),
        "doi": a.doi,
        "status": "full_text" if ok else "unavailable",
        "route": "local_pdf" if ok else None,
        "routes_tried": ["local_pdf"],
        "log": [{"route": "local_pdf", "ok": ok, "chars": fulltext.body_chars(blocks), "why": "" if ok else "short body"}],
        "blocks": blocks if ok else [],
    }
    dst = Path(a.cache) / f"{a.pmid}.json"
    common.save_json(out, str(dst))
    print(f"PMID {a.pmid}: {out['status']} via local_pdf ({fulltext.body_chars(out['blocks'])} chars, {len(out['blocks'])} blocks) -> {dst}")


if __name__ == "__main__":
    main()
