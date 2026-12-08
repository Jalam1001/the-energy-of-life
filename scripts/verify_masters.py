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


ADDED = {"added-note", "related-project", "page-toc", "video-embed", "added-text"}   # documented additions on published pages
# (BreathWork note and readings entry in Chapter 8; "On this page" lists, video players and the Chapter 8 fasting
# paragraph from book.json "page_toc" / "additions"). Heading ids added by "heading_ids"/"page_toc" are not compared.


def is_chrome(t):
    for p in [t] + list(t.parents):
        if set(p.get("class") or []) & ADDED:
            return True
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


def blocks(root, skip=lambda t: False, ignore=()):
    out = []
    for t in root.find_all([b for b in BLOCKS if b not in ignore]):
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


def remap(soup, href_map):
    for a in soup.find_all("a", href=True):
        path, sep, frag = a["href"].partition("#")
        if path in href_map:
            a["href"] = href_map[path] + sep + frag


def compare(label, master_path, page_path, drop_master_h1_to, figure_override=None, href_map=None, master_soup=None):
    m = master_soup or BeautifulSoup(master_path.read_text(encoding="utf-8"), "html.parser")
    if href_map:
        remap(m, href_map)
    if figure_override and not apply_figure_override(m, ROOT / figure_override, label):
        return False, [], []
    mroot = m.find("main") or m.find("article")
    ignore = ("section",) if master_soup is not None else ()
    mb = blocks(mroot, is_chrome, ignore)
    page = BeautifulSoup(page_path.read_text(encoding="utf-8"), "html.parser")
    proot = page.find("article")
    # documented additions are reported, then removed so their containers compare cleanly
    added = [t for t in proot.find_all(True) if set(t.get("class") or []) & ADDED]
    added_notes = [norm(t.get_text())[:90] for t in added if not any(set(p.get("class") or []) & ADDED for p in t.parents)]
    # every in-page link (e.g. the "On this page" lists) must land on an element of this page
    ids = {t.get("id") for t in proot.find_all(id=True)}
    dead = [a["href"] for a in proot.find_all("a", href=True) if a["href"].startswith("#") and a["href"][1:] not in ids]
    for t in added:
        if not t.decomposed and not any(set(p.get("class") or []) & ADDED for p in t.parents):
            t.decompose()
    pb = blocks(proot, is_chrome, ignore)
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
    if dead:
        print(f"FAIL {label}: in-page links without a target: {dead[:5]}"); ok = False
    if added_notes:
        print(f"NOTE {label}: documented addition(s) skipped in comparison: " + "; ".join(added_notes))
    n_h2 = sum(1 for b in rest_m if b[0] == "h2")
    n_h3 = sum(1 for b in rest_m if b[0] == "h3")
    n_eq = sum(1 for b in rest_m if "equation" in b[1])
    links = [h for b in rest_m if b[0] != "li" for h in b[3]]
    print(f"{'OK  ' if ok else 'FAIL'} {label}: {len(rest_m)} blocks, {n_h2} h2, {n_h3} h3, {n_eq} equations, {len(links)} links")
    return ok, mb, rest_m


def assembled_master(ch):
    """Rebuild the expected Chapter 8 fragment from its source files the way the build documents it:
    first <h1> kept (checked as the chapter title), later files' <h1> -> <h2> and <h2> -> <h3>,
    footers dropped (replaced by refs-link chrome), citation paths pointed at the published readings."""
    href_map = {Path(r["html"]).name: "../" + r["html"] for r in ch.get("section_readings") or []}
    out = BeautifulSoup("<main><article></article></main>", "html.parser")
    root = out.article
    for i, rel in enumerate(ch["sources"]):
        part = BeautifulSoup((ROOT / rel).read_text(encoding="utf-8"), "html.parser")
        art = part.find("article")
        for f in art.find_all("footer"):
            f.decompose()
        if i:
            for h in art.find_all("h2"):
                h.name = "h3"
            for h in art.find_all("h1"):
                h.name = "h2"
        remap(art, href_map)
        for child in list(art.children):
            root.append(child.extract() if hasattr(child, "extract") else child)
    return out


def expected_chapter_h1(ch):
    if ch.get("unnumbered") or ch.get("number") == 0:
        return [ch["title"], f"{ch.get('kicker', 'Introduction')} — {ch['title']}"]
    if ch.get("source", "").endswith(".html") or ch.get("sources"):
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
        label = f"chapter {ch['number']}" if not unnumbered else (ch.get("kicker") or "introduction").lower()
        if ch.get("sources"):
            ok, *_ = compare(label + " (assembled from %d sources)" % len(ch["sources"]), None, html_path,
                             expected_chapter_h1(ch), master_soup=assembled_master(ch))
            allok &= ok
            for r in ch.get("section_readings") or []:
                msrc = ROOT / r["source"]
                h1 = norm(BeautifulSoup(msrc.read_text(encoding="utf-8"), "html.parser").h1.get_text())
                back = {Path(s).name: "../" + (ch.get("html") or f"chapters/{name}.html") for s in ch["sources"]}
                back.update(r.get("url_fixes") or {})
                for o, n in (r.get("url_fixes") or {}).items():
                    print(f"NOTE readings {r['html']}: documented URL replacement {o} -> {n}")
                ok, *_ = compare(f"readings {r['html']}", msrc, ROOT / r["html"], h1, href_map=back)
                allok &= ok
        elif src and src.endswith(".html"):
            ok, *_ = compare(label,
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
