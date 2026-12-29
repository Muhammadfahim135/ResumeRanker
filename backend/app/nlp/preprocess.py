"""The text preprocessing pipeline used for TF-IDF.

    1. extraction (extraction.py)    5. stop-word removal
    2. cleaning                      6. normalisation (skill synonyms, lemmatisation)
    3. lower-casing                  7. TF-IDF          (tfidf.py)
    4. tokenisation                  8. cosine similarity (tfidf.py)
"""

import re
import threading
from functools import lru_cache

from app.nlp import resources
from app.nlp.extraction import clean_text

# Keeps technical tokens such as "c++", "c#", "node.js", "ci/cd" and ".net" whole.
_WORD = r"\.net\b|[a-z][a-z0-9]*(?:[./&-][a-z0-9]+)*(?:\+\+|#)?"
_URL = re.compile(r"https?://\S+|www\.\S+|\S+@\S+")
# Words found in nearly every resume or advert, which say nothing about fit.
_DOMAIN_STOPWORDS = frozenset(
    """resume cv curriculum vitae page reference references available request experience
    experienced work working worked job jobs role responsibility responsible candidate company
    team year years month months present current including etc also well strong good excellent
    ability able knowledge skill skills required preferred requirement requirements must plus
    using use used like within across various new""".split()
)


# NLTK's WordNet reader shares open files between threads, so only one may use it at a time.
_wordnet_lock = threading.Lock()


@resources.once
def _tokenizer():
    return resources.nltk().tokenize.RegexpTokenizer(_WORD)


@resources.once
def _stopwords() -> frozenset[str]:
    return frozenset(resources.nltk().corpus.stopwords.words("english")) | _DOMAIN_STOPWORDS


@resources.once
def _lemmatizer():
    return resources.nltk().stem.WordNetLemmatizer()


@lru_cache(maxsize=50_000)
def lemmatize(token: str) -> str:
    if not token.isalpha() or len(token) < 4:
        return token
    lemmatizer = _lemmatizer()
    with _wordnet_lock:
        noun = lemmatizer.lemmatize(token, "n")
        return lemmatizer.lemmatize(noun, "v")


@lru_cache(maxsize=20_000)
def is_topical(token: str) -> bool:
    """True for technical terms and for words mainly used as nouns, which are worth suggesting as
    keywords; false for words such as "fast", "join" or "turn"."""
    wordnet = resources.nltk().corpus.wordnet
    uses = {"noun": 0.0, "other": 0.0}
    with _wordnet_lock:
        for sense in wordnet.synsets(token):
            seen = sum(lemma.count() for lemma in sense.lemmas() if lemma.name().lower() == token)
            uses["noun" if sense.pos() == "n" else "other"] += seen + 0.1  # rare senses count a little
    total = sum(uses.values())
    return not total or uses["noun"] / total >= 0.7


def tokenize(text: str) -> list[str]:
    return _tokenizer().tokenize(text)


def preprocess(text: str) -> list[str]:
    """Run steps 2-6 and return the final tokens."""
    return trace(text)["tokens"]


def trace(text: str) -> dict:
    """The same pipeline, keeping each intermediate result so it can be shown to a user."""
    from app.nlp.skills import canonicalise_aliases  # circular at import time

    cleaned = _URL.sub(" ", clean_text(text))
    canonical = canonicalise_aliases(cleaned)
    lowered = canonical.lower()
    tokens = tokenize(lowered)
    stop = _stopwords()
    kept = [t for t in tokens if t not in stop and len(t) > 1 or t in ("c", "r")]
    normalised = [t for t in map(lemmatize, kept) if t not in stop]
    return {
        "cleaned": cleaned,
        "lowercased": lowered,
        "tokenized": tokens,
        "without_stopwords": kept,
        "tokens": normalised,
    }
