# The Energy of Life: Bioenergetics, Health, and Healing

A living monograph by Javed Alam.

- **Read online:** https://jalam1001.github.io/the-energy-of-life/
- **Download the PDF:** https://jalam1001.github.io/the-energy-of-life/the-energy-of-life.pdf
- **Repository:** https://github.com/Jalam1001/the-energy-of-life

*The Energy of Life* explores how the human body produces, distributes, and uses energy, and how that capacity relates to health and chronic disease. It moves from physics and mitochondrial biology to traditional healing, modern therapies, and practical questions about food, exercise, sleep, light, and stress. The question running through the book is how well the body meets changing demands and recovers afterward.

## How the repository is organized

| Path | What it is |
| --- | --- |
| `book.json` | Book metadata, edition date, and the table-of-contents manifest (each chapter is `published` or `planned`). |
| `manuscript/NN-slug.md` | **Source of truth.** One Markdown file per chapter. Edit these. |
| `references/NN-slug.md` | Optional references for a chapter (same stem as the manuscript file). The build writes `references/NN-slug.html` beside it. |
| `figures/` | Images used by the manuscript (reference as `../figures/name.png`). |
| `scripts/build.py` | The single build script. |
| `assets/style.css`, `assets/print.css` | Web and PDF typography. |
| `index.html`, `chapters/*.html`, `references/*.html`, `the-energy-of-life.pdf` | **Generated** by the build script and committed, so GitHub Pages can serve them as-is. Don't edit by hand. |

Published pages have stable URLs: `chapters/NN-slug.html`. The site is served by GitHub Pages from the `main` branch root (`.nojekyll` is present).

## Rebuilding

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
.venv/bin/python scripts/build.py            # rebuild index, chapter pages, and PDF
.venv/bin/python scripts/build.py --today    # same, but set the edition date to today first
.venv/bin/python scripts/build.py --no-pdf   # HTML only (quick preview)
```

The PDF (5.5 × 8.5 in pages, 11.5 pt serif) is built with [WeasyPrint](https://weasyprint.org/) from the same Markdown files. It has a title page with the edition date, a clickable table of contents, bookmarks, page numbers, and live links.

## Publishing or revising a page

1. Add or edit `manuscript/NN-slug.md`. Start the file with `# Chapter title` (it must match `book.json`).
2. To add references for a chapter, create `references/NN-slug.md` (the stem must match the manuscript file). Numbered lists that continue across headings keep their numbers (3, 4, …) in the HTML and PDF.
3. In `book.json`, set the chapter's `status` to `published` (and bump `edition_date`, or use `--today`).
4. Run the build script, then `git add -A && git commit -m "Publish chapter N: Title" && git push`. The chapter page will link to its references with the label “References for this chapter.”

Markdown support: headings, paragraphs, blockquotes, lists, tables, links, images (`![Alt](../figures/x.png "Caption")` becomes a captioned figure), footnotes (`[^1]`) for references, and links between chapters (`[see Chapter 2](02-mitochondria-biochemistry-to-quantum-physics.md)`).

## Chapters supplied as approved HTML masters

A chapter (and its references page) can instead come from an approved HTML file, stored unmodified in the repo as `manuscript/NN-slug.master.html` and `references/NN-slug.master.html`. In `book.json` set, for example:

```json
{"number": 2, "title": "…", "slug": "…", "status": "published",
 "source": "manuscript/NN-slug.master.html",
 "references": {"source": "references/NN-slug.master.html", "label": "Suggested Readings for Chapter 2"}}
```

The build uses the content inside the master's `<article>` or `<main>` verbatim (dropping only the page chrome and the leading `<h1>`, which the site template re-renders), so the master is the source of truth for that page. Display equations marked `<p class="equation">` scroll sideways on narrow screens instead of wrapping. `references.label` is the link text shown at the bottom of the chapter (default: “References for this chapter.”). A readings page can use its own output name rather than the chapter slug: set `references.html` (for example `references/01-energy-suggested-readings.html`; Chapter 1 does this). Optional `references.kicker`, `references.back_label` and `references.toc_label` set the page's small heading, its “return” link text and its PDF contents entry. `python3 scripts/verify_masters.py` checks that every published page matches its master block for block.
