"""Audited source excerpts for the three characters in the sampling comparison."""
from io import BytesIO
import subprocess

from scan_characters import read_epub, read_text

# An exact anchor identifies the source paragraph uniquely. Optional boundaries
# narrow a long passage to the continuous excerpt that actually concerns the role.
SELECTION = {
    ("wonderland", "Queen of Hearts"): [
        (8, "the Queen said severely “Who is this?”", None, None),
        (8, "The Queen turned crimson with fury", None, None),
        (9, "The other guests had taken advantage of the Queen’s absence", None, None),
        (12, "Sentence first—verdict afterwards.", None, None),
    ],
    ("looking_glass", "Red Queen"): [
        (2, "Look up, speak nicely", None, None),
        (2, "it takes all the running you can do", None, None),
        (9, "Speak when you’re spoken to!", None, None),
        (9, "Always speak the truth—think before you speak", None, None),
    ],
    ("nineteen-eighty-four", "Big Brother"): [
        (1, "BIG BROTHER IS WATCHING YOU, the caption beneath it ran",
         "It was one of those pictures", "the caption beneath it ran."),
        (1, "hostile figure melted into the face of Big Brother",
         "But in the same moment", "almost filled up the screen."),
        (20, "At the apex of the pyramid comes Big Brother",
         "At the apex of the pyramid comes Big Brother", "from his leadership and inspiration."),
        (4, "The reporting of Big Brother's Order for the Day", None, None),
    ],
}


def excerpts(root, novel):
    original = subprocess.check_output(["git", "show", "HEAD:data/alice.epub"], cwd=root)
    sources = {
        "wonderland": read_epub(BytesIO(original), alice_audit=True)[1],
        "looking_glass": read_epub(root / "data/looking_glass.epub")[1],
        "nineteen-eighty-four": read_text(novel)[1],
    }
    result = {}
    for identity, selections in SELECTION.items():
        book, name = identity
        found = []
        for chapter, anchor, first, last in selections:
            hits = [row for row in sources[book] if row["chapter"] == chapter and anchor in row["text"]]
            if len(hits) != 1:
                raise ValueError(f"Expected one match for {name}, chapter {chapter}: {anchor}")
            row = hits[0]
            text = row["text"]
            if first:
                start = text.casefold().index(first.casefold())
                end = text.index(last, start) + len(last)
                text = text[start:end]
            evidence = {**row, "text": text}
            if book == "nineteen-eighty-four":
                evidence["location"] = ("Part Two · Chapter 9 · Goldstein’s book"
                                        if chapter == 20 else f"Part One · Chapter {chapter}")
            found.append(evidence)
        result[identity] = found
    return result
