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
BLOCKS = ["h1", "h2", "h3", "h4", "p", "ul", "ol", "li", "blockquote", "table", "hr", "pre", "div", "article", "section", "figure", "figcaption"]
CHROME = {
    "chapter-meta", "refs-link", "chapter-kicker", "reading-link", "back-link",
    "site-bar", "site-bar-inner", "site-title", "site-nav", "chapter-nav", "eyebrow", "back",
}


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def is_chrome(t):
    for p in [t] + list(t.parents):
        classes = set(p.get("class") or [])
        if classes & CHROME:
            return True
        if p.name in {"header", "nav", "footer"} and classes & {"site-bar", "chapter-nav", "site-nav"}:
            return True
        # Bare <footer> in a master is site chrome (readings/back links).
        if p.name == "footer":
            return True
    # Kicker line inside a master's <header> ("The Energy of Life · Chapter N").
    if t.name == "p" and t.parent is not None and t.parent.name == "header":
        if norm(t.get_text()).startswith("The Energy of Life"):
            return True
    return False


def blocks(root, skip=lambda t: False):
    out = []
    for t in root.find_all(BLOCKS):
        if t is root or skip(t):
            continue
        out.append((t.name, " ".join(t.get("class", [])), norm(t.get_text()),
                    tuple(a.get("href") for a in t.find_all("a")), t.decode_contents().strip() if t.name != "hr" else ""))
    return out


def first_h1_index(blist):
    for i, b in enumerate(blist):
        if b[0] == "h1":
            return i
    return -1


def apply_figure_override(m, override_path, label):
    """Documented exception: swap the master's <figure> for the published override, after checking
    that the override keeps the master caption's citation links (same hrefs, same order, same labels)."""
    old = m.find("figure")
    new = BeautifulSoup(override_path.read_text(encoding="utf-8"), "html.parser").find("figure")
    if old is None or new is None:
        print(f"FAIL {label}: figure override needs a <figure> in both master and override"); return False
    cites = lambda fig: [(a.get("href"), a.get("aria-label"), a.get_text()) for a in fig.select("figcaption sup a")]
    if cites(old) != cites(new):
        print(f"FAIL {label}: override caption citations differ from master\n  master:   {cites(old)}\n  override: {cites(new)}"); return False
    old.replace_with(new)
    print(f"NOTE {label}: Figure uses documented override {override_path.name} (master figure/caption replaced; citations identical)")
    return True


def compare(label, master_path, page_path, drop_master_h1_to, figure_override=None):
    m = BeautifulSoup(master_path.read_text(encoding="utf-8"), "html.parser")
    if figure_override and not apply_figure_override(m, ROOT / figure_override, label):
        return False, [], []
    mroot = m.find("main") or m.find("article")
    mb = blocks(mroot, is_chrome)
    page = BeautifulSoup(page_path.read_text(encoding="utf-8"), "html.parser")
    proot = page.find("article")
    pb = blocks(proot, is_chrome)
    ok = True
    mi, pi = first_h1_index(mb), first_h1_index(pb)
    if mi < 0 or pi < 0:
        print(f"FAIL {label}: missing h1 (master {mi}, page {pi})"); return False, mb, mb
    allowed = [norm(x) for x in ([drop_master_h1_to] if isinstance(drop_master_h1_to, str) else drop_master_h1_to)]
    if mb[mi][2] not in allowed:
        print(f"FAIL {label}: master h1 {mb[mi][2]!r} not in expected {allowed!r}"); ok = False
    if not pb[pi][2]:
        print(f"FAIL {label}: page h1 is empty"); ok = False
    elif not any(pb[pi][2] == a or pb[pi][2] in a or a in pb[pi][2] for a in allowed):
        print(f"FAIL {label}: page h1 {pb[pi][2]!r} does not match expected {allowed!r}"); ok = False
    rest_m, rest_p = mb[mi + 1 :], pb[pi + 1 :]
    if len(rest_m) != len(rest_p):
        print(f"FAIL {label}: block count master {len(rest_m)} vs page {len(rest_p)}")
        if len(rest_m) != len(rest_p):
            for i, (a, b) in enumerate(zip(rest_m, rest_p)):
                if a != b:
                    print(f"  first text-diff at {i}\n    master: {a[:4]}\n    page:   {b[:4]}")
                    break
            if len(rest_m) > len(rest_p):
                print("  extra master:", rest_m[len(rest_p)][:4])
            else:
                print("  extra page:", rest_p[len(rest_m)][:4])
        ok = False
    for i, (a, b) in enumerate(zip(rest_m, rest_p)):
        if a != b:
            print(f"FAIL {label}: block {i} differs\n  master: {a}\n  page:   {b}"); ok = False; break
    n_h2 = sum(1 for b in rest_m if b[0] == "h2")
    n_h3 = sum(1 for b in rest_m if b[0] == "h3")
    n_eq = sum(1 for b in rest_m if "equation" in b[1])
    links = [h for b in rest_m if b[0] != "li" for h in b[3]]
    print(f"{'OK  ' if ok else 'FAIL'} {label}: {len(rest_m)} blocks, {n_h2} h2, {n_h3} h3, {n_eq} equations, {len(links)} links")
    return ok, mb, rest_m


def expected_chapter_h1(ch):
    if ch.get("unnumbered") or ch.get("number") == 0:
        return ch["title"]
    if ch.get("source", "").endswith(".html"):
        return [ch["title"], f"Chapter {ch['number']} — {ch['title']}"]
    return ch["title"]


def main():
    book = json.loads((ROOT / "book.json").read_text(encoding="utf-8"))
    allok = True
    for ch in book["chapters"]:
        if ch["status"] != "published":
            continue
        unnumbered = bool(ch.get("unnumbered") or ch.get("number") == 0)
        name = ch.get("slug") if unnumbered else f"{ch['number']:02d}-{ch['slug']}"
        src = ch.get("source")
        html_path = ROOT / (ch.get("html") or f"chapters/{name}.html")
        if src and src.endswith(".html"):
            ok, *_ = compare(f"chapter {ch['number']}" if not unnumbered else "introduction",
                             ROOT / src, html_path, expected_chapter_h1(ch), ch.get("figure_override"))
            allok &= ok
        refs = ch.get("references")
        if isinstance(refs, dict) and refs.get("source", "").endswith(".html"):
            msrc = ROOT / refs["source"]
            page = ROOT / (refs.get("html") or f"references/{name}.html")
            h1 = norm(BeautifulSoup(msrc.read_text(encoding="utf-8"), "html.parser").h1.get_text())
            ok, *_ = compare(f"references {ch['number']}" if not unnumbered else "introduction readings",
                             msrc, page, h1)
            allok &= ok
    sys.exit(0 if allok else 1)


if __name__ == "__main__":
    main()
