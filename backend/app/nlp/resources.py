"""Locations, loading and one-time downloads of language resources and model weights.

The language libraries are slow to import, so they are loaded when first used. Several requests
can get there at the same moment, and packages with circular imports (NLTK, for one) hand a second
thread a half-loaded module. Everything therefore loads through `once`, one library at a time.
"""

import os
import threading
import urllib.request
from functools import wraps
from pathlib import Path

from app.core.config import get_settings

DATA_DIR = Path(__file__).parent / "data"
_TESSDATA_URL = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/{lang}.traineddata"
_loading = threading.RLock()


def once(load):
    """Run a loader a single time and share its result between threads. A failure is not kept."""
    loaded = []

    @wraps(load)
    def get():
        if not loaded:
            with _loading:
                if not loaded:
                    loaded.append(load())
        return loaded[0]

    return get


def nltk_dir() -> Path:
    return get_settings().models_dir / "nltk_data"


def tessdata_dir() -> Path:
    return get_settings().models_dir / "tessdata"


def embedding_dir() -> Path:
    return get_settings().models_dir / get_settings().embedding_model.split("/")[-1]


@once
def nltk():
    """NLTK with its stop-word list and WordNet, or an explanation of how to get them."""
    import nltk

    path = str(nltk_dir())
    if path not in nltk.data.path:
        nltk.data.path.insert(0, path)
    for resource in ("corpora/stopwords", "corpora/wordnet"):
        try:
            nltk.data.find(resource)
        except LookupError:
            try:
                nltk.data.find(f"{resource}.zip")
            except LookupError as exc:
                raise RuntimeError("NLTK data is missing. Run `python manage.py models` first.") from exc
    return nltk


@once
def spacy():
    import spacy
    import spacy.matcher

    return spacy


@once
def spacy_model():
    """The small English pipeline. Only named entities are used."""
    return spacy().load("en_core_web_sm", exclude=["parser", "lemmatizer", "attribute_ruler"])


@once
def sklearn():
    import sklearn
    import sklearn.feature_extraction.text
    import sklearn.metrics.pairwise

    return sklearn


@once
def pandas():
    import pandas

    return pandas


@once
def embedding_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(str(embedding_dir()), device="cpu")


def ocr_available() -> bool:
    return (tessdata_dir() / f"{get_settings().ocr_language}.traineddata").exists()


def download_all(log=print) -> None:
    import nltk

    nltk_dir().mkdir(parents=True, exist_ok=True)
    for package in ("stopwords", "wordnet", "omw-1.4"):
        log(f"NLTK {package}")
        nltk.download(package, download_dir=str(nltk_dir()), quiet=True, raise_on_error=True)

    language = get_settings().ocr_language
    target = tessdata_dir() / f"{language}.traineddata"
    if not target.exists():
        log(f"Tesseract language data ({language})")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".part")
        urllib.request.urlretrieve(_TESSDATA_URL.format(lang=language), partial)  # noqa: S310
        partial.replace(target)

    if not (embedding_dir() / "config.json").exists():
        log(f"Sentence Transformers model {get_settings().embedding_model}")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from sentence_transformers import SentenceTransformer

        SentenceTransformer(get_settings().embedding_model, device="cpu").save(
            str(embedding_dir())
        )
