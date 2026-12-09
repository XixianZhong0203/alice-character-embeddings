"""Combine the existing three book casts and fit a single 3D space."""
import argparse
from functools import partial
from pathlib import Path

from authority_sampling import excerpts
from pipeline import save

import numpy as np

from build_1984_map import build_records as build_1984
from build_expanded_map import BOOKS, DATA, ROOT, build_records as build_alice, embedding, fit_layouts, render_map


def comparisons(vectors, layouts, records):
    names = ["Queen of Hearts", "Red Queen", "White Queen"]
    ids = {record["name"]: record["id"] for record in records if record["name"] in [*names, "Big Brother"]}
    alice = np.array([r["id"] for r in records if r["book"] in BOOKS])
    anchor = ids["Big Brother"]
    unit = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    similarities = unit @ unit[anchor]
    distances = {name: np.linalg.norm(points - points[anchor], axis=1) for name, points in layouts.items()}
    return {
        name: {
            "cosine": float(similarities[ids[name]]),
            "cosine_rank": 1 + int(np.sum(similarities[alice] > similarities[ids[name]])),
            "among": len(alice),
            "projections": {
                method: {"distance": float(distance[ids[name]]),
                         "rank": 1 + int(np.sum(distance[alice] < distance[ids[name]]))}
                for method, distance in distances.items()
            },
        } for name in names
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("novel", nargs="?", type=Path, default=ROOT.parent / "1984.txt")
    parser.add_argument("--fill-cache", action="store_true", help="Embed newly selected source excerpts when needed")
    args = parser.parse_args()
    cached_embedding = partial(embedding, cached_only=True)
    alice, alice_vectors = build_alice(embed=cached_embedding)
    orwell, orwell_vectors = build_1984(args.novel, embed=cached_embedding)
    records = alice + orwell
    for index, record in enumerate(records):
        record["id"] = index
    original_vectors = np.vstack((alice_vectors, orwell_vectors))
    vectors = original_vectors.copy()
    original_layouts = fit_layouts(original_vectors)
    selected = excerpts(ROOT, args.novel)
    for record in records:
        identity = record["book"], record["name"]
        if identity not in selected:
            continue
        evidence = selected[identity]
        samples = np.stack([embedding(row, cached_only=not args.fill_cache) for row in evidence])
        mean = samples.mean(axis=0)
        vectors[record["id"]] = mean / np.linalg.norm(mean)
        record["evidence"] = evidence
        print(f"Updated {record['name']}: {len(evidence)} source passages", flush=True)
    layouts = fit_layouts(vectors)
    before = comparisons(original_vectors, original_layouts, records)
    after = comparisons(vectors, layouts, records)
    payload = render_map(
        records, vectors,
        {**BOOKS, "nineteen-eighty-four": "Nineteen Eighty-Four (1984)"},
        "Fictional Worlds in 3D",
        "Explore characters from Wonderland, Through the Looking-Glass, and Nineteen Eighty-Four in one 3D map.",
        ROOT / "fiction_3d.html", layouts=layouts,
    )
    save(DATA / "authority_sampling_comparison.json", {
        "before": before, "after": after,
        "passages": {name: rows for (_, name), rows in selected.items()},
        "projection_neighbor_retention": payload["scores"],
    })
    # Preserve the old shared link as an entry point to the combined map.
    redirect = ROOT / "alice_3d.html"
    temporary = redirect.with_suffix(".html.tmp")
    temporary.write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=fiction_3d.html">'
        '<title>Fictional Worlds in 3D</title>'
        '<p><a href="fiction_3d.html">Open the three-book character map</a></p></html>',
        encoding="utf-8",
    )
    temporary.replace(redirect)



if __name__ == "__main__":
    main()
