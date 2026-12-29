"""Requests that arrive while the language libraries are still loading must not fail."""

import subprocess
import sys

from tests.conftest import ROOT

RACE = """
import threading
from app.nlp.embeddings import embedder
from app.nlp.preprocess import is_topical, lemmatize, preprocess
from app.nlp.resources import pandas, spacy_model
from app.nlp.skills import match_line
from app.nlp.tfidf import JobVectorizer

tasks = [lambda: preprocess("Developed APIs"), lambda: is_topical("database"), lambda: lemmatize("services"),
         lambda: JobVectorizer("Python developer").compare("Python"), lambda: embedder.encode(["ready"]).shape,
         lambda: match_line("Python", in_skill_section=True), spacy_model, lambda: pandas().DataFrame()] * 2
start, failures = threading.Barrier(len(tasks)), []

def run(task):
    start.wait()
    try:
        task()
    except Exception as error:
        failures.append(repr(error))

threads = [threading.Thread(target=run, args=(t,)) for t in tasks]
[t.start() for t in threads]
[t.join() for t in threads]
assert not failures, failures
assert embedder.available
"""


def test_first_use_from_many_threads():
    result = subprocess.run([sys.executable, "-c", RACE], cwd=ROOT, capture_output=True, text=True, timeout=240,  # noqa: S603
                            check=False)
    assert result.returncode == 0, result.stderr[-2000:]
