import logging
import time


def warm_up() -> None:
    """Load every language model once, so the first request does not have to wait for it."""
    from app.nlp.embeddings import embedder
    from app.nlp.resources import spacy_model
    from app.nlp.skills import match_line
    from app.nlp.tfidf import JobVectorizer

    logger = logging.getLogger("resumeranker.nlp")
    started = time.perf_counter()
    try:
        match_line("Python", in_skill_section=True)
        JobVectorizer("Python developer").compare("Python")
        spacy_model()
        embedder.encode(["ready"])
        logger.info("Language models ready in %.1f s", time.perf_counter() - started)
    except Exception:
        logger.exception("A language model could not be loaded")
