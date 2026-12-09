"""Extract character candidates from EPUB or UTF-8 text, or audit the Alice map."""
import argparse
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import posixpath
import re
import subprocess
from urllib.parse import unquote
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent
ALICE_CHAPTER = re.compile(r"^CHAPTER\s+[IVXLCDM]+\.", re.I)
CHAPTER = re.compile(r"^chapter\s+(?:\d+|[ivxlcdm]+|[a-z]+)\b", re.I)
BLOCK_TAGS = {"p", "pre", "li", "blockquote"}
SKIP_TAGS = {"nav", "script", "style"}

NAME = r"[A-Z](?:['’][A-Z])?[a-z]+(?:[-–][A-Za-z]+)*"
CAPITALIZED = re.compile(rf"\b{NAME}(?: (?:of |and |the )?{NAME}){{0,3}}\b")
SPEAKER = re.compile(rf"\b(?:said|cried|asked|replied|shouted|whispered|muttered) (?:the |a |an )?({NAME}(?: (?:of |and |the )?{NAME}){{0,3}})\b")
SPEAKER_BEFORE = re.compile(rf"\b({NAME}(?: {NAME}){{0,3}}) (?:said|cried|asked|replied|shouted|whispered|muttered)\b")
STOP = set("A An The I He She It We They You And But If Then Now Oh Well Yes No What How So Why When Where This That There Here In At For Of As Alice’s".split())

# Each entry requires textual evidence. Embedded stories and passing references
# are labeled separately from characters who act in the main narrative.
GAPS = {
    "wonderland": [
        ("Dinah", "提及", 0, r"\bDinah\b"),
        ("Alice’s sister", "正文", 0, r"\bher sister\b"),
        ("Pat", "正文", 4, r"\bPat\b"),
        ("Mary Ann", "提及", 4, r"\bMary Ann\b"),
        ("Pigeon", "正文", 5, r"\bPigeon\b"),
        ("Seven of Hearts", "正文", 8, r"\bSeven\b"),
        ("Five of Hearts", "正文", 8, r"\bFive\b"),
        ("Two of Hearts", "正文", 8, r"\bTwo\b"),
        ("Old Crab", "正文", 3, r"\bold Crab\b"),
        ("Crab’s daughter", "正文", 3, r"\bher daughter\b"),
        ("Fury", "诗中", 3, r"\bFury said to a mouse\b"),
        ("Father William", "诗中", 5, r"\bFather William\b"),
    ],
    "looking_glass": [
        ("Snowdrop", "正文", 12, r"\bSnowdrop, my pet"),
        ("Man in White Paper", "正文", 3, r"\bgentleman dressed in white paper\b"),
        ("Mutton", "正文", 9, r"\bMutton[—–-]Alice\b"),
        ("Waiters", "正文群体", 9, r"\bthe waiters set\b"),
        ("Jabberwock", "诗中", 1, r"\bJabberwock, with eyes of flame\b"),
        ("Jubjub Bird", "诗中提及", 1, r"\bJubjub bird\b"),
        ("Bandersnatch", "诗中提及", 1, r"\bBandersnatch\b"),
        ("Jabberwock’s slayer", "诗中", 1, r"\bHe took his vorpal sword\b"),
        ("Jabberwock’s slayer’s parent", "诗中", 1, r"\bBeware the Jabberwock, my son"),
        ("Oysters", "诗中群体", 4, r"\bOysters, come and walk"),
        ("Eldest Oyster", "诗中", 4, r"\beldest Oyster\b"),
        ("Aged Man", "诗中", 8, r"\bI saw an aged aged man\b"),
        ("Crow", "正文", 4, r"\bmonstrous crow\b"),
        ("Engine-driver", "提及", 3, r"\bengine-driver\b"),
    ],
}


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def words(element):
    # br elements mark verse lines. Their tails remain in the source order.
    parts = [element.text or ""]
    for child in element:
        parts.append(" " if tag(child) == "br" else words(child))
        parts.append(child.tail or "")
    return re.sub(r"\s+", " ", "".join(parts))


def read_epub(source, alice_audit=False):
    chapters = []
    blocks = []
    with zipfile.ZipFile(source) as epub:
        container = ET.fromstring(epub.read("META-INF/container.xml"))
        opf = next(el.attrib["full-path"] for el in container.iter() if tag(el) == "rootfile")
        package = ET.fromstring(epub.read(opf))
        manifest = {el.get("id"): el.get("href") for el in package.iter() if tag(el) == "item"}
        for ref in (el for el in package.iter() if tag(el) == "itemref"):
            path = posixpath.normpath(posixpath.join(posixpath.dirname(opf), unquote(manifest[ref.get("idref")])))
            if path not in epub.namelist():
                continue
            doc = ET.fromstring(epub.read(path))
            body = next((el for el in doc.iter() if tag(el) == "body"), doc)
            chapter = None
            for el in content_elements(body):
                kind = tag(el)
                if kind in {"h1", "h2", "h3", "h4"}:
                    title = words(el).strip()
                    if (ALICE_CHAPTER if alice_audit else CHAPTER).match(title):
                        chapters.append(title)
                        chapter = len(chapters)
                    elif "GUTENBERG" in title.upper():
                        chapter = None
                elif kind in BLOCK_TAGS and (chapter is not None or not alice_audit):
                    content = words(el).strip()
                    if content and not any(tag(child) in BLOCK_TAGS for child in el.iter() if child is not el):
                        blocks.append({"chapter": chapter, "source": path, "text": content})
    return chapters, blocks


def content_elements(element):
    if tag(element) not in SKIP_TAGS:
        yield element
        for child in element:
            yield from content_elements(child)


def read_text(source):
    chapters, blocks = [], []
    chapter = None
    text = source.read_text(encoding="utf-8-sig")
    for paragraph in re.split(r"\n[ \t]*\n+", text):
        lines = paragraph.strip().splitlines()
        if lines and CHAPTER.match(lines[0].lstrip("# ")):
            chapters.append(lines.pop(0).lstrip("# "))
            chapter = len(chapters)
        text = " ".join(" ".join(lines).split())
        if text:
            blocks.append({"chapter": chapter, "source": source.name, "text": text})
    return chapters, blocks


def scan(source, book=None, plotted=()):
    if isinstance(source, Path) and source.suffix.lower() in {".txt", ".md"}:
        chapters, blocks = read_text(source)
    else:
        chapters, blocks = read_epub(source, alice_audit=book is not None)
    if not blocks:
        raise ValueError("No readable text blocks were found")
    if book is not None:
        expected_opening = {"wonderland": "Rabbit-Hole", "looking_glass": "Looking-Glass House"}[book]
        if len(chapters) != 12 or expected_opening.casefold() not in chapters[0].casefold():
            raise ValueError(f"{book}: expected the original 12-chapter edition")
    candidates = defaultdict(list)
    for block in blocks:
        sentence = block["text"]
        names = {m.group(1) for m in SPEAKER.finditer(sentence)}
        if book is None:
            names.update(m.group(1) for m in SPEAKER_BEFORE.finditer(sentence))
        for match in CAPITALIZED.finditer(sentence):
            name = match.group()
            start = sentence[:match.start()].rstrip(' “"‘\'')
            if " " in name or (start and start[-1] not in ".!?"):
                names.add(name)
        for name in sorted(names - STOP):
            candidates[name].append(block)
    gaps = []
    for name, role, chapter, pattern in GAPS.get(book, []):
        evidence = next((b for b in blocks if (not chapter or b["chapter"] == chapter) and re.search(pattern, b["text"], re.I)), None)
        gaps.append({"name": name, "role": role, "evidence": evidence, "in_plot": name in plotted})
    return {
        "chapters": chapters, "blocks": len(blocks), "plotted": sorted(plotted),
        "reviewed_entries": gaps,
        "candidates": [
            {"name": name, "blocks": len(hits), "in_plot": name in plotted, "examples": hits[:3]}
            for name, hits in sorted(candidates.items(), key=lambda item: (-len(item[1]), item[0]))
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("books", nargs="*", type=Path, help="EPUB, UTF-8 TXT or Markdown books to scan")
    parser.add_argument("--wonderland", type=Path, help="Override the original Wonderland EPUB stored in Git")
    parser.add_argument("--looking-glass", type=Path, default=ROOT / "data/looking_glass.epub")
    parser.add_argument("--auto", action="store_true", help="Automatically assemble a local character roster without credentials")
    parser.add_argument("-o", "--output", type=Path, help="Write the JSON report to this file")
    args = parser.parse_args()
    if args.auto and not args.books:
        parser.error("--auto requires at least one book file")
    if args.auto:
        from local_character_roster import build_local_roster
    if args.books:
        report = []
        for source in args.books:
            if source.suffix.lower() not in {".epub", ".txt", ".md"}:
                parser.error(f"unsupported file type: {source.name}")
            try:
                if args.auto:
                    report.append(build_local_roster(source))
                else:
                    report.append({"file": str(source), **scan(source)})
            except (OSError, ValueError, RuntimeError, KeyError, ET.ParseError, zipfile.BadZipFile) as exc:
                parser.exit(1, f"{source}: {exc}\n")
        result = json.dumps({"books": report}, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(result, encoding="utf-8")
            for book in report:
                if args.auto:
                    print(f"{book['book']}: {len(book['characters'])} characters")
                else:
                    print(f"{book['file']}: {len(book['candidates'])} candidates")
        else:
            print(result, end="")
        return
    # The working data/alice.epub was overwritten with the sequel in an earlier run.
    original = args.wonderland or BytesIO(subprocess.run(
        ["git", "show", "HEAD:data/alice.epub"], cwd=ROOT, check=True, stdout=subprocess.PIPE,
    ).stdout)
    data = ROOT / "data"
    plotted = json.loads((data / "looking_glass_audit.json").read_text())["roster"]
    first = json.loads((data / "character_vectors.json").read_text())
    report = {
        "wonderland": scan(original, "wonderland", {c["name"] for c in first}),
        "looking_glass": scan(args.looking_glass, "looking_glass", set(plotted)),
    }
    output = args.output or ROOT / "data/character_scan.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for key, book in report.items():
        missing = [x["name"] for x in book["reviewed_entries"] if x["evidence"] and not x["in_plot"]]
        unresolved = [x["name"] for x in book["reviewed_entries"] if not x["evidence"]]
        print(key, len(book["chapters"]), "chapters", book["blocks"], "blocks")
        print("Evidence-backed gaps:", ", ".join(missing))
        if unresolved:
            print("Unresolved:", ", ".join(unresolved))


if __name__ == "__main__":
    main()
