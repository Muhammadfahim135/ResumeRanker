"""TF-IDF vectorisation and cosine similarity between a job and a resume."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from app.nlp.preprocess import is_topical, preprocess
from app.nlp.resources import DATA_DIR, sklearn


@dataclass(frozen=True)
class KeywordMatch:
    similarity: float  # raw cosine similarity, 0-1
    shared: list[dict]  # terms both texts use, with their share of the similarity
    missing: list[dict]  # the job's heaviest terms that the resume never uses


@lru_cache
def reference_corpus() -> tuple[tuple[str, ...], ...]:
    lines = (DATA_DIR / "reference_corpus.txt").read_text(encoding="utf-8").splitlines()
    return tuple(tuple(preprocess(ln)) for ln in lines if ln.strip() and not ln.startswith("#"))


@lru_cache(maxsize=20_000)
def is_distinctive(term: str) -> bool:
    """False for words that many kinds of job use, such as "time" or "product"."""
    return sum(term in tokens for tokens in reference_corpus()) <= 2


def _identity(tokens):
    return tokens


class JobVectorizer:
    """TF-IDF model for one job.

    It is fitted on the fixed reference corpus plus the job text, so its vocabulary and weights
    depend on nothing else. Resume words outside that vocabulary (names, employers, towns) have
    no effect on the score.
    """

    def __init__(self, job_text: str) -> None:
        self._job_tokens = preprocess(job_text)
        self._vectorizer = sklearn().feature_extraction.text.TfidfVectorizer(
            preprocessor=_identity, tokenizer=_identity, token_pattern=None, lowercase=False,
            ngram_range=(1, 2), sublinear_tf=True, norm="l2",
        )
        if self._job_tokens:
            self._vectorizer.fit([*map(list, reference_corpus()), self._job_tokens])
            job = self._vectorizer.transform([self._job_tokens]).toarray()[0]
            # Only the job's own terms can add to the similarity, and they are few of the vocabulary.
            self._columns = np.flatnonzero(job)
            self._job = job[self._columns]
            self._terms = [str(t) for t in self._vectorizer.get_feature_names_out()[self._columns]]

    def compare(self, resume_text: str, top: int = 15) -> KeywordMatch:
        tokens = preprocess(resume_text)
        if not self._job_tokens or not tokens:
            return KeywordMatch(0.0, [], [])
        resume = self._vectorizer.transform([tokens]).toarray()[0][self._columns]
        products = self._job * resume
        similarity = float(products.sum())  # both vectors have length 1, so this is their cosine
        shared = [
            {"term": self._terms[i], "share": round(float(products[i]) / similarity, 4)}
            for i in np.argsort(-products, kind="stable")[:top] if products[i] > 0
        ]
        gaps = np.where(resume == 0, self._job, 0.0)
        missing = [
            {"term": self._terms[i], "weight": round(float(gaps[i]), 4)}
            for i in np.argsort(-gaps, kind="stable")
            if gaps[i] > 0 and " " not in self._terms[i] and is_topical(self._terms[i]) and is_distinctive(self._terms[i])
        ][:top]
        return KeywordMatch(round(min(similarity, 1.0), 6), shared, missing)
