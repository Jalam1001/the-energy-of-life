#!/usr/bin/env python3
"""Build The Energy of Life: homepage, chapter pages, reference pages, and the dated PDF.

Source of truth:
  book.json                book metadata + table of contents manifest
  manuscript/*.md          one Markdown file per chapter (NN-slug.md)
  references/NN-slug.md    optional references for a chapter (same stem)
  *.master.html            alternative: an approved HTML master stored unmodified; set
                           "source" (and "references": {"source", "label"}) in book.json
  figures/                 images referenced from the Markdown as ../figures/<file>

Generated (commit these):
  index.html
  chapters/NN-slug.html
  references/NN-slug.html  (alongside its Markdown source)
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

# The designed cover image, stored byte-identical to the approved original (never cropped or retouched).
COVER_REL = "figures/cover.png"
COVER_PATH = ROOT / COVER_REL
COVER_ABS = COVER_PATH.as_uri()
COVER_W, COVER_H = 1122, 1402
COVER_ALT = "Cover of The Energy of Life: Bioenergetics, Health, and Healing, by Javed Alam"
BOOK = ROOT / "book.json"
MD_DIR = ROOT / "manuscript"
CH_DIR = ROOT / "chapters"
REF_DIR = ROOT / "references"
ASSETS = ROOT / "assets"

esc = html.escape


# ----------------------------------------------------------------- manifest
def load_book(set_today: bool = False) -> dict:
    book = json.loads(BOOK.read_text(encoding="utf-8"))
    if set_today:
        today = dt.date.today().isoformat()
        if book["edition_date"] != today:
            book["edition_date"] = today
            text = BOOK.read_text(encoding="utf-8")
            updated, n = re.subn(r'("edition_date"\s*:\s*")[^"]*(")', rf"\g<1>{today}\2", text, count=1)
            BOOK.write_text(updated if n else json.dumps(book, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    d = dt.date.fromisoformat(book["edition_date"])
    book["edition_long"] = f"{d.strftime('%B')} {d.day}, {d.year}"
    book["full_title"] = f"{book['title']}: {book['subtitle']}"
    # Edition label shown wherever the edition is identified: "Version 0.1 · December 8, 2026".
    version = str(book.get("version") or "").strip()
    book["version_label"] = f"Version {version}" if version else ""
    book["edition_label"] = " &middot; ".join(esc(x) for x in (book["version_label"], book["edition_long"]) if x)
    seen = set()
    for ch in book["chapters"]:
        ch["unnumbered"] = bool(ch.get("unnumbered") or ch.get("number") == 0)
        ch["kicker"] = ch.get("kicker") or ("Introduction" if ch["unnumbered"] else f"Chapter {ch['number']}")
        ch["name"] = ch["slug"] if ch["unnumbered"] else f"{ch['number']:02d}-{ch['slug']}"
        ch["md_path"] = ch.get("source") or f"manuscript/{ch['name']}.md"   # chapter source (Markdown or HTML master)
        ch["html_path"] = ch.get("html") or f"chapters/{ch['name']}.html"
        ch["blob_url"] = f"{book['repo_url']}/blob/{book['branch']}/{ch['md_path']}"
        ch["anchor"] = ch.get("anchor") or ("introduction" if ch["unnumbered"] else f"chapter-{ch['number']:02d}")
        refcfg = ch.get("references") or {}
        if isinstance(refcfg, str):
            refcfg = {"source": refcfg}
        ch["ref_md_path"] = refcfg.get("source") or f"references/{ch['name']}.md"
        ch["ref_label"] = refcfg.get("label") or "References for this chapter."
        ch["ref_kicker"] = refcfg.get("kicker") or ch["kicker"]
        ch["ref_toc_label"] = refcfg.get("toc_label")
        ch["ref_back_label"] = refcfg.get("back_label") or (
            "← Return to the Introduction" if ch["unnumbered"] else f"Back to Chapter {ch['number']}: {ch['title']}"
        )
        ch["ref_html_path"] = refcfg.get("html") or f"references/{ch['name']}.html"
        ch["ref_blob_url"] = f"{book['repo_url']}/blob/{book['branch']}/{ch['ref_md_path']}"
        ch["ref_anchor"] = refcfg.get("anchor") or (
            "references-introduction" if ch["unnumbered"] else f"references-{ch['number']:02d}"
        )
        ch["has_references"] = (ROOT / ch["ref_md_path"]).exists()
        ch["ref_title"] = f"References — {ch['title']}"
        if ch["has_references"]:
            src = (ROOT / ch["ref_md_path"]).read_text(encoding="utf-8")
            if ch["ref_md_path"].endswith(".html"):
                m = re.search(r"<h1[^>]*>(.*?)</h1>", src, re.S)
                if m:
                    ch["ref_title"] = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
            else:
                m = re.match(r"\s*#\s+(.+?)\s*$", src, re.M)
                if m:
                    ch["ref_title"] = m.group(1).strip()
        if ch.get("sources"):
            # One chapter page assembled from several approved HTML files (Chapter 8).
            ch["md_path"] = ch.get("source_dir") or str(Path(ch["sources"][0]).parent)
            ch["blob_url"] = f"{book['repo_url']}/tree/{book['branch']}/{ch['md_path']}"
            ch["has_references"] = False
        ch["readings"] = []
        for rd in ch.get("section_readings") or []:
            rd = dict(rd)
            rd["html_path"] = rd["html"]
            rd["blob_url"] = f"{book['repo_url']}/blob/{book['branch']}/{rd['source']}"
            rd["anchor"] = f"references-{ch['number']:02d}-{rd['key']}"
            rd["prefix"] = f"r{ch['number']:02d}{rd['key']}-"
            rd["back_href"] = Path(ch["html_path"]).name + (rd.get("back_fragment") or "")
            src = (ROOT / rd["source"]).read_text(encoding="utf-8")
            m = re.search(r"<h1[^>]*>(.*?)</h1>", src, re.S)
            rd["title"] = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else rd["label"]
            ch["readings"].append(rd)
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
    if REF_DIR.exists():
        known_ref = {Path(c["ref_md_path"]).name for c in book["chapters"]}
        known_ref |= {f.name for f in REF_DIR.glob("*.master.html")}
        for f in sorted(REF_DIR.glob("*.md")):
            if f.name not in known_ref:
                print(f"warning: {f.relative_to(ROOT)} does not match a chapter in book.json (it will not be published)")
    book["chapters"].sort(key=lambda c: c["number"])
    return book


# ----------------------------------------------------------------- markdown
LINK_MD = re.compile(r'^(?:\.\./(?:manuscript|references)/|\./)?(\d\d-[A-Za-z0-9-]+)\.md(#.*)?$')


def ordered_list_starts(src: str) -> list[int]:
    """Start number of each top-level ordered list in the Markdown source."""
    starts: list[int] = []
    in_list = False
    for line in src.splitlines():
        m = re.match(r"^(\d+)\.\s+\S", line)
        if m:
            if not in_list:
                starts.append(int(m.group(1)))
                in_list = True
        elif line.strip() == "" or re.match(r"^\s+\S", line):
            continue
        else:
            in_list = False
    return starts


def apply_ol_starts(src: str, body: str) -> str:
    """Preserve explicit Markdown numbering (1, 2, 3…) across headings.

    Python-Markdown already emits <ol start="N"> for lists that do not begin at 1.
    This fills in a missing start attribute if a future parser omits it.
    WeasyPrint 70 ignores start=, so also set the list-item counter explicitly.
    """
    starts = ordered_list_starts(src)
    i = 0

    def repl(m: re.Match) -> str:
        nonlocal i
        tag = m.group(0)
        sm = re.search(r'\sstart="(\d+)"', tag)
        start = int(sm.group(1)) if sm else (starts[i] if i < len(starts) else 1)
        i += 1
        if start == 1:
            return tag
        if not sm:
            tag = tag[:-1] + f' start="{start}">'
        reset = f'counter-reset: list-item {start - 1}'
        if re.search(r'\sstyle="', tag):
            tag = re.sub(r'\sstyle="', f' style="{reset}; ', tag, count=1)
        else:
            tag = tag[:-1] + f' style="{reset}">'
        return tag

    return re.sub(r"<ol(?:\s[^>]*)?>", repl, body)


def extract_html_master(src: str, path: Path) -> str:
    """Return the manuscript fragment from an approved HTML master.

    Site chrome (top bar, pager, footer, and the master's own readings/back
    links) is removed so the site template can supply navigation. All
    manuscript text, headings, lists, quotations, and typographic wrappers
    are left unchanged.

    Masters without site chrome (Chapters 2 and 3) are sliced out of the
    source as a raw substring so character entities and tag spelling are
    preserved exactly.
    """
    if not re.search(r'class="[^"]*(?:site-bar|chapter-nav|site-nav)', src):
        main = re.search(r"<main\b[^>]*>(.*)</main>", src, re.S)
        article = re.search(r"<article\b[^>]*>(.*)</article>", src, re.S)
        if main:
            inner = main.group(1)
            # Unwrap a single outer <article> (not inner entry articles) once any
            # trailing <footer> of readings/back links has been removed.
            trimmed = re.sub(r"\s*<footer\b[^>]*>.*?</footer>\s*$", "", inner, count=1, flags=re.S)
            wrap = re.match(r"\s*<article\b[^>]*>(.*)</article>\s*$", trimmed, re.S)
            body = wrap.group(1) if wrap else trimmed
        elif article:
            body = article.group(1)
        else:
            sys.exit(f"{path.relative_to(ROOT)}: no <article> or <main> element found")
        # Page chrome some masters carry inside the manuscript root: a bare
        # "The Energy of Life · Chapter N" breadcrumb <nav>, a <header> wrapping a
        # kicker plus the <h1> and any deck/lede, and a trailing <footer>. The
        # site template supplies the chrome; the <h1> is re-rendered and the
        # remaining header text is kept.
        body = re.sub(r"^\s*<nav>\s*The Energy of Life\s*·[^<]*</nav>\s*", "", body)
        body = re.sub(
            r"^\s*<header>\s*(?:<(?:p|small)[^>]*>.*?</(?:p|small)>\s*)?(<h1\b.*?</h1>)(.*?</header>)",
            lambda m: m.group(1) + re.sub(r"</header>\s*$", "", m.group(2)),
            body,
            count=1,
            flags=re.S,
        )
        body = re.sub(r"\s*<footer\b[^>]*>.*?</footer>\s*$", "", body, count=1, flags=re.S)
        return body
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        sys.exit("beautifulsoup4 is required to build HTML masters with site chrome. "
                 "Run: .venv/bin/pip install -r requirements.txt")
    soup = BeautifulSoup(src, "html.parser")
    root = soup.find("main") or soup.find("article")
    if root is None:
        sys.exit(f"{path.relative_to(ROOT)}: no <article> or <main> element found")
    for sel in (".site-bar", "header.site-bar", "nav.site-nav", "nav.chapter-nav",
                "footer", ".reading-link", ".back-link", "p.back"):
        for el in root.select(sel):
            el.decompose()
    # Eyebrow becomes the page kicker; drop it so the template does not repeat it.
    for el in list(root.children):
        if getattr(el, "name", None) is None:
            continue
        if el.name == "p" and "eyebrow" in (el.get("class") or []):
            el.decompose()
        break
    return "".join(str(c) for c in root.children)



def page_name(ch: dict, refs: bool = False) -> str:
    return Path(ch["ref_html_path"] if refs else ch["html_path"]).name


def nav_label(ch: dict) -> str:
    if ch.get("unnumbered"):
        return f"{ch.get('kicker') or 'Introduction'} — {ch['title']}"
    return f"{ch['number']}. {ch['title']}"


def toc_num(ch: dict) -> str:
    return f"{ch.get('kicker') or 'Introduction'}." if ch.get("unnumbered") else f"{ch['number']}."



def rewrite_pdf_internal_hrefs(body: str, book: dict) -> str:
    """Turn chapter and readings page hrefs into in-PDF anchors, keeping fragments."""
    routes = []
    site = book.get("site_url") or ""
    for c in book["chapters"]:
        prefix = f"c{c['number']:02d}-"
        for path in filter(None, [c.get("html_path"), Path(c.get("html_path") or "").name]):
            routes.append((path, site + path if site else "", c["anchor"], prefix))
        for rd in c.get("readings") or []:
            for path in filter(None, [rd["html_path"], Path(rd["html_path"]).name]):
                routes.append((path, site + path if site else "", rd["anchor"], rd["prefix"]))
        if c.get("has_references"):
            rprefix = f"r{c['number']:02d}-"
            for path in filter(None, [c.get("ref_html_path"), Path(c.get("ref_html_path") or "").name]):
                routes.append((path, site + path if site else "", c["ref_anchor"], rprefix))

    def repl(m: re.Match) -> str:
        href = html.unescape(m.group(1))
        if href.startswith(("#", "mailto:", "tel:")):
            return m.group(0)
        path, frag = href.split("#", 1) if "#" in href else (href, "")
        path = path.strip()
        for rel, absurl, anchor, prefix in routes:
            if path == rel or path.endswith("/" + rel) or (absurl and path == absurl):
                return f'href="#{prefix + frag if frag else anchor}"'
        return m.group(0)

    return re.sub(r'href="([^"]+)"', repl, body)


def render_md_file(path: Path, expected_h1: str | None, book: dict, target: str, id_prefix: str = "",
                   figure_override: str | None = None, fragment: str | None = None,
                   href_map: dict | None = None, append_html: str = "", ch: dict | None = None) -> str:
    """Render a source file (Markdown, or an approved HTML master) to an HTML fragment.

    Text is never altered. HTML masters are used as-is: only the surrounding page chrome
    (<html>/<head>/<style>, the <article>/<main> wrapper and the leading <h1>, which the
    page template re-renders) is removed.
    """
    src = path.read_text(encoding="utf-8")
    if fragment is not None:
        body = fragment
    elif path.suffix == ".html":
        body = extract_html_master(src, path)
        if target == "pdf":
            body = apply_ol_starts(src, body)
    else:
        md = markdown.Markdown(
            extensions=["footnotes", "tables", "fenced_code", "attr_list", "md_in_html", "sane_lists", "toc"],
            extension_configs={"footnotes": {"BACKLINK_TEXT": "&#8617;"}, "toc": {"permalink": False}},
        )
        body = md.convert(src)
        body = apply_ol_starts(src, body)

    if href_map:
        body = remap_hrefs(body, href_map)
    if append_html:
        body = body.rstrip() + "\n" + append_html + "\n"
    if figure_override:
        # Documented exception: the approved master keeps its original <figure> byte-for-byte;
        # the published page and PDF swap in the improved figure + caption stored in the repo.
        fig_new = (ROOT / figure_override).read_text(encoding="utf-8").strip()
        body, n_sub = re.subn(r"<figure\b.*?</figure>", lambda _m: fig_new, body, count=1, flags=re.S)
        if n_sub != 1:
            sys.exit(f"{path.relative_to(ROOT)}: figure_override set but no <figure> found")

    m = re.match(r"\s*<h1[^>]*>(.*?)</h1>\s*", body, re.S)
    if m:
        h1 = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
        allowed = (expected_h1,) if isinstance(expected_h1, str) else tuple(expected_h1 or ())
        if allowed and h1 not in allowed:
            print(f"warning: {path.relative_to(ROOT)} H1 {h1!r} differs from expected title {allowed!r}")
        body = body[m.end():]

    if ch is not None:
        body = apply_page_additions(body, ch, book, target, id_prefix)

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

    if target == "pdf" and "<svg" in body:
        # WeasyPrint ignores page CSS for SVG text: give each inline SVG a font that fits the
        # master's label boxes, and (as on the web) shrink the one label that is wider than its box.
        body = body.replace("<svg ", '<svg font-family="Liberation Sans, Arimo, Arial, Helvetica, sans-serif" ')
        body = body.replace('font-family="system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"',
                            'font-family="Liberation Sans, Arimo, Arial, Helvetica, sans-serif"')
        body = re.sub(r'(<text\b[^>]*?) font-size="11"([^>]*?\bx="257\.0" y="265\.0">Androgen)', r'\1 font-size="8.9"\2', body)
        body = re.sub(r'(<text\b[^>]*?) font-size="11"( font-weight="bold")', r'\1 font-size="10.3"\2', body)
    if target == "pdf" and id_prefix:
        body = re.sub(r'(?<=\s)id="([^"]+)"', lambda m: f'id="{id_prefix}{m.group(1)}"', body)
        # inline-SVG references (marker-end="url(#arrow3)") must follow their prefixed ids
        body = re.sub(r'url\(#([^)]+)\)', lambda m: f"url(#{id_prefix}{m.group(1)})", body)
        body = re.sub(
            r'href="#([^"]+)"',
            lambda m: f'href="#{id_prefix}{m.group(1)}"'
            if not m.group(1).startswith(("chapter-", "references-", "introduction", "c0", "r0")) else m.group(0),
            body,
        )
        body = rewrite_pdf_internal_hrefs(body, book)
    return body


# ----------------------------------------------------------------- documented page additions
# Additions that appear on the published page and in the PDF while the approved source files stay
# unchanged (verify_masters.py skips them by class and checks that they are present):
#   heading_ids   {"<exact heading text>": "id"}  stable anchors for headings that have no id
#   page_toc      {"levels": ["h2", "h3"]}        compact clickable "On this page" list near the top
#   additions     [{"where": ..., "video": "<id>"} or {"where": ..., "html": "..."}]
#                 where = {"end": true} | {"end_of_id": "x"} | {"after_paragraph_containing": "text"}
# Book-level "videos" {"<id>": {"title", "still"}}: an embedded YouTube player on the web page; the
# PDF shows the video's thumbnail still with its title as a caption (no URL).
ADDED_CLASSES = ("page-toc", "video-embed", "added-text")


def heading_plain(inner: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", inner))).strip()


def auto_heading_id(text: str, used: set) -> str:
    m = re.match(r"^(\d+)\.(\d+)\.?\s", text)
    if m:
        base = f"section-{m.group(1)}-{m.group(2)}"
    else:
        base = re.sub(r"[^a-z0-9]+", "-", text.lower().replace("’", "").replace("'", "")).strip("-")[:60].strip("-")
    hid, n = base, 2
    while hid in used:
        hid, n = f"{base}-{n}", n + 1
    used.add(hid)
    return hid


def video_html(book: dict, vid: str, target: str) -> str:
    v = book["videos"][vid]
    title = esc(v["title"])
    if target == "web":
        return (f'<figure class="video-embed"><div class="video-frame">'
                f'<iframe src="https://www.youtube.com/embed/{esc(vid)}" title="{title}" loading="lazy" '
                f'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" '
                f'referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe></div>'
                f'<figcaption>Video: <cite>{title}</cite></figcaption></figure>')
    return (f'<figure class="video-embed video-still"><img src="../{esc(v["still"])}" alt="Still from the video {title}">'
            f'<figcaption>Video: <cite>{title}</cite></figcaption></figure>')


def apply_page_additions(body: str, ch: dict, book: dict, target: str, id_prefix: str = "") -> str:
    heading_ids = ch.get("heading_ids") or {}
    toc_cfg = ch.get("page_toc")
    levels = tuple((toc_cfg or {}).get("levels") or ())
    used = set(re.findall(r'\sid="([^"]+)"', body))
    entries = []   # (level, id, label)

    def head_repl(m: re.Match) -> str:
        tag, attrs, inner = m.group(1), m.group(2) or "", m.group(3)
        text = heading_plain(inner)
        idm = re.search(r'\sid="([^"]+)"', attrs)
        hid = idm.group(1) if idm else None
        if not hid and text in heading_ids:
            hid = heading_ids[text]
            if hid in used:
                sys.exit(f"heading id {hid!r} for {text!r} already exists")
            used.add(hid)
            attrs = f' id="{hid}"' + attrs
        if tag in levels:
            if not hid:
                # first heading of a <section id=…> (Chapter 8 parts): link to the section itself
                sec = re.search(r'<section\b[^>]*\bid="([^"]+)"[^>]*>\s*$', body[:m.start()])
                if sec:
                    hid = sec.group(1)
                else:
                    hid = auto_heading_id(text, used)
                    attrs = f' id="{hid}"' + attrs
            entries.append((tag, hid, text))
        return f"<{tag}{attrs}>{inner}</{tag}>"

    if heading_ids or levels:
        body = re.sub(r"<(h[2-4])(\s[^>]*)?>(.*?)</\1>", head_repl, body, flags=re.S)
        missing = [t for t, i in heading_ids.items() if f'id="{i}"' not in body]
        if missing:
            sys.exit(f"Chapter {ch['number']}: heading_ids target(s) not found: {missing}")

    if levels and entries:
        pre = id_prefix if target == "pdf" else ""
        top = levels[0]
        items, cur = [], None
        for tag, hid, text in entries:
            a = f'<a href="#{esc(pre + hid)}">{esc(text)}</a>'
            if tag == top or cur is None:
                if cur is not None:
                    items.append(cur)
                cur = [a, []]
            else:
                cur[1].append(a)
        items.append(cur)
        lis = []
        for a, subs in items:
            sep = ' <span class="sep" aria-hidden="true">·</span> '
            sub = f'<span class="page-toc-sub">{sep.join(subs)}</span>' if subs else ""
            lis.append(f"<li>{a}{sub}</li>")
        nav = (f'<nav class="page-toc sans" aria-label="On this page"><p class="page-toc-title">On this page</p>'
               f'<ol>{"".join(lis)}</ol></nav>')
        first = re.search(rf"<{top}\b", body)
        # place it before the first listed heading (or before its enclosing <section>)
        pos = first.start()
        sec = re.search(r'<section\b[^>]*>\s*$', body[:pos])
        if sec:
            pos = sec.start()
        body = body[:pos] + nav + "\n" + body[pos:]

    for add in ch.get("additions") or []:
        frag = video_html(book, add["video"], target) if add.get("video") else add[target if target in add else "html"]
        where = add["where"]
        if where.get("end"):
            body = body.rstrip() + "\n" + frag + "\n"
        elif where.get("end_of_id"):
            m = re.search(rf'<section\b[^>]*\bid="{re.escape(where["end_of_id"])}"[^>]*>.*?(?=</section>)', body, re.S)
            if not m:
                sys.exit(f"Chapter {ch['number']}: addition target section #{where['end_of_id']} not found")
            body = body[:m.end()] + frag + "\n" + body[m.end():]
        elif where.get("after_paragraph_containing"):
            i = body.find(where["after_paragraph_containing"])
            if i < 0:
                sys.exit(f"Chapter {ch['number']}: addition anchor text not found: {where['after_paragraph_containing']!r}")
            j = body.index("</p>", i) + len("</p>")
            body = body[:j] + "\n  " + frag + body[j:]
        else:
            sys.exit(f"Chapter {ch['number']}: unknown addition position {where}")
    return body


def remap_hrefs(body: str, href_map: dict) -> str:
    """Point links at their published locations: href="old.html#x" -> href="new.html#x"."""
    def repl(m: re.Match) -> str:
        path, sep, frag = m.group(1).partition("#")
        return f'href="{href_map[path]}{sep}{frag}"' if path in href_map else m.group(0)
    return re.sub(r'href="([^"]+)"', repl, body)


def assemble_sources(ch: dict) -> str:
    """Join several approved HTML files into one chapter fragment (no nested documents).

    Wording, emphasis and paragraphs are copied unchanged. Only structure is adapted:
    the first file's <h1> (the chapter title) is dropped because the template renders it;
    each later file's <h1> becomes that section's <h2> (its sub-headings become <h3>) inside
    <section id="<article id>">; each file's footer readings link becomes a refs-link paragraph;
    citation links are pointed at the published readings pages; and the configured additions
    (for example the BreathWork note) are inserted after the named element.
    """
    href_map = {Path(rd["html"]).name: "../" + rd["html"] for rd in ch.get("section_readings") or []}
    out = []
    for i, rel in enumerate(ch["sources"]):
        path = ROOT / rel
        src = path.read_text(encoding="utf-8")
        art = re.search(r"<article\b([^>]*)>", src)
        art_id = re.search(r'\bid="([^"]+)"', art.group(1)).group(1) if art and 'id="' in art.group(1) else None
        foot = re.search(r"<footer\b[^>]*>(.*?)</footer>", src, re.S)
        link = re.search(r'<a href="([^"]+)">(.*?)</a>', foot.group(1), re.S) if foot else None
        body = extract_html_master(src, path).strip()
        if i == 0:
            body = re.sub(r"^\s*<h1\b.*?</h1>\s*", "", body, count=1, flags=re.S)
        else:
            body = re.sub(r"<(/?)h2\b", r"<\1h3", body)
            body = re.sub(r"<(/?)h1\b", r"<\1h2", body)
        for ins in ch.get("insertions") or []:
            if ins.get("part", 0) != i:
                continue
            m = re.search(rf'<(\w+)\b[^>]*\bid="{re.escape(ins["after_id"])}"[^>]*>.*?</\1>', body, re.S)
            if not m:
                sys.exit(f"{rel}: insertion target #{ins['after_id']} not found")
            body = body[:m.end()] + "\n  " + ins["html"] + body[m.end():]
        body = remap_hrefs(body, href_map)
        if link:
            target = href_map.get(link.group(1), link.group(1))
            body += f'\n<p class="refs-link"><a href="{esc(target)}">{link.group(2)}</a></p>'
        out.append(f'<section class="chapter-part" id="{art_id}">\n{body}\n</section>' if art_id else body)
    return "\n".join(out) + "\n"


def render_markdown(ch: dict, book: dict, target: str) -> str:
    prefix = f"c{ch['number']:02d}-" if target == "pdf" else ""
    if ch.get("sources"):
        return render_md_file(ROOT / ch["sources"][0], None, book, target, prefix, fragment=assemble_sources(ch), ch=ch)
    if ch.get("unnumbered") and ch["md_path"].endswith(".html"):
        expected = (ch["title"], f"{ch['kicker']} — {ch['title']}")
    elif ch.get("unnumbered") or not ch["md_path"].endswith(".html"):
        expected = ch["title"]
    else:  # HTML masters may carry a "Chapter N — " prefix on their H1 or just the title
        expected = (ch["title"], f"Chapter {ch['number']} — {ch['title']}")
    return render_md_file(ROOT / ch["md_path"], expected, book, target, prefix, ch.get("figure_override"), ch=ch)


def render_references(ch: dict, book: dict, target: str) -> str:
    prefix = f"r{ch['number']:02d}-" if target == "pdf" else ""
    return render_md_file(ROOT / ch["ref_md_path"], ch["ref_title"], book, target, prefix)


def render_section_readings(ch: dict, rd: dict, book: dict, target: str) -> str:
    prefix = rd["prefix"] if target == "pdf" else ""
    href_map = {Path(s).name: "../" + ch["html_path"] for s in ch.get("sources") or []}
    href_map.update(rd.get("url_fixes") or {})   # documented replacements for moved sources
    return render_md_file(ROOT / rd["source"], rd["title"], book, target, prefix,
                          href_map=href_map, append_html=rd.get("append_html", ""))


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
<p>Current edition: {book['edition_label']} &middot;
<a href="{depth}{esc(book['pdf'])}">Download the PDF</a> &middot;
<a href="{esc(book['repo_url'])}">GitHub repository</a></p>
<p>This is a living manuscript. Pages are revised as the research develops.</p>
</footer>"""


def build_index(book: dict) -> str:
    chapters = book["chapters"]
    first = next((c for c in chapters if c["published"]), None)
    items = []
    for c in chapters:
        kind = "front" if c.get("unnumbered") else ""
        if c.get("unnumbered"):
            label = f"{c['kicker']}. {c['title']}"
            if c["published"]:
                items.append(
                    f'<li class="published front"><span class="name">'
                    f'<a href="{c["html_path"]}">{esc(label)}</a></span>'
                    f'<span class="badge sans published">Published</span></li>')
            else:
                items.append(
                    f'<li class="planned front"><span class="name">{esc(label)}</span>'
                    f'<span class="badge sans">Planned</span></li>')
            continue
        if c["published"]:
            items.append(
                f'<li class="published"><span class="num sans">{esc(toc_num(c))}</span>'
                f'<span class="name"><a href="{c["html_path"]}">{esc(c["title"])}</a></span>'
                f'<span class="badge sans published">Published</span></li>')
        else:
            items.append(
                f'<li class="planned"><span class="num sans">{esc(toc_num(c))}</span>'
                f'<span class="name">{esc(c["title"])}</span>'
                f'<span class="badge sans">Planned</span></li>')
    start = (f'<a class="btn primary sans" href="{first["html_path"]}">Start reading</a>' if first else "")
    n_pub = sum(c["published"] for c in chapters)
    return head(book, book["full_title"], "", book["description"], book["site_url"]) + f"""<body>
<main class="wrap">
<figure class="cover-art"><img src="{COVER_REL}" width="{COVER_W}" height="{COVER_H}" alt="{esc(COVER_ALT)}"></figure>
<header class="hero">
<p class="kicker sans">{esc(book['kind'])}</p>
<h1 class="title">{esc(book['title'])}: {esc(book['subtitle'])}</h1>
<p class="byline sans">{esc(book['author'])} &middot; {esc(book['kind'])}</p>
<p class="lede">{esc(book['description'])}</p>
<div class="actions">
{start}
<a class="btn secondary sans" href="{esc(book['pdf'])}">Download the PDF<small>Current edition &middot; {book['edition_label']}</small></a>
<a class="btn secondary sans" href="{esc(book['repo_url'])}">GitHub repository</a>
</div>
</header>

<section aria-labelledby="toc">
<h2 class="section" id="toc">Table of contents</h2>
<ol class="toc">
{chr(10).join(items)}
</ol>
<p class="about sans">{(f"All {n_pub} sections are published." if n_pub == len(chapters) else f"{n_pub} of {len(chapters)} sections published so far. Planned sections will appear here as they are approved.")}</p>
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
        p = (f'<a class="prev" href="{esc(page_name(prev))}" rel="prev">'
             f'<span class="dir sans">&larr; Previous</span>{esc(nav_label(prev))}</a>')
    else:
        p = '<span class="prev"><span class="dir sans">&larr; Previous</span>Start of the book</span>'
    if nxt:
        n = (f'<a class="next" href="{esc(page_name(nxt))}" rel="next">'
             f'<span class="dir sans">Next &rarr;</span>{esc(nav_label(nxt))}</a>')
    else:
        later = next((c for c in book["chapters"] if c["number"] > ch["number"]), None)
        if later:
            n = (f'<span class="next"><span class="dir sans">Next &rarr;</span>'
                 f'{esc(nav_label(later))} (planned)</span>')
        else:
            n = '<span class="next"><span class="dir sans">Next &rarr;</span>End of the book</span>'
    mid = f'<a class="mid" href="{depth_to_root}index.html#toc"><span class="dir sans">Contents</span>Table of contents</a>'
    return f'<nav class="pager sans" aria-label="Chapter navigation">{p}{mid}{n}</nav>'


def source_kind(path: str) -> str:
    if (ROOT / path).is_dir():
        return "approved HTML source files"
    return "approved HTML source" if path.endswith(".html") else "Markdown source"


def chapter_refs_link(ch: dict) -> str:
    if not ch["has_references"]:
        return ""
    return f'<p class="refs-link"><a href="../{esc(ch["ref_html_path"])}">{esc(ch["ref_label"])}</a></p>\n'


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
<p class="chapter-kicker sans">{esc(ch['kicker'])}</p>
<h1>{esc(ch['title'])}</h1>
{body}
{chapter_refs_link(ch)}<div class="chapter-meta sans">
<p><a href="{esc(ch['blob_url'])}">View the {source_kind(ch['md_path'])} on GitHub</a> ({esc(ch['md_path'])})</p>
<p><a href="../{esc(book['pdf'])}">Download the current PDF</a> &middot; {book['edition_label']}</p>
</div>
</article>
{pager(book, ch)}
<div class="wrap">{site_footer(book, "../")}</div>
</body>
</html>
"""


def build_references(book: dict, ch: dict) -> str:
    body = render_references(ch, book, "web")
    canonical = book["site_url"] + ch["ref_html_path"]
    title = f"{ch['ref_title']} — {book['title']}"
    if ch.get("unnumbered"):
        desc = f"Suggested readings for the Introduction, {ch['title']}, in {book['full_title']}."
        back_nav = ch["kicker"]
    else:
        desc = f"References for Chapter {ch['number']}, {ch['title']}, in {book['full_title']}."
        back_nav = f"Chapter {ch['number']}"
    return head(book, title, "../", desc, canonical) + f"""<body>
<div class="topbar sans"><div class="wrap">
<a href="../{esc(ch['html_path'])}">&larr; {esc(back_nav)}</a>
<a href="../index.html">Contents</a>
<span class="book">{esc(book['title'])}</span>
<a href="../{esc(book['pdf'])}">Download PDF</a>
</div></div>
<article class="references">
<p class="chapter-kicker sans">{esc(ch['ref_kicker'])}</p>
<h1>{esc(ch['ref_title'])}</h1>
{body}
<div class="chapter-meta sans">
<p><a href="../{esc(ch['html_path'])}">{esc(ch['ref_back_label'])}</a></p>
<p><a href="../index.html">Contents</a> &middot; <a href="{esc(ch['ref_blob_url'])}">View the {source_kind(ch['ref_md_path'])} on GitHub</a> ({esc(ch['ref_md_path'])})</p>
<p><a href="../{esc(book['pdf'])}">Download the current PDF</a> &middot; {book['edition_label']}</p>
</div>
</article>
<div class="wrap">{site_footer(book, "../")}</div>
</body>
</html>
"""


def build_section_readings(book: dict, ch: dict, rd: dict) -> str:
    body = render_section_readings(ch, rd, book, "web")
    canonical = book["site_url"] + rd["html_path"]
    title = f"{rd['title']} — {book['title']}"
    desc = f"{rd['title']}, for Chapter {ch['number']}, {ch['title']}, in {book['full_title']}."
    back = f"../chapters/{rd['back_href']}"
    return head(book, title, "../", desc, canonical) + f"""<body>
<div class="topbar sans"><div class="wrap">
<a href="{esc(back)}">&larr; Chapter {ch['number']}</a>
<a href="../index.html">Contents</a>
<span class="book">{esc(book['title'])}</span>
<a href="../{esc(book['pdf'])}">Download PDF</a>
</div></div>
<article class="references">
<p class="chapter-kicker sans">{esc(rd.get('kicker') or 'Suggested readings')}</p>
<h1>{esc(rd['title'])}</h1>
{body}
<div class="chapter-meta sans">
<p><a href="{esc(back)}">{esc(rd['back_label'])}</a></p>
<p><a href="../index.html">Contents</a> &middot; <a href="{esc(rd['blob_url'])}">View the approved HTML source on GitHub</a> ({esc(rd['source'])})</p>
<p><a href="../{esc(book['pdf'])}">Download the current PDF</a> &middot; {book['edition_label']}</p>
</div>
</article>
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
def cover_art_css() -> str:
    """CSS for the full-page PDF cover: the stored image, unchanged, fitted to the page width, with
    the bands above and below filled by a gradient from the image's own top-edge colour to its
    bottom-edge colour (median of each edge row, so the page shows no contrasting margin)."""
    from PIL import Image
    im = Image.open(COVER_PATH).convert("RGB")
    w, h = im.size
    def edge(y: int) -> str:
        px = [im.getpixel((x, y)) for x in range(int(w * .1), int(w * .9))]
        med = [sorted(c[i] for c in px)[len(px) // 2] for i in range(3)]
        return "rgb(%d,%d,%d)" % tuple(med)
    page_w, page_h = 396.0, 612.0  # 5.5in x 8.5in in pt
    img_h = page_w * h / w
    band = (page_h - img_h) / 2
    return (f"@page coverart{{size:5.5in 8.5in;margin:0;background:linear-gradient({edge(0)} {band:.2f}pt,{edge(h-1)} {page_h-band:.2f}pt);"
            f"@top-center{{content:none}}@bottom-center{{content:none}}}}"
            f".cover-art-page{{page:coverart;page-break-after:always;margin:0;padding:{band:.2f}pt 0 0 0}}"
            f".cover-art-page img{{display:block;width:{page_w:.0f}pt;height:{img_h:.2f}pt;max-width:none;max-height:none;margin:0}}")


def build_pdf_html(book: dict) -> str:
    pubs = [c for c in book["chapters"] if c["published"]]
    toc = []
    for c in book["chapters"]:
        if c["published"]:
            if c.get("unnumbered"):
                toc.append(f'<li class="published front"><a class="name" href="#{c["anchor"]}">{esc(c["kicker"])}. {esc(c["title"])}</a></li>')
            else:
                toc.append(f'<li class="published"><span class="num">{esc(toc_num(c))}</span>'
                           f'<a class="name" href="#{c["anchor"]}">{esc(c["title"])}</a></li>')
            if c["has_references"]:
                toc.append(f'<li class="published sub"><a class="name" href="#{c["ref_anchor"]}">'
                           f'{esc(c["ref_toc_label"] or c["ref_title"])}</a></li>')
            for rd in c["readings"]:
                toc.append(f'<li class="published sub"><a class="name" href="#{rd["anchor"]}">'
                           f'{esc(rd.get("toc_label") or rd["title"])}</a></li>')
        else:
            toc.append(f'<li class="planned"><span class="num">{esc(toc_num(c))}</span>'
                       f'<span class="name">{esc(c["title"])} <span class="tag">&middot; planned</span></span></li>')
    secs = []
    for c in pubs:
        ref_line = ""
        if c["has_references"]:
            ref_line = (f'<p class="chapter-refs"><a href="#{c["ref_anchor"]}">'
                        f'{esc(c["ref_label"])}</a></p>\n')
        secs.append(f"""<section class="chapter" id="{c['anchor']}">
<header><p class="chapter-kicker">{esc(c['kicker'])}</p><h1>{esc(c['title'])}</h1></header>
{render_markdown(c, book, 'pdf')}
{ref_line}<p class="srcnote" style="font-size:8pt;color:#6f655b;margin-top:2em">Source: <a href="{esc(c['blob_url'])}">{esc(c['md_path'])}</a> &middot; Online: <a href="{esc(book['site_url'] + c['html_path'])}">{esc(c['html_path'])}</a></p>
</section>""")
        for rd in c["readings"]:
            secs.append(f"""<section class="references" id="{rd['anchor']}">
<header><p class="chapter-kicker">{esc(rd.get('kicker') or 'Suggested readings')}</p><h1>{esc(rd['title'])}</h1></header>
{render_section_readings(c, rd, book, 'pdf')}
<p class="srcnote" style="font-size:8pt;color:#6f655b;margin-top:2em">Source: <a href="{esc(rd['blob_url'])}">{esc(rd['source'])}</a> &middot; Online: <a href="{esc(book['site_url'] + rd['html_path'])}">{esc(rd['html_path'])}</a></p>
</section>""")
        if c["has_references"]:
            secs.append(f"""<section class="references" id="{c['ref_anchor']}">
<header><p class="chapter-kicker">{esc(c['ref_kicker'])}</p><h1>{esc(c['ref_title'])}</h1></header>
{render_references(c, book, 'pdf')}
<p class="srcnote" style="font-size:8pt;color:#6f655b;margin-top:2em">Source: <a href="{esc(c['ref_blob_url'])}">{esc(c['ref_md_path'])}</a> &middot; Online: <a href="{esc(book['site_url'] + c['ref_html_path'])}">{esc(c['ref_html_path'])}</a></p>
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
<style>{cover_art_css()}</style>
</head><body>
<section class="cover-art-page"><img src="{COVER_ABS}" alt="{esc(COVER_ALT)}"></section>
<section class="cover">
<p class="kicker">{esc(book['kind'])}</p>
<h1>{esc(book['title'])}</h1>
<p class="subtitle">{esc(book['subtitle'])}</p>
<p class="byline">{esc(book['author'])}</p>
<p class="edition">{book['edition_label']}</p>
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
<p class="legend">Tap a published title to jump to it.{"" if all(c["published"] for c in book["chapters"]) else " Planned sections are not yet written."}</p>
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
    REF_DIR.mkdir(exist_ok=True)
    keep_ch = set()
    keep_ref = set()
    for ch in book["chapters"]:
        if ch["published"]:
            (ROOT / ch["html_path"]).write_text(build_chapter(book, ch), encoding="utf-8")
            keep_ch.add(ch["html_path"])
            print("wrote", ch["html_path"])
            for rd in ch["readings"]:
                (ROOT / rd["html_path"]).write_text(build_section_readings(book, ch, rd), encoding="utf-8")
                keep_ref.add(rd["html_path"])
                print("wrote", rd["html_path"])
            if ch["has_references"]:
                (ROOT / ch["ref_html_path"]).write_text(build_references(book, ch), encoding="utf-8")
                keep_ref.add(ch["ref_html_path"])
                print("wrote", ch["ref_html_path"])
    for f in CH_DIR.glob("*.html"):
        if f"chapters/{f.name}" not in keep_ch:
            f.unlink()
            print("removed", f"chapters/{f.name}")
    for f in REF_DIR.glob("*.html"):
        if f.name.endswith(".master.html"):
            continue  # approved source files, never deleted
        if f"references/{f.name}" not in keep_ref:
            f.unlink()
            print("removed", f"references/{f.name}")
    (ROOT / "index.html").write_text(build_index(book), encoding="utf-8")
    (ROOT / "404.html").write_text(build_404(book), encoding="utf-8")
    print("wrote index.html, 404.html")
    if not args.no_pdf:
        summarize_pdf(build_pdf(book))
    print(f"edition: {book['edition_long']}")


if __name__ == "__main__":
    main()
