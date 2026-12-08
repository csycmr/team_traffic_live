"""Re-score saved retrieval runs using verified excerpt coverage, without rerunning models."""
import csv
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALUATION_DIR = ROOT / "docs" / "evaluation"


def load_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def coverage_map():
    sources = json.loads((ROOT / "data/rag_sources.json").read_text(encoding="utf-8-sig"))
    excerpts = {source["id"]: source["excerpt"].strip() for source in sources}
    if any(not excerpt for excerpt in excerpts.values()):
        raise ValueError("Empty source excerpt")
    return {
        target: {
            candidate for candidate, excerpt in excerpts.items()
            if target == candidate or required in excerpt
        }
        for target, required in excerpts.items()
    }


def score(row, coverage):
    targets = set(row["expected"].split())
    retrieved = row["retrieved"].split()
    matched = {
        target for target in targets
        if any(candidate in coverage.get(target, {target}) for candidate in retrieved)
    }
    return {
        **row,
        "coverage_any_hit": int(bool(matched)) if targets else "",
        "coverage_all_hit": int(matched == targets) if targets else "",
        "coverage_first_rank": next(
            (rank for rank, candidate in enumerate(retrieved, 1)
             if any(candidate in coverage.get(target, {target}) for target in targets)),
            "",
        ),
        "coverage_missing": " ".join(sorted(targets - matched)),
    }


def main():
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    before = load_rows(EVALUATION_DIR / "semantic_evaluation_before_expansion.csv")
    after = load_rows(EVALUATION_DIR / "semantic_evaluation_results.csv")
    keys = lambda rows: [(r["mode"], r["number"], r["question"], r["expected"]) for r in rows]
    if keys(before) != keys(after) or len(before) != 60:
        raise ValueError("Evaluation runs do not match")
    # Do not apply expanded excerpts retrospectively to the original corpus.
    coverage = coverage_map()
    output = []
    for version, rows, mapping in (
        ("before_expansion", before, {}),
        ("after_expansion", after, coverage),
    ):
        scored = [dict(score(row, mapping), corpus=version) for row in rows]
        output.extend(scored)
        for mode in ("tfidf", "hybrid"):
            batch = [r for r in scored if r["mode"] == mode]
            supported = [r for r in batch if r["expected"]]
            print(
                version, mode,
                "any:", sum(r["coverage_any_hit"] for r in supported), "/", len(supported),
                "all:", sum(r["coverage_all_hit"] for r in supported), "/", len(supported),
                "rank1:", sum(r["coverage_first_rank"] == 1 for r in supported),
                "median_ms:", statistics.median(float(r["median_ms"]) for r in batch),
            )
    destination = EVALUATION_DIR / "semantic_evaluation_rescored.csv"
    with destination.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    print(destination)


if __name__ == "__main__":
    main()
