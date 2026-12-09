"""Generate the English two-book map from cached embeddings and reviewed additions."""
import json
import subprocess
from functools import lru_cache

import numpy as np
from plotly.offline import get_plotlyjs
from scipy.spatial.distance import cdist
from sklearn.decomposition import PCA
from umap import UMAP

from pipeline import ROOT, DATA, MODEL, cache_path, key_from, request, save, load

BOOKS = {
    "wonderland": "Alice’s Adventures in Wonderland",
    "looking_glass": "Through the Looking-Glass",
}
# The initial view highlights central characters and cross-book parallels.
FEATURED = {
    "wonderland": {
        "Alice", "White Rabbit", "Cheshire Cat", "Caterpillar", "Hatter",
        "March Hare", "Queen of Hearts", "Dinah",
    },
    "looking_glass": {
        "Alice", "Red Queen", "White Queen", "Red King", "White Knight",
        "Humpty Dumpty", "Tweedledum", "Tweedledee", "Hatta", "Haigha",
        "Dinah", "Kitty", "Snowdrop",
    },
}
ROLES = {
    "正文": "Main story", "正文群体": "Group in the main story",
    "提及": "Mentioned", "诗中": "Verse character",
    "诗中提及": "Mentioned in verse", "诗中群体": "Group in verse",
}
DESCRIPTIONS = {
    "Snowdrop": "White Kitten", "Kitty": "Black Kitten", "Dinah": "Alice’s Cat",
    "Cook": "Duchess’s Cook", "Hatter": "Tea Party Guest", "Haigha": "White King’s Messenger",
    "Hatta": "White King’s Messenger", "Pat": "White Rabbit’s Servant",
    "Mary Ann": "White Rabbit’s Housemaid", "Mutton": "Talking Leg of Mutton",
    "Lily": "White Pawn", "Horse": "Train Passenger", "Guard": "Train Guard",
    "Man in White Paper": "Train Passenger", "Crow": "Monstrous Crow",
    "Fury": "Mouse’s Tale", "Father William": "Poem Character",
    "Aged Man": "White Knight’s Song", "Waiters": "Banquet Staff",
    "Jubjub Bird": "Mentioned in Jabberwocky", "Bandersnatch": "Mentioned in Jabberwocky",
    "Jabberwock": "Jabberwocky Creature", "Oysters": "Group in the Walrus Poem",
    "Eldest Oyster": "Walrus Poem", "Engine-driver": "Mentioned by the Train Guard",
}


@lru_cache(maxsize=1)
def api_key():
    return key_from(ROOT.parent / "api.env")


def embedding(evidence, *, cached_only=False):
    text = evidence["text"]
    path = cache_path(text)
    if not path.exists():
        if cached_only:
            raise ValueError(f"Missing cached character embedding for chapter {evidence['chapter']}")
        response = request(api_key(), MODEL + ":embedContent", {
            "model": MODEL, "content": {"parts": [{"text": text}]},
            "taskType": "SEMANTIC_SIMILARITY",
        })
        save(path, {"model": MODEL, "taskType": "SEMANTIC_SIMILARITY",
                    "response": response})
    vector = np.asarray(load(path)["response"]["embedding"]["values"], dtype=float)
    if vector.shape != (3072,) or not np.isfinite(vector).all() or not np.linalg.norm(vector):
        raise ValueError(f"Invalid embedding for chapter {evidence['chapter']}")
    return vector / np.linalg.norm(vector)


def build_records(*, embed=embedding):
    scan = load(DATA / "character_scan.json")
    original = json.loads(subprocess.run(
        ["git", "show", "HEAD:data/selection.json"], cwd=ROOT,
        check=True, capture_output=True, text=True,
    ).stdout)
    passages = {row["id"]: row for row in original["passages"]}
    records, vectors = [], []

    def add(book, name, role, evidence, vector=None):
        if not evidence:
            raise ValueError(f"Missing source evidence for {name}")
        description = DESCRIPTIONS.get(name)
        records.append({
            "id": len(records), "book": book, "name": name,
            "label": f"{name} ({description})" if description else name,
            "role": role, "featured": name in FEATURED[book],
            "evidence": [{k: row[k] for k in ("chapter", "text")} for row in evidence],
        })
        vectors.append(embed(evidence[0]) if vector is None else vector)
        print(f"{book}: {name}", flush=True)

    for old in load(DATA / "character_vectors.json"):
        add("wonderland", old["name"], "Main story",
            [passages[pid] for pid in old["passage_ids"]], old["vector"])
    for name, row in load(DATA / "looking_glass_audit.json")["selected"].items():
        add("looking_glass", name, "Main story", [row])
    for book in BOOKS:
        for entry in scan[book]["reviewed_entries"]:
            if not entry["in_plot"]:
                add(book, entry["name"], ROLES[entry["role"]], [entry["evidence"]])
    return records, np.asarray(vectors)


def nearest(points, metric):
    distances = cdist(points, points, metric=metric)
    np.fill_diagonal(distances, np.inf)
    return distances.argsort(axis=1, kind="stable")[:, :3]


def fit_layouts(vectors):
    return {
        "PCA": PCA(n_components=3, svd_solver="full").fit_transform(vectors),
        "UMAP": UMAP(n_components=3, n_neighbors=8, min_dist=0.2, metric="cosine",
                     random_state=42, n_jobs=1, compatibility_layout=True).fit_transform(vectors),
    }


def render_map(records, vectors, books, title, subtitle, target, *, layouts=None):
    if layouts is None:
        layouts = fit_layouts(vectors)
    high = nearest(vectors, "cosine")
    scores = {
        name: float(np.mean([len(set(a) & set(b)) / 3
                            for a, b in zip(high, nearest(points, "euclidean"))]))
        for name, points in layouts.items()
    }
    method = max(scores, key=scores.get)
    payload = {
        "books": books, "records": records,
        "layouts": {name: points.tolist() for name, points in layouts.items()},
        "scores": scores, "defaultMethod": method,
    }
    template = (ROOT / "character_map.template.html").read_text()
    from html import escape
    template = template.replace("{{TITLE}}", escape(title)).replace("{{SUBTITLE}}", escape(subtitle))
    page = template.replace("<!-- PLOTLY -->", "<script>" + get_plotlyjs() + "</script>")
    page = page.replace("/* MAP_DATA */", json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"))
    temporary = target.with_suffix(".html.tmp")
    temporary.write_text(page)
    temporary.replace(target)
    print(len(records), method, scores)
    return payload


if __name__ == "__main__":
    records, vectors = build_records()
    render_map(records, vectors, BOOKS, "Alice in Two Worlds",
               "Explore the characters of Wonderland and Looking-Glass in one 3D map.",
               ROOT / "alice_two_books.html")
