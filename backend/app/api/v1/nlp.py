"""The NLP pipeline, exposed so that scoring can be inspected step by step."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.models import Skill
from app.nlp import tfidf
from app.nlp.embeddings import embedder
from app.nlp.preprocess import trace
from app.nlp.skills import match_line, normalise_skill, skill_info

router = APIRouter(prefix="/nlp", tags=["NLP"], dependencies=[Depends(rate_limit("nlp", 120, 60))])


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class PairOfTexts(BaseModel):
    a: str = Field(min_length=1, max_length=20000, description="Reference text, such as a job description")
    b: str = Field(min_length=1, max_length=20000, description="Text to compare, such as a resume")


@router.post("/preprocess")
def preprocess(body: TextIn, _: CurrentUser):
    """Each preprocessing stage: cleaning, lowercasing, tokenizing, stop words, lemmatization."""
    return trace(body.text)


@router.post("/similarity")
def similarity(body: PairOfTexts, _: CurrentUser):
    """TF-IDF cosine similarity and sentence-embedding similarity of two texts."""
    keyword = tfidf.JobVectorizer(body.a).compare(body.b)
    vectors = embedder.encode([body.a, body.b])
    return {"tfidf_cosine": keyword.similarity, "shared_terms": keyword.shared, "missing_terms": keyword.missing,
            "semantic_cosine": None if vectors is None else round(float(vectors[0] @ vectors[1]), 4)}


@router.post("/extract-skills")
def extract_skills(body: TextIn, _: CurrentUser):
    """Skills named in a text, with their category."""
    names = dict.fromkeys(name for ln in body.text.splitlines()
                          for name, _ in match_line(ln, in_skill_section=False))
    return [{"name": n, "category": skill_info(n)[0], "kind": skill_info(n)[1]} for n in names]


@router.get("/skills")
def search_skills(_: CurrentUser, db: DB, q: str = Query("", max_length=80), limit: int = Query(12, ge=1, le=50)):
    """Skill suggestions while typing. Synonyms are resolved, so "k8s" finds Kubernetes."""
    query = select(Skill)
    if q.strip():
        canonical = normalise_skill(q)
        query = query.where(Skill.name.icontains(q.strip(), autoescape=True) | (Skill.name == canonical)).order_by(
            (Skill.name == canonical).desc(), Skill.name.istartswith(q.strip(), autoescape=True).desc())
    rows = db.scalars(query.order_by(func.length(Skill.name), Skill.name).limit(limit))
    return [{"name": s.name, "category": s.category, "kind": s.kind} for s in rows]
