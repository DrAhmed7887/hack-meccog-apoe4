#!/usr/bin/env python3
"""Deterministic Figure-Legend stat enricher for MecCog extracted.json files.

For each full-text finding with missing p_value, sample_size, or qualitative/missing effect_size,
locates the matching Figure Legend in out/fulltext/<pmid>.json, scopes to the exact panel clause
(plus figure-level shared sample-size footer when unambiguous), extracts verbatim statistics,
and validates every addition through extract.verify_stat().
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import extract  # noqa: E402


WORD_TO_INT = {
    "two": "2", "duplicate": "2", "duplicates": "2",
    "three": "3", "triplicate": "3", "triplicates": "3",
    "four": "4", "quadruplicate": "4", "quadruplicates": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
}

RE_PANEL_MARKER = re.compile(
    r"(?:^|[\s.;])(?:\(([A-Z](?:\s*[-–,]\s*[A-Z])*(?:,\s*(?:Left|Right|Top|Bottom))?)\)|(?<=\.\s)([a-z])(?=\s+[A-Z]))"
)


def parse_fig_panels(loc: str):
    """Return (fig_num, [panel_letters]) from e.g. 'Fig 2C', 'Fig 4D-F', 'Fig S3D'."""
    if not loc:
        return None, []
    m = re.search(r"Fig(?:ure)?\.?\s*(S?\d+)([A-Z](?:[-,][A-Z])*)?", loc, re.I)
    if not m:
        return None, []
    fig_num = m.group(1).upper()
    raw_p = (m.group(2) or "").upper()
    letters = sorted(extract._expand_panel_letters(raw_p)) if raw_p else []
    return fig_num, letters


def find_figure_legends(blocks, fig_num: str):
    """Return all legend/fig blocks matching fig_num (e.g. '2' or 'S3')."""
    out = []
    pat = re.compile(rf"(?:^|\b)Fig(?:ure)?\.?\s*{re.escape(fig_num)}(?![0-9])", re.I)
    for b in blocks:
        loc = b.get("loc") or ""
        is_leg = b.get("kind") == "legend" or "legend" in loc.lower() or bool(re.match(r"^Fig(?:ure)?\.?\s*S?\d+\.?$", loc.strip(), re.I))
        if is_leg and pat.search(loc):
            # Exclude 'Figure 2—figure supplement 1' when looking for main Figure 2
            if not fig_num.startswith("S") and re.search(r"supplement", loc, re.I):
                continue
            out.append(b)
    return out


def extract_panel_slice(legend_text: str, panel_letters: list[str]) -> str:
    """Return the substring of legend_text corresponding to panel_letters (or '' if not found)."""
    if not panel_letters:
        return ""
    want = set(p.upper() for p in panel_letters)
    # Match (A), (B), (B–F), (C, Right) AND Nature-style lowercase 'g Representative'
    markers = []
    for m in re.finditer(r"\(([A-Z](?:\s*[-–,]\s*[A-Z])*(?:,\s*(?:Left|Right|Top|Bottom))?)\)", legend_text):
        grp = m.group(1).split(",")[0].strip()
        after = legend_text[m.end():m.end() + 25]
        if not re.match(r"\s+[A-Za-z0-9]", after):
            continue
        lets = extract._expand_panel_letters(grp.replace("–", "-"))
        if lets:
            markers.append((m.start(), m.end(), lets))
    for m in re.finditer(r"(?:^|\.\s+|;\s+|\)\s+)([a-z](?:\s*,\s*[a-z])*)(?=\s+[A-Z])", legend_text):
        lets = {c.upper() for c in re.findall(r"[a-z]", m.group(1))}
        if lets:
            markers.append((m.start(), m.end(), lets))
    # J Neurosci style: "A, ABCA1 mRNA..." or "B, C, Quantification..."
    for m in re.finditer(r"(?:^|\.\s+)([A-Z](?:,\s*[A-Z])*),\s+(?=[A-Z])", legend_text):
        lets = set(re.findall(r"[A-Z]", m.group(1)))
        if lets:
            markers.append((m.start(), m.end(), lets))
    markers.sort(key=lambda x: x[0])
    if not markers:
        return ""
    slices = []
    for i, (st, en, lets) in enumerate(markers):
        if lets & want:
            nxt = markers[i + 1][0] if i + 1 < len(markers) else len(legend_text)
            slices.append(legend_text[st:nxt].strip())
    return " ".join(slices)


def extract_shared_footer(legend_text: str) -> str:
    """Return the trailing statistical footer of a legend (e.g. 'All data are expressed as mean ± SEM...')."""
    for pat in [
        r"(All data are [^.]+\.(?:\s*[^.]+\.)?)",
        r"(Data (?:are |represent )[^.]+\.(?:\s*[^.]+\.)?)",
        r"(For each plot,[^.]+\.)",
        r"(All datapoints[^.]+\.)",
        r"(Values represent[^.]+\.)",
        r"(Error bars[^.]+\.)",
        r"(Bars represent[^.]+\.)",
    ]:
        m = re.search(pat, legend_text, re.I)
        if m:
            return legend_text[m.start():].strip()
    return ""


def find_p_value(snippet: str):
    """Extract verbatim printed P value from snippet -> (canonical_val, verbatim_quote) or (None, None).
    Strictly rejects generic star-legend keys (*p < 0.05, **p < 0.01) and p > 1.0."""
    s = extract.norm_text(snippet)
    # Strip trailing generic star-legend keys (ASCII * or Unicode ∗) before searching for panel-specific P values
    s_clean = re.sub(r"(?:^|[.;]\s*)(?:[\*\u2217]{1,4}\s*p\s*<\s*0\.\d+\s*[,;]\s*[\*\u2217]{1,4}\s*p\s*<.*|p\s*<\s*0\.\d+\s*\([\*\u2217]+\).*)$", "", s, flags=re.I)
    s_clean = re.sub(r"[\*\u2217]{1,4}\s*p\s*<\s*0\.\d+(?:\s*[,;]\s*[\*\u2217]{1,4}\s*p\s*<\s*0\.\d+)+", "", s_clean, flags=re.I)
    # Scientific notation: P = 6.8 × 10-5 or P = 4.8 × 10--5
    m = re.search(r"(\*{0,4}\s*p(?:\.adj)?\s*(=|<=|>=|<|>)\s*(\d+(?:\.\d+)?)\s*[×xX*]\s*10\^?\s*(-{1,2}\d+|\d+))", s_clean, re.I)
    if m:
        comp = "" if m.group(2) == "=" else m.group(2)
        exp = "-" + m.group(4).lstrip("-") if m.group(4).startswith("-") else m.group(4)
        val = f"{comp}{m.group(3)}e{exp}"
        q = m.group(0).strip()
        if extract.verify_stat("p_value", val, q, s, "printed_in_text"):
            return val, q
    # Standard decimal / scientific: P = 0.0022, P < 0.0001, p = 3.2e-4
    m = re.search(r"(\*{0,4}\s*p(?:\.adj)?\s*(=|<=|>=|<|>)\s*(\d+(?:\.\d+)?(?:[eE][-+]?\d+)?))", s_clean, re.I)
    if m:
        if float(m.group(3)) > 1.0:
            return None, None
        # Skip star-key clauses like '*P < 0.05' when followed by another star threshold or 'compared with'
        tail = s_clean[m.end():m.end() + 40]
        if re.match(r"^\s*[,;]\s*\*{1,4}\s*p\s*<", tail, re.I) or re.match(r"^\s*\(\*+\)", tail):
            return None, None
        # Skip single-star generic threshold if preceded by '*' and no specific comparison value
        if m.group(0).lstrip().startswith("*") and m.group(2) == "<" and m.group(3) in ("0.05", "0.01", "0.001", "0.005") and not re.search(r"student|t test|anova|mann-whitney|kruskal|exact", s_clean[max(0, m.start()-40):m.end()+40], re.I):
            return None, None
        comp = "" if m.group(2) == "=" else m.group(2)
        val = f"{comp}{m.group(3)}"
        q = m.group(0).strip()
        if extract.verify_stat("p_value", val, q, s, "printed_in_text"):
            return val, q
    return None, None


def find_sample_size(snippet: str):
    """Extract verbatim printed sample size from snippet -> (canonical_val, verbatim_quote) or (None, None)."""
    s = extract.norm_text(snippet)
    # n = 30-40 or n = 30 to 40
    m = re.search(r"\b(n\s*=\s*(\d+)\s*(?:-|to)\s*(\d+))\b", s, re.I)
    if m:
        val = f"{m.group(2)}-{m.group(3)}"
        q = m.group(0)
        if extract.verify_stat("sample_size", val, q, s, "printed_in_text"):
            return val, q
    # n = 3 / N = 3 (ignore n = 10,000 FACS cell counts if biological n is also present? Keep first explicit n=)
    m = re.search(r"\b(n\s*=\s*(\d+))\b", s, re.I)
    if m:
        val = m.group(2)
        q = m.group(0)
        if extract.verify_stat("sample_size", val, q, s, "printed_in_text"):
            return val, q
    # Spelled-out independent experiments / biological triplicates
    m = re.search(
        r"\b((?:two|three|four|five|six|seven|eight|nine|ten)\s+(?:independent\s+)?(?:experiments?|biological\s+replicates?|replicates?|differentiations?|donors?|mice|lines|batches)|biological\s+(?:duplicates?|triplicates?|quadruplicates?))\b",
        s, re.I,
    )
    if m:
        phrase = m.group(1)
        word = re.findall(r"[a-z]+", phrase.lower())
        num = next((WORD_TO_INT[w] for w in word if w in WORD_TO_INT), None)
        if num and extract.verify_stat("sample_size", num, phrase, s, "printed_in_text"):
            return num, phrase
    return None, None


def find_effect_size(snippet: str):
    """Extract verbatim quantitative % or fold-change effect size from panel snippet."""
    s = extract.norm_text(snippet)
    for m in re.finditer(r"([^.;]*?(?<!\w)(\d+(?:\.\d+)?%)(?!\w)[^.;]*)", s):
        ctx = m.group(0)
        val = m.group(2)
        # Skip ± SEM/SD percentages and reagent/loading percentages
        if re.search(r"[±+/\-]\s*" + re.escape(val), ctx):
            continue
        if re.search(r"loading\s+" + re.escape(val), ctx, re.I):
            continue
        if re.search(re.escape(val) + r"\s*(?:FBS|serum|lysate|of the total|SDS|BSA|PFA|Triton|DMSO|ethanol|methanol|glycerol|paraformaldehyde|total cell)", ctx, re.I):
            continue
        q = ctx.strip()[:220]
        if extract.verify_stat("effect_size", val, q, s, "printed_in_text"):
            return val, q
    m = re.search(r"([^.;]*?(?<!\w)(\d+(?:\.\d+)?)\s*(?:x|-?\s*fold)\b[^.;]*)", s, re.I)
    if m:
        val = f"{m.group(2)}x"
        q = m.group(0).strip()[:220]
        if extract.verify_stat("effect_size", val, q, s, "printed_in_text"):
            return val, q
    return None, None


def enrich_file(in_path: Path, out_path: Path, ft_dir: Path, verbose: bool = True):
    d = json.loads(in_path.read_text(encoding="utf-8"))
    added = {"effect_size": 0, "p_value": 0, "sample_size": 0}
    for p in d.get("papers", []):
        pmid = str(p.get("pmid") or "")
        ft_path = ft_dir / f"{pmid}.json"
        if not ft_path.exists():
            continue
        ft = json.loads(ft_path.read_text(encoding="utf-8"))
        if ft.get("status") != "full_text":
            continue
        blocks = ft.get("blocks") or []
        for idx, f in enumerate(p.get("findings", []), 1):
            if f.get("source") != "full_text":
                continue
            fig_num, panels = parse_fig_panels(f.get("location") or "")
            if not fig_num:
                continue
            legends = find_figure_legends(blocks, fig_num)
            if not legends:
                continue
            # Build panel slice + shared footer from matching legend(s)
            panel_texts = [extract_panel_slice(b["text"], panels) for b in legends]
            panel_slice = " ".join(t for t in panel_texts if t).strip()
            footer = " ".join(extract_shared_footer(b["text"]) for b in legends).strip()
            full_leg = " ".join(b["text"] for b in legends)

            # 1. P value: panel slice ONLY (never guess from shared star legend)
            if not (f.get("p_value") or {}).get("value") and panel_slice:
                val, q = find_p_value(panel_slice)
                if val and q and extract.find_block(q, legends):
                    f["p_value"] = {"value": val, "quote": q, "provenance": "printed_in_text"}
                    added["p_value"] += 1
                    if verbose:
                        print(f"  + [{pmid} F{idx} {f.get('location')}] p_value={val} | {q[:80]}")

            # 2. Sample size: panel slice first, then shared footer
            if not (f.get("sample_size") or {}).get("value"):
                for cand in (panel_slice, footer):
                    if not cand:
                        continue
                    val, q = find_sample_size(cand)
                    if val and q and extract.find_block(q, legends):
                        f["sample_size"] = {"value": val, "quote": q, "provenance": "printed_in_text"}
                        added["sample_size"] += 1
                        if verbose:
                            print(f"  + [{pmid} F{idx} {f.get('location')}] sample_size={val} | {q[:80]}")
                        break

            # 3. Quantitative effect size: panel slice only, when currently missing or qualitative
            cur_eff = (f.get("effect_size") or {}).get("value")
            if (not cur_eff or str(cur_eff).strip().lower() == "qualitative") and panel_slice:
                val, q = find_effect_size(panel_slice)
                if val and q and extract.find_block(q, legends):
                    f["effect_size"] = {"value": val, "quote": q, "provenance": "printed_in_text"}
                    added["effect_size"] += 1
                    if verbose:
                        print(f"  + [{pmid} F{idx} {f.get('location')}] effect_size={val} (was {cur_eff}) | {q[:80]}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Enriched {in_path} -> {out_path}: +{added['effect_size']} effect_size, +{added['p_value']} p_value, +{added['sample_size']} sample_size")
    return added


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fulltext", default="out/fulltext")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    enrich_file(Path(a.inp), Path(a.out), Path(a.fulltext), verbose=not a.quiet)


if __name__ == "__main__":
    main()
