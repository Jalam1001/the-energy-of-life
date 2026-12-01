#!/usr/bin/env python3
"""Build The Energy of Life: homepage, chapter pages, and the dated PDF.

Source of truth:
  book.json          book metadata + table of contents manifest
  manuscript/*.md    one Markdown file per chapter (NN-slug.md)
  figures/           images referenced from the Markdown as ../figures/<file>

Generated (commit these):
  index.html
  chapters/NN-slug.html
  the-energy-of-life.pdf

Usage:
  python3 scripts/build.py            # rebuild everything
  python3 scripts/build.py --today    # set edition_date to today first, then rebuild
  python3 scripts/build.py --no-pdf   # HTML only (fast preview)
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

try:
    import markdown
except ImportError:  # pragma: no cover
    sys.exit("Missing dependencies. Run:  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt\n"
             "then:  .venv/bin/python scripts/build.py")

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "book.json"
MD_DIR = ROOT / "manuscript"
CH_DIR = ROOT / "chapters"
ASSETS = ROOT / "assets"

esc = html.escape


# ----------------------------------------------------------------- manifest
def load_book(set_today: bool = False) -> dict:
    book = json.loads(BOOK.read_text(encoding="utf-8"))
    if set_today:
        book["edition_date"] = dt.date.today().isoformat()
        BOOK.write_text(json.dumps(book, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    d = dt.date.fromisoformat(book["edition_date"])
    book["edition_long"] = f"{d.strftime('%B')} {d.day}, {d.year}"
    book["full_title"] = f"{book['title']}: {book['subtitle']}"
    seen = set()
    for ch in book["chapters"]:
        ch["name"] = f"{ch['number']:02d}-{ch['slug']}"
        ch["md_path"] = f"manuscript/{ch['name']}.md"
        ch["html_path"] = f"chapters/{ch['name']}.html"
        ch["blob_url"] = f"{book['repo_url']}/blob/{book['branch']}/{ch['md_path']}"
        ch["published"] = ch["status"] == "published"
        if ch["number"] in seen:
            sys.exit(f"Duplicate chapter number {ch['number']}")
        seen.add(ch["number"])
        if ch["published"] and not (ROOT / ch["md_path"]).exists():
            sys.exit(f"Chapter {ch['number']} is 'published' but {ch['md_path']} is missing")
    known = {c["name"] + ".md" for c in book["chapters"]}
    for f in sorted(MD_DIR.glob("*.md")):
        if f.name not in known:
            print(f"warning: {f.relative_to(ROOT)} is not listed in book.json (it will not be published)")
    book["chapters"].sort(key=lambda c: c["number"])
    return book


# ----------------------------------------------------------------- markdown
LINK_MD = re.compile(r'^(?:\.\./manuscript/|\./)?(\d\d-[A-Za-z0-9-]+)\.md(#.*)?$')


def render_markdown(ch: dict, book: dict, target: str) -> str:
    """Render a chapter's Markdown to an HTML fragment.

    target = "web" or "pdf".  Text is never altered (no smart-quote conversion).
    """
    src = (ROOT / ch["md_path"]).read_text(encoding="utf-8")
    md = markdown.Markdown(
        extensions=["footnotes", "tables", "fenced_code", "attr_list", "md_in_html", "sane_lists", "toc"],
        extension_configs={"footnotes": {"BACKLINK_TEXT": "&#8617;"}, "toc": {"permalink": False}},
    )
    body = md.convert(src)

    # Drop the leading H1 (the page template renders the title from the manifest).
    m = re.match(r"\s*<h1[^>]*>(.*?)</h1>\s*", body, re.S)
    if m:
        h1 = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
        if h1 != ch["title"]:
            print(f"warning: {ch['md_path']} H1 {h1!r} differs from book.json title {ch['title']!r}")
        body = body[m.end():]

    # Lone images become <figure> with a caption (title attribute, else alt text).
    def fig(m):
        tag = m.group(1)
        alt = re.search(r'alt="([^"]*)"', tag)
        title = re.search(r'title="([^"]*)"', tag)
        cap = (title.group(1) if title else (alt.group(1) if alt else ""))
        if target == "web":
            tag = tag.replace("<img ", '<img loading="lazy" ', 1)
        cap_html = f"<figcaption>{cap}</figcaption>" if cap else ""
        return f"<figure>{tag}{cap_html}</figure>"
    body = re.sub(r"<p>\s*(<img [^>]*>)\s*</p>", fig, body)

    # Links to other chapters' Markdown files -> HTML page (web) or in-PDF anchor (pdf).
    by_name = {c["name"]: c for c in book["chapters"]}

    def link(m):
        href = html.unescape(m.group(1))
        mm = LINK_MD.match(href)
        if not mm or mm.group(1) not in by_name:
            return m.group(0)
        tgt, frag = by_name[mm.group(1)], mm.group(2) or ""
        if target == "web":
            new = f"{tgt['name']}.html{frag}"
        elif tgt["published"]:
            new = f"#chapter-{tgt['number']:02d}"
        else:
            new = book["site_url"]
        return f'href="{esc(new)}"'
    body = re.sub(r'href="([^"]+)"', link, body)

    if target == "pdf":  # keep ids unique when all chapters share one document
        pre = f"c{ch['number']:02d}-"
        body = re.sub(r'(?<=\s)id="([^"]+)"', lambda m: f'id="{pre}{m.group(1)}"', body)
        body = re.sub(r'href="#([^"]+)"', lambda m: f'href="#{pre}{m.group(1)}"'
                      if not m.group(1).startswith("chapter-") else m.group(0), body)
    return body


# ----------------------------------------------------------------- web pages
def head(book: dict, title: str, depth: str, desc: str, canonical: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="author" content="{esc(book['author'])}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="book">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta name="theme-color" content="#fbf6ec">
<link rel="stylesheet" href="{depth}assets/style.css">
</head>
"""


def site_footer(book: dict, depth: str) -> str:
    return f"""<footer class="site sans">
<p><strong>{esc(book['full_title'])}</strong> &middot; {esc(book['author'])} &middot; {esc(book['kind'])}</p>
<p>Current edition: {esc(book['edition_long'])} &middot;
<a href="{depth}{esc(book['pdf'])}">Download the PDF</a> &middot;
<a href="{esc(book['repo_url'])}">GitHub repository</a></p>
<p>This is a living manuscript. Pages are revised as the research develops.</p>
</footer>"""


def build_index(book: dict) -> str:
    chapters = book["chapters"]
    first = next((c for c in chapters if c["published"]), None)
    items = []
    for c in chapters:
        if c["published"]:
            items.append(
                f'<li class="published"><span class="num sans">{c["number"]}.</span>'
                f'<span class="name"><a href="{c["html_path"]}">{esc(c["title"])}</a></span>'
                f'<span class="badge sans published">Published</span></li>')
        else:
            items.append(
                f'<li class="planned"><span class="num sans">{c["number"]}.</span>'
                f'<span class="name">{esc(c["title"])}</span>'
                f'<span class="badge sans">Planned</span></li>')
    start = (f'<a class="btn primary sans" href="{first["html_path"]}">Start reading</a>' if first else "")
    n_pub = sum(c["published"] for c in chapters)
    return head(book, book["full_title"], "", book["description"], book["site_url"]) + f"""<body>
<main class="wrap">
<header class="hero">
<p class="kicker sans">{esc(book['kind'])}</p>
<h1 class="title">{esc(book['title'])}: {esc(book['subtitle'])}</h1>
<p class="byline sans">{esc(book['author'])} &middot; {esc(book['kind'])}</p>
<p class="lede">{esc(book['description'])}</p>
<div class="actions">
{start}
<a class="btn secondary sans" href="{esc(book['pdf'])}">Download the PDF<small>Current edition &middot; {esc(book['edition_long'])}</small></a>
<a class="btn secondary sans" href="{esc(book['repo_url'])}">GitHub repository</a>
</div>
</header>

<section aria-labelledby="toc">
<h2 class="section" id="toc">Table of contents</h2>
<ol class="toc">
{chr(10).join(items)}
</ol>
<p class="about sans">{n_pub} of {len(chapters)} sections published so far. Planned sections will appear here as they are approved.</p>
</section>

<section aria-labelledby="about">
<h2 class="section" id="about">About this living monograph</h2>
<p class="about">Each page is written in Markdown and published from the
<a href="{esc(book['repo_url'])}">open repository</a>, where every page links to its source
and the full revision history is visible. The PDF is rebuilt from the same files with every update.</p>
</section>
{site_footer(book, "")}
</main>
</body>
</html>
"""


def pager(book: dict, ch: dict, depth_to_root: str = "../") -> str:
    pubs = [c for c in book["chapters"] if c["published"]]
    prev = next((c for c in reversed(pubs) if c["number"] < ch["number"]), None)
    nxt = next((c for c in pubs if c["number"] > ch["number"]), None)
    if prev:
        p = f'<a class="prev" href="{prev["name"]}.html" rel="prev"><span class="dir sans">&larr; Previous</span>{prev["number"]}. {esc(prev["title"])}</a>'
    else:
        p = '<span class="prev"><span class="dir sans">&larr; Previous</span>Start of the book</span>'
    if nxt:
        n = f'<a class="next" href="{nxt["name"]}.html" rel="next"><span class="dir sans">Next &rarr;</span>{nxt["number"]}. {esc(nxt["title"])}</a>'
    else:
        later = next((c for c in book["chapters"] if c["number"] > ch["number"]), None)
        if later:
            n = f'<span class="next"><span class="dir sans">Next &rarr;</span>{later["number"]}. {esc(later["title"])} (planned)</span>'
        else:
            n = '<span class="next"><span class="dir sans">Next &rarr;</span>End of the book</span>'
    mid = f'<a class="mid" href="{depth_to_root}index.html#toc"><span class="dir sans">Contents</span>Table of contents</a>'
    return f'<nav class="pager sans" aria-label="Chapter navigation">{p}{mid}{n}</nav>'


def build_chapter(book: dict, ch: dict) -> str:
    body = render_markdown(ch, book, "web")
    canonical = book["site_url"] + ch["html_path"]
    title = f"{ch['title']} — {book['title']}"
    return head(book, title, "../", book["description"], canonical) + f"""<body>
<div class="topbar sans"><div class="wrap">
<a href="../index.html#toc">&larr; Contents</a>
<span class="book">{esc(book['title'])}</span>
<a href="../{esc(book['pdf'])}">Download PDF</a>
</div></div>
<article>
<p class="chapter-kicker sans">Chapter {ch['number']}</p>
<h1>{esc(ch['title'])}</h1>
{body}
<div class="chapter-meta sans">
<p><a href="{esc(ch['blob_url'])}">View the Markdown source on GitHub</a> ({esc(ch['md_path'])})</p>
<p><a href="../{esc(book['pdf'])}">Download the current PDF</a> &middot; Edition of {esc(book['edition_long'])}</p>
</div>
</article>
{pager(book, ch)}
<div class="wrap">{site_footer(book, "../")}</div>
</body>
</html>
"""


def build_404(book: dict) -> str:
    return head(book, f"Page not found — {book['title']}", "/the-energy-of-life/", book["description"], book["site_url"]) + f"""<body>
<main class="wrap"><header class="hero">
<p class="kicker sans">Page not found</p>
<h1 class="title">That page isn&rsquo;t here (yet).</h1>
<p class="lede">Some sections are still planned. Head back to the table of contents to see what&rsquo;s published.</p>
<div class="actions"><a class="btn primary sans" href="{esc(book['site_url'])}">Go to the contents</a></div>
</header></main></body></html>
"""


# ----------------------------------------------------------------- PDF
def build_pdf_html(book: dict) -> str:
    pubs = [c for c in book["chapters"] if c["published"]]
    toc = []
    for c in book["chapters"]:
        if c["published"]:
            toc.append(f'<li class="published"><span class="num">{c["number"]}.</span>'
                       f'<a class="name" href="#chapter-{c["number"]:02d}">{esc(c["title"])}</a></li>')
        else:
            toc.append(f'<li class="planned"><span class="num">{c["number"]}.</span>'
                       f'<span class="name">{esc(c["title"])} <span class="tag">&middot; planned</span></span></li>')
    secs = []
    for c in pubs:
        secs.append(f"""<section class="chapter" id="chapter-{c['number']:02d}">
<header><p class="chapter-kicker">Chapter {c['number']}</p><h1>{esc(c['title'])}</h1></header>
{render_markdown(c, book, 'pdf')}
<p class="srcnote" style="font-size:8pt;color:#6f655b;margin-top:2em">Source: <a href="{esc(c['blob_url'])}">{esc(c['md_path'])}</a> &middot; Online: <a href="{esc(book['site_url'] + c['html_path'])}">{esc(c['html_path'])}</a></p>
</section>""")
    created = dt.datetime.combine(dt.date.fromisoformat(book["edition_date"]), dt.time(12, 0)).isoformat()
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>{esc(book['full_title'])}</title>
<meta name="author" content="{esc(book['author'])}">
<meta name="description" content="{esc(book['description'])}">
<meta name="keywords" content="bioenergetics, mitochondria, health, healing, ATP, metabolism">
<meta name="dcterms.created" content="{created}">
<meta name="generator" content="scripts/build.py">
</head><body>
<section class="cover">
<p class="kicker">{esc(book['kind'])}</p>
<h1>{esc(book['title'])}</h1>
<p class="subtitle">{esc(book['subtitle'])}</p>
<p class="byline">{esc(book['author'])}</p>
<p class="edition">Edition of {esc(book['edition_long'])}</p>
<p class="desc">{esc(book['description'])}</p>
<p class="links"><strong>Read online</strong> <a href="{esc(book['site_url'])}">{esc(book['site_url'])}</a><br>
<strong>Repository</strong> <a href="{esc(book['repo_url'])}">{esc(book['repo_url'])}</a></p>
<p class="note">A living manuscript: this PDF contains the sections published as of the edition date. Newer editions are always at the link above.</p>
</section>
<section class="toc-page">
<h2>Contents</h2>
<ol>
{chr(10).join(toc)}
</ol>
<p class="legend">Tap a published title to jump to it. Planned sections are not yet written.</p>
</section>
{chr(10).join(secs)}
</body></html>
"""


def build_pdf(book: dict) -> Path:
    from weasyprint import CSS, HTML
    out = ROOT / book["pdf"]
    HTML(string=build_pdf_html(book), base_url=str(MD_DIR) + "/").write_pdf(
        out, stylesheets=[CSS(filename=str(ASSETS / "print.css"))], pdf_variant=None)
    return out


def summarize_pdf(path: Path) -> None:
    try:
        from pypdf import PdfReader
    except ImportError:
        print(f"{path.name}: built ({path.stat().st_size} bytes)")
        return
    r = PdfReader(str(path))
    links = sum(1 for p in r.pages for a in (p.get("/Annots") or []) if a.get_object().get("/Subtype") == "/Link")
    print(f"{path.name}: {len(r.pages)} pages, {links} link annotations, {path.stat().st_size} bytes")


# ----------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--today", action="store_true", help="set edition_date in book.json to today")
    ap.add_argument("--no-pdf", action="store_true", help="skip PDF generation")
    args = ap.parse_args()

    book = load_book(args.today)
    CH_DIR.mkdir(exist_ok=True)
    keep = set()
    for ch in book["chapters"]:
        if ch["published"]:
            (ROOT / ch["html_path"]).write_text(build_chapter(book, ch), encoding="utf-8")
            keep.add(ch["html_path"])
            print("wrote", ch["html_path"])
    for f in CH_DIR.glob("*.html"):  # remove pages that are no longer published
        if f"chapters/{f.name}" not in keep:
            f.unlink()
            print("removed", f"chapters/{f.name}")
    (ROOT / "index.html").write_text(build_index(book), encoding="utf-8")
    (ROOT / "404.html").write_text(build_404(book), encoding="utf-8")
    print("wrote index.html, 404.html")
    if not args.no_pdf:
        summarize_pdf(build_pdf(book))
    print(f"edition: {book['edition_long']}")


if __name__ == "__main__":
    main()
