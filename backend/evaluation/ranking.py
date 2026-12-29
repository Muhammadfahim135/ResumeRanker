"""Compares keyword, semantic and combined ranking on the labelled set.

    python -m evaluation.ranking            print the tables
    python -m evaluation.ranking --save     also write evaluation/results.json

Every method ranks all resumes for every job. Reported per method, averaged over the jobs:

    nDCG@6          quality of the first six places, using the grades (1 is ideal)
    MAP             average precision, counting grades 2 and 3 as suitable
    Pair accuracy   how often the better of two related resumes (grades 1 to 3) is ranked higher

Ties are broken at random and averaged, so a method gains nothing from the order of the file.
"""

import itertools
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

from app.nlp.embeddings import embedder
from app.nlp.extraction import clean_text
from app.nlp.matching import DEFAULT_WEIGHTS, ENGINE_VERSION, SIGNALS, JobMatcher, build_resume_profile
from app.nlp.parser import parse_resume
from app.nlp.resources import sklearn
from evaluation.dataset import JOBS, RESUMES, as_text, grade

TODAY = date(2026, 12, 1)  # fixed, because current jobs get longer every month
TOP, SHUFFLES, RESAMPLES = 6, 20, 10_000


def signal_scores() -> tuple[dict[str, np.ndarray], list]:
    """Raw score of every signal for each (job, resume), as the application calculates it."""
    texts = [clean_text(as_text(s, i % 3)) for i, s in enumerate(RESUMES)]
    profiles = [build_resume_profile(parse_resume(t)) for t in texts]
    results = [[JobMatcher(job, today=TODAY).match(p) for p in profiles] for job in JOBS.values()]

    def table(read) -> np.ndarray:
        return np.array([[read(match) for match in row] for row in results], dtype=float)

    scores = {f"signal:{k}": table(lambda m, k=k: m.signal(k).score if m.signal(k).score is not None else np.nan) for k in SIGNALS}
    scores["keyword"] = table(lambda m: m.signal("keyword").details["cosine_similarity"])
    scores["semantic"] = table(lambda m: m.signal("semantic").details["mean_similarity"])
    # Two simpler methods that are often used instead, for reference.
    vectorizer = sklearn().feature_extraction.text.TfidfVectorizer(stop_words="english", sublinear_tf=True)
    matrix = vectorizer.fit_transform([j.text for j in JOBS.values()] + [p.text for p in profiles])
    scores["plain"] = (matrix[: len(JOBS)] @ matrix[len(JOBS):].T).toarray()
    scores["document"] = embedder.encode([j.text for j in JOBS.values()]) @ embedder.encode([p.text for p in profiles]).T
    return scores, results


def combine(scores: dict[str, np.ndarray], weights: dict[str, float]) -> np.ndarray:
    """Weighted mean of the signals that could be assessed, exactly like the application."""
    stack = np.stack([scores[f"signal:{k}"] for k in weights])
    shares = np.array(list(weights.values()), dtype=float)[:, None, None] * ~np.isnan(stack)
    return np.nansum(np.nan_to_num(stack) * shares, axis=0) / shares.sum(axis=0)


def measure(scores: np.ndarray, grades: np.ndarray) -> dict[str, np.ndarray]:
    """One value per job for every metric."""
    random = np.random.default_rng(7)
    ndcg, average_precision, pairs = [], [], []
    discount = 1 / np.log2(np.arange(2, TOP + 2))
    for row, wanted in zip(scores, grades, strict=True):
        ideal = ((2.0 ** np.sort(wanted)[::-1][:TOP] - 1) * discount).sum()
        gains, precisions = [], []
        for _ in range(SHUFFLES):
            order = np.lexsort((random.random(len(row)), -row))
            gains.append(((2.0 ** wanted[order][:TOP] - 1) * discount).sum() / ideal)
            suitable = wanted[order] >= 2
            precisions.append((np.cumsum(suitable) / np.arange(1, len(row) + 1))[suitable].mean())
        ndcg.append(np.mean(gains))
        average_precision.append(np.mean(precisions))
        related = np.flatnonzero(wanted >= 1)
        outcome = [0.5 if row[a] == row[b] else float((row[a] > row[b]) == (wanted[a] > wanted[b]))
                   for a, b in itertools.combinations(related, 2) if wanted[a] != wanted[b]]
        pairs.append(np.mean(outcome))
    return {"ndcg": np.array(ndcg), "map": np.array(average_precision), "pairs": np.array(pairs)}


def interval(values: np.ndarray) -> tuple[float, float]:
    """95% bootstrap interval of the mean over the jobs."""
    random = np.random.default_rng(7)
    means = values[random.integers(0, len(values), (RESAMPLES, len(values)))].mean(axis=1)
    return tuple(np.percentile(means, [2.5, 97.5]))


def sign_test(difference: np.ndarray) -> float:
    """Exact two-sided permutation test: how often chance alone gives a mean this far from zero."""
    signs = np.array(list(itertools.product([1, -1], repeat=len(difference))))
    return float((np.abs((signs * difference).mean(axis=1)) >= abs(difference.mean()) - 1e-12).mean())


def main() -> None:
    scores, _ = signal_scores()
    grades = np.array([[grade(s, job) for s in RESUMES] for job in JOBS])

    def without(*names: str) -> np.ndarray:
        return combine(scores, {k: v for k, v in DEFAULT_WEIGHTS.items() if k not in names})

    methods = {
        "Plain TF-IDF, fitted on these resumes": scores["plain"],
        "Keyword signal (TF-IDF)": scores["keyword"],
        "One embedding per document": scores["document"],
        "Meaning signal (embeddings per passage)": scores["semantic"],
        "Skills signal": scores["signal:skills"],
        "Keyword and meaning, equal weights": combine(scores, {"keyword": 1, "semantic": 1}),
        "All five signals, default weights": combine(scores, DEFAULT_WEIGHTS),
        "Default without keywords": without("keyword"),
        "Default without meaning": without("semantic"),
        "Default without skills": without("skills"),
        "Default without experience": without("experience"),
        "Default without education": without("education"),
    }
    print(f"Engine {ENGINE_VERSION}: {len(JOBS)} jobs, {len(RESUMES)} resumes, {int((grades > 0).sum())} related pairs\n")
    print(f"| {'Method':42} | nDCG@6 | 95% interval | MAP   | Pair accuracy |\n|{'-' * 44}|--------|--------------|-------|---------------|")
    measured, saved = {}, {}
    for name, table in methods.items():
        measured[name] = m = measure(table, grades)
        low, high = interval(m["ndcg"])
        print(f"| {name:42} | {m['ndcg'].mean():.3f}  | {low:.2f} to {high:.2f} | {m['map'].mean():.3f} | {m['pairs'].mean():.3f}         |")
        saved[name] = {k: round(float(v.mean()), 4) for k, v in m.items()} | {"ndcg_interval": [round(low, 4), round(high, 4)]}

    keyword, full = "Keyword signal (TF-IDF)", "All five signals, default weights"
    print("\nDifference in nDCG@6 (exact permutation test over the jobs)")
    comparisons = [("Meaning signal (embeddings per passage)", keyword), (full, keyword),
                   (full, "Meaning signal (embeddings per passage)"), (full, "Skills signal"),
                   (full, "Default without keywords"), (full, "Default without meaning")]
    tests = []
    for a, b in comparisons:
        difference = measured[a]["ndcg"] - measured[b]["ndcg"]
        p = sign_test(difference)
        tests.append({"a": a, "b": b, "difference": round(float(difference.mean()), 4), "p": round(p, 4)})
        print(f"  {a} minus {b}: {difference.mean():+.3f}, p = {p:.3f}")

    print("\nMean position among the 60 resumes, by kind of candidate (1 is best)")
    kinds = list(dict.fromkeys(s.kind for s in RESUMES))
    print(f"| {'Method':42} | " + " | ".join(kinds) + " |")
    positions = {}
    for name in (keyword, "Meaning signal (embeddings per passage)", "Skills signal", full):
        ranks = {k: [] for k in kinds}
        for row, job in zip(methods[name], JOBS, strict=True):
            for i, sample in enumerate(RESUMES):
                if sample.job == job:
                    ranks[sample.kind].append(1 + (row > row[i]).sum() + ((row == row[i]).sum() - 1) / 2)
        positions[name] = {k: round(float(np.mean(v)), 1) for k, v in ranks.items()}
        print(f"| {name:42} | " + " | ".join(f"{positions[name][k]:>{len(k)}}" for k in kinds) + " |")

    if "--save" in sys.argv:
        result = {"engine_version": ENGINE_VERSION, "jobs": len(JOBS), "resumes": len(RESUMES), "weights": DEFAULT_WEIGHTS,
                  "methods": saved, "comparisons": tests, "mean_position": positions}
        path = Path(__file__).parent / "results.json"
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved to {path}")


if __name__ == "__main__":
    main()
