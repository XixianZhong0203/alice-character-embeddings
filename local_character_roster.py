"""Build evidence-backed English character candidates on-device."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from scan_characters import ROOT, SPEAKER, SPEAKER_BEFORE, STOP, read_epub, read_text

TITLE = r"(?:Mr|Mrs|Ms|Miss|Dr|Captain|Colonel|Professor|Sir|Lady|Lord|Comrade)"
NAME = r"[A-Z](?:['’][A-Z])?[a-z]+(?:[-–][A-Za-z]+)*"
TITLED = re.compile(rf"\b{TITLE}\.? {NAME}(?: {NAME})?\b")
EPITHET = re.compile(rf"\b{NAME} (?:Brother|Sister|Father|Mother|Queen|King|Knight|Rabbit)\b")
SPOKEN_ROLE = re.compile(
    r"""\b(?:said|asked|replied|whispered|shouted|muttered) """
    r"""((?:the|an?|his|her) (?:[a-z]+[- ]){0,3}"""
    r"""(?:woman|man|girl|boy|mother|father|sister|brother|guard|prisoner|"""
    r"""shopkeeper|waiter|cook|driver|messenger|soldier|doctor|teacher|king|queen))\b"""
)
NONCHARACTER = re.compile(
    r"\b(?:Ministry|Department|Party|Police|Project Gutenberg|Chapter|Street|"
    r"Square|Mansions|Press|League|Hotel|Church|Café|Cafe|Gin|Coffee)\b"
)
PERSON_FORM = re.compile(rf"{NAME}(?: {NAME}){{0,3}}")
HONORIFIC = re.compile(rf"^{TITLE}\.? ")


def key(name):
    return " ".join(name.replace("’", "'").replace(".", "").casefold().split())


def on_device_tags(blocks):
    swiftc = shutil.which("swiftc")
    if not swiftc:
        return [], False
    try:
        with TemporaryDirectory(prefix="book-person-tags-") as folder:
            binary = Path(folder) / "tag-people"
            subprocess.run([swiftc, "-module-cache-path", str(Path(folder) / "modules"),
                            str(ROOT / "tag_people.swift"), "-o", str(binary)],
                           capture_output=True, check=True, timeout=60)
            result = subprocess.run([str(binary)], input=json.dumps([b["text"] for b in blocks]),
                                    capture_output=True, text=True, check=True, timeout=120)
            return json.loads(result.stdout), True
    except (OSError, subprocess.SubprocessError, ValueError):
        return [], False


def build_local_roster(path):
    chapters, blocks = read_text(path) if path.suffix.lower() in {".txt", ".md"} else read_epub(path)
    tagged, used_tagger = on_device_tags(blocks)
    sightings = defaultdict(dict)
    spellings = defaultdict(Counter)
    signals = defaultdict(set)

    def add(name, index, signal):
        name = name.strip()
        block = blocks[index - 1]
        if not name or name in STOP or NONCHARACTER.search(name):
            return
        if key(name) not in key(block["text"]):
            return
        ident = key(name)
        spellings[ident][name] += 1
        signals[ident].add(signal)
        sightings[ident][index] = {**block, "block": index, "quote": name}

    first_chapter = next((i for i, block in enumerate(blocks, 1) if block["chapter"]), 1)
    for index, block in enumerate(blocks, 1):
        if index < first_chapter:
            continue
        text = block["text"]
        for pattern, signal in [(SPEAKER, "speech"), (SPEAKER_BEFORE, "speech"),
                                (SPOKEN_ROLE, "description"), (TITLED, "title"), (EPITHET, "epithet")]:
            for match in pattern.finditer(text):
                add(match.group(1) if match.lastindex else match.group(), index, signal)
    for row in tagged:
        name, index = row["name"], row["block"]
        if index >= first_chapter and PERSON_FORM.fullmatch(name):
            add(name, index, "person_tag")

    # Keep recurrent person tags and one-off names when speech or a title gives context.
    retained = {ident for ident, hits in sightings.items()
                if signals[ident] - {"person_tag"} or len(hits) >= 2}
    canonical = {ident: spellings[ident].most_common(1)[0][0] for ident in retained}
    destinations = defaultdict(set)
    for ident, name in canonical.items():
        if signals[ident] == {"description"}:
            continue
        bare = HONORIFIC.sub("", name)
        parts = bare.split()
        if bare != name:
            destinations[key(bare)].add(ident)
        if len(parts) == 2 and "epithet" not in signals[ident]:
            destinations[key(parts[0])].add(ident)
            destinations[key(parts[-1])].add(ident)
    merged = defaultdict(list)
    for ident in sorted(retained):
        alternatives = destinations.get(ident, set())
        destination = next(iter(alternatives)) if len(alternatives) == 1 else ident
        # A full form must remain the target rather than being merged backwards.
        if len(canonical[ident].split()) != 1:
            destination = ident
        merged[destination].append(ident)

    characters = []
    for ident, aliases in merged.items():
        occurrences = {index: evidence for alias in aliases for index, evidence in sightings[alias].items()}
        ordered = sorted(occurrences.values(), key=lambda item: (not 55 <= len(item["text"]) <= 500, item["block"]))
        descriptor = all(signals[alias] == {"description"} for alias in aliases)
        characters.append({
            "name": canonical[ident], "aliases": [canonical[alias] for alias in aliases if alias != ident],
            "role": "Speaking role" if descriptor else "Character candidate",
            "kind": "Descriptive role" if descriptor else "Named candidate",
            "featured": len(occurrences) >= 8 and not descriptor,
            "matched_blocks": len(occurrences), "evidence": ordered[:3],
        })
    characters.sort(key=lambda row: (-row["matched_blocks"], row["name"].casefold()))
    return {"book": str(path), "method": "on-device tagging and rules" if used_tagger else "local rules",
            "chapters": chapters, "candidate_count": len(sightings), "characters": characters}
