"""Publish stable, single-page links for the RipFin One setup manual."""

from collections import defaultdict
from pathlib import Path
import re
import unicodedata

import pymupdf


MANUAL_NAME = "RipFin-One-Setup-Manual.pdf"
SECTIONS = (
    ("Start here", (
        ("setup-order", "Features and setup order"),
    )),
    ("Identify connectors", (
        ("driver-pinouts", "Connector pinouts"),
        ("encoder-pinout", "HT-06A encoder pinout"),
    )),
    ("Assemble the motor and encoder", (
        ("shaft-magnet", "Glue the motor shaft magnet"),
        ("encoder-mounting", "Mount the encoder and cover"),
    )),
    ("Wire the system", (
        ("dc-and-windings", "DC input and motor windings"),
        ("encoder-cable", "Build the HT-06A harness"),
        ("step-dir-enable", "Connect STEP, DIR and EN"),
    )),
    ("Flash and bring up the board", (
        ("flash-the-bridge", "Flash the RP2350-Zero"),
        ("first-power", "Connect in TMCL-IDE"),
        ("bootstrap", "Bootstrap a blank TMC9660"),
    )),
    ("Verify feedback and motion", (
        ("encoder-check", "Verify encoder feedback"),
        ("motor-tuning", "Tune the TMC9660"),
        ("printer-motion", "Verify printer-controlled motion"),
    )),
    ("Add tuning to the printer", (
        ("mainsail-install", "Install the Mainsail add-on"),
        ("printer-config", "Add RipFin One to printer.cfg"),
        ("setup-record", "Printer setup record and sources"),
    )),
    ("Troubleshoot or service", (
        ("troubleshooting", "Troubleshoot by symptom"),
        ("service-pins", "Driver underside and service pins"),
    )),
)


def normalize(title):
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", title).casefold())
    if words and words[0].isdecimal():
        words = words[1:]
    return " ".join(words)


def locate_topics(document):
    topics = {slug: title for _, entries in SECTIONS for slug, title in entries}
    wanted = {normalize(title) for title in topics.values()}
    bookmarks = defaultdict(set)
    headings = defaultdict(set)
    for _, title, page_number in document.get_toc():
        if 1 <= page_number <= len(document):
            bookmarks[normalize(title)].add(page_number)

    # Headings also support PDF exports that omit the bookmarks.
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    for page in document:
        for block in page.get_text("dict", flags=flags)["blocks"]:
            for line in block.get("lines", ()):
                spans = line["spans"]
                if line["bbox"][1] > page.rect.height / 3 or max(s["size"] for s in spans) < 14:
                    continue
                title = normalize(" ".join(s["text"] for s in spans))
                if title in wanted:
                    headings[title].add(page.number + 1)

    pages = {}
    problems = []
    for slug, title in topics.items():
        key = normalize(title)
        candidates = headings[key] or bookmarks[key]
        if len(candidates) > 1:
            candidates = candidates.intersection(bookmarks[key]) or candidates
        if len(candidates) == 1:
            pages[slug] = candidates.pop()
        elif candidates:
            problems.append(f"{title} appears on pages {', '.join(map(str, sorted(candidates)))}")
        else:
            problems.append(f"{title} was not found")
    if problems:
        raise ValueError("Could not sync the manual topics:\n" + "\n".join(problems))
    return pages


def manual_index(page_count, pages):
    lines = [
        "# RipFin One setup manual",
        "",
        f"[Download the full {page_count}-page manual]({MANUAL_NAME})"
        " \u00b7 [First setup checklist](../../README.md#first-setup)",
        "",
        "Each link below opens one page from the manual.",
        "",
        "To publish a revision, replace the full PDF at this path on GitHub's main branch. "
        "The **Sync setup manual** workflow rebuilds these pages and the index using the PDF's section headings or bookmarks.",
        "",
        "| Stage | Manual pages |",
        "| --- | --- |",
    ]
    for stage, topics in SECTIONS:
        links = " \u00b7 ".join(f"[{pages[slug]} \u00b7 {title}](pages/{slug}.pdf)" for slug, title in topics)
        lines.append(f"| {stage} | {links} |")
    return "\n".join(lines) + "\n"


def sync_manual(folder):
    outputs = {}
    with pymupdf.open(folder / MANUAL_NAME) as document:
        pages = locate_topics(document)
        for slug, page_number in pages.items():
            index = page_number - 1
            with pymupdf.open() as excerpt:
                excerpt.insert_pdf(document, from_page=index, to_page=index)
                excerpt.set_metadata({
                    "title": f"RipFin One setup manual - page {page_number}",
                    "author": "Fishy Fabs PNW",
                })
                outputs[folder / "pages" / f"{slug}.pdf"] = excerpt.tobytes(
                    garbage=4, deflate=True, use_objstms=1, no_new_id=True
                )
        # Keep previously shared numbered URLs usable after converting the docs to topic URLs.
        for previous in folder.glob("page-[0-9][0-9]-*.pdf"):
            slug = previous.stem.split("-", 2)[2]
            if slug in pages:
                outputs[previous] = outputs[folder / "pages" / f"{slug}.pdf"]
        outputs[folder / "README.md"] = manual_index(len(document), pages).encode("utf-8")

    # Prepare every page before writing anything, so missing topics leave the existing links usable.
    (folder / "pages").mkdir(exist_ok=True)
    for target, data in outputs.items():
        if not target.is_file() or target.read_bytes() != data:
            target.write_bytes(data)
    return pages


if __name__ == "__main__":
    try:
        generated = sync_manual(Path(__file__).resolve().parents[1] / "docs" / "manual")
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print(f"Synced {len(generated)} RipFin One manual pages.")
