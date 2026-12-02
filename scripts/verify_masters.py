#!/usr/bin/env python3
"""Verify that generated pages match their approved HTML masters block for block.

For each chapter whose source (or references source) is an HTML master, compare the ordered
list of (tag, text, links) blocks in the master against the generated web page.
Exit status 1 if anything differs. Requires beautifulsoup4.
"""
import json, re, sys
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
BLOCKS = ["h1", "h2", "h3", "h4", "p", "ul", "ol", "li", "blockquote", "table", "hr", "pre"]


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def blocks(root, skip=lambda t: False):
    out = []
    for t in root.find_all(BLOCKS):
        if skip(t):
            continue
        out.append((t.name, " ".join(t.get("class", [])), norm(t.get_text()),
                    tuple(a.get("href") for a in t.find_all("a")), t.decode_contents().strip() if t.name != "hr" else ""))
    return out


def compare(label, master_path, page_path, drop_master_h1_to):
    m = BeautifulSoup(master_path.read_text(encoding="utf-8"), "html.parser")
    mroot = m.find(["article", "main"])
    mb = blocks(mroot)
    page = BeautifulSoup(page_path.read_text(encoding="utf-8"), "html.parser")
    proot = page.find("article")

    def skip(t):  # site chrome only
        return any("chapter-meta" in (p.get("class") or []) or "refs-link" in (p.get("class") or [])
                   or "chapter-kicker" in (t.get("class") or []) for p in [t] + list(t.parents)) \
            or "chapter-kicker" in (t.get("class") or [])
    pb = blocks(proot, skip)
    # the master's first h1 is re-rendered by the template (as kicker + h1)
    assert mb[0][0] == "h1"
    exp_h1 = norm(drop_master_h1_to)
    ok = True
    if mb[0][2] != exp_h1:
        print(f"FAIL {label}: master h1 {mb[0][2]!r} != expected {exp_h1!r}"); ok = False
    rest_m = mb[1:]
    rest_p = pb[1:]  # pb[0] is the page h1
    if len(rest_m) != len(rest_p):
        print(f"FAIL {label}: block count master {len(rest_m)} vs page {len(rest_p)}"); ok = False
    for i, (a, b) in enumerate(zip(rest_m, rest_p)):
        if a != b:
            print(f"FAIL {label}: block {i} differs\n  master: {a}\n  page:   {b}"); ok = False; break
    n_h2 = sum(1 for b in rest_m if b[0] == "h2")
    n_h3 = sum(1 for b in rest_m if b[0] == "h3")
    n_eq = sum(1 for b in rest_m if "equation" in b[1])
    links = [h for b in rest_m if b[0] != "li" for h in b[3]]
    print(f"{'OK  ' if ok else 'FAIL'} {label}: {len(rest_m)} blocks, {n_h2} h2, {n_h3} h3, {n_eq} equations, {len(links)} links")
    return ok, mb, rest_m


def main():
    book = json.loads((ROOT / "book.json").read_text(encoding="utf-8"))
    allok = True
    for ch in book["chapters"]:
        if ch["status"] != "published":
            continue
        name = f"{ch['number']:02d}-{ch['slug']}"
        src = ch.get("source")
        if src and src.endswith(".html"):
            ok, *_ = compare(f"chapter {ch['number']}", ROOT / src, ROOT / "chapters" / f"{name}.html",
                             f"Chapter {ch['number']} — {ch['title']}")
            allok &= ok
        refs = ch.get("references")
        if isinstance(refs, dict) and refs.get("source", "").endswith(".html"):
            msrc = ROOT / refs["source"]
            h1 = norm(BeautifulSoup(msrc.read_text(encoding="utf-8"), "html.parser").h1.get_text())
            ok, *_ = compare(f"references {ch['number']}", msrc, ROOT / "references" / f"{name}.html", h1)
            allok &= ok
    sys.exit(0 if allok else 1)


if __name__ == "__main__":
    main()
