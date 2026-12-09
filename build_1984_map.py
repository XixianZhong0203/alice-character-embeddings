"""Build a standalone Nineteen Eighty-Four map using the general book scanner."""
import argparse
import re
from collections import Counter
from pathlib import Path

import numpy as np

from build_expanded_map import embedding, render_map, ROOT
from scan_characters import read_text, scan

TITLE = "Nineteen Eighty-Four"
# Reviewed from scanner hits and narrative descriptions. Narrow rules distinguish
# fictional people, aliases, and unspecified figures who share a common noun.
CAST = [
    ("Winston Smith", "Protagonist", "Main story", True, r"\bWinston Smith\b", {1}),
    ("Julia", "Winston’s Ally", "Main story", True, r"\bJulia was twenty-six years old\b", None),
    ("O’Brien", "Inner Party Member", "Main story", True, r"\bO['’]Brien\b", None),
    ("Big Brother", "Party Figurehead", "Party figure", True, r"\bBig Brother\b", None),
    ("Emmanuel Goldstein", "Party Enemy", "Opposition figure", True, r"\bGoldstein was (?:the renegade|hated and despised)\b", {1}),
    ("Mr Charrington", "Shopkeeper", "Main story", True, r"\b(?:Mr\.? )?Charrington\b", None),
    ("Tom Parsons", "Winston’s Neighbor", "Main story", True, r"\b(?:Tom Parsons|Parsons said|said Parsons)\b", None),
    ("Syme", "Newspeak Lexicographer", "Main story", True, r"\bSyme\b", None),
    ("Katharine", "Winston’s Wife", "Memory", True, r"\bKatharine was a tall\b", {6}),
    ("Winston’s Mother", "Family", "Memory", True, r"\b(?:his mother and his (?:young )?sister|Winston and his mother)\b", None),
    ("Winston’s Sister", "Family", "Memory", False, r"\b(?:his young sister|lives of his mother and his sister)\b", None),
    ("Winston’s Father", "Family", "Memory", False, r"\b(?:his father vaguely|Winston and his mother and father|his father had disappeared)\b", None),
    ("Mrs Parsons", "Tom Parsons’s Wife", "Main story", False, r"\bMrs\.? Parsons\b", None),
    ("Parsons’s Daughter", "Young Spy", "Main story", False, r"\b(?:little girl imitating her brother|It was my little daughter)\b", None),
    ("Parsons’s Son", "Young Spy", "Main story", False, r"\b(?:handsome, tough-looking boy|boy of nine)\b", {2}),
    ("Ampleforth", "Poet and Coworker", "Main story", True, r"\bAmpleforth\b", None),
    ("Martin", "O’Brien’s Servant", "Main story", False, r"\b(?<!St )Martin\b", {16}),
    ("Tillotson", "Records Department Coworker", "Main story", False, r"\bTillotson\b", None),
    ("Wilsher", "Ministry Coworker", "Main story", False, r"\bWilsher\b", None),
    ("Jones", "Former Party Leader", "Mentioned", False, r"\bJones\b", None),
    ("Aaronson", "Former Party Leader", "Mentioned", False, r"\bAaronson\b", None),
    ("Rutherford", "Former Party Leader", "Mentioned", False, r"\bRutherford\b", None),
    ("Comrade Withers", "Erased Party Member", "Mentioned", False, r"\b(?:Comrade )?Withers\b", None),
    ("Comrade Ogilvy", "Invented Party Hero", "Invented by Winston", False, r"\b(?:Comrade )?Ogilvy\b", None),
    ("Bumstead", "Chinless Prisoner", "Main story", False, r"\bBumstead\b", None),
    ("Skull-faced Prisoner", "Prisoner in the Ministry of Love", "Main story", False, r"\bskull-faced man\b", None),
    ("Singing Woman", "Prole Woman in the Courtyard", "Main story", True, r"\b(?:the woman singing|the woman had stopped singing)\b", {12}),
    ("Old Man in the Pub", "Winston’s Interviewee", "Main story", False, r"\bthe old man\b", {8}),
    ("Sandy-haired Woman", "Coworker at the Two Minutes Hate", "Main story", False, r"\bsandy-haired woman\b", {1}),
]


def source_label(chapters, index):
    if not index:
        return "Front matter"
    title = chapters[index - 1]
    if re.fullmatch(r"Chapter [IVX]+", title):
        return "Part Two · Chapter 9"
    part = 1 + sum(chapter == "Chapter 1" for chapter in chapters[1:index])
    return ("Part One", "Part Two", "Part Three")[min(part, 3) - 1] + " · " + title


def build_records(book, *, embed=embedding):
    scan_result = scan(book)
    chapters, blocks = read_text(book)
    patterns = [re.compile(item[4]) for item in CAST]
    candidates = {
        item["name"].replace("’", "'"): {example["text"] for example in item["examples"]}
        for item in scan_result["candidates"]
    }
    aliases = {"Winston Smith": ("Winston Smith", "Winston"),
               "Emmanuel Goldstein": ("Goldstein",), "Tom Parsons": ("Parsons",)}

    records, vectors, used = [], [], Counter()
    for (name, label, role, featured, _, sections), pattern in zip(CAST, patterns):
        matches = [block for block in blocks if block["chapter"]
                   and (sections is None or block["chapter"] in sections)
                   and pattern.search(block["text"])]
        if not matches:
            raise ValueError(f"No source paragraph found for {name}")
        scanner_examples = set().union(*(candidates.get(alias, set()) for alias in
                                         aliases.get(name, (name.replace("’", "'"),))))
        # Prefer quote-sized, focused excerpts and avoid giving different
        # people the same embedding just because they appear together.
        def rank(block):
            text = block["text"]
            other_names = sum(bool(p.search(text)) for p in patterns if p is not pattern)
            return (not used[text], 85 <= len(text) <= 550, -other_names,
                    text in scanner_examples, len(pattern.findall(text)), -abs(len(text) - 230))

        chosen = max(matches, key=rank)
        text = chosen["text"]
        used[text] += 1
        records.append({
            "id": len(records), "book": "nineteen-eighty-four",
            "name": name, "label": f"{name} ({label})", "role": role, "featured": featured,
            "evidence": [{"chapter": chosen["chapter"], "location": source_label(chapters, chosen["chapter"]), "text": text}],
        })
        print(name, flush=True)
        vectors.append(embed(chosen))

    print(f"Scanned {len(candidates)} candidates and retained {len(records)} reviewed entries", flush=True)
    return records, np.asarray(vectors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("book", type=Path)
    args = parser.parse_args()
    records, vectors = build_records(args.book)
    render_map(records, vectors, {"nineteen-eighty-four": TITLE},
               "Nineteen Eighty-Four", "Explore George Orwell’s characters in a shared 3D map.",
               ROOT / "1984_3d.html")


if __name__ == "__main__":
    main()
