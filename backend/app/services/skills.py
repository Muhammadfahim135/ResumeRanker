"""Keeps the `skills` table in step with the taxonomy and with skills people type in."""

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Skill
from app.nlp.skills import normalise_skill, skill_info, taxonomy


def sync_taxonomy(db: Session) -> None:
    rows = [{"name": s.name, "category": s.category, "kind": s.kind} for s in taxonomy().values()]
    db.execute(insert(Skill).values(rows).on_conflict_do_nothing())


def resolve(db: Session, names: list[str]) -> dict[str, Skill]:
    """Canonical name -> catalogue row, adding unknown skills under "Other"."""
    wanted = {}
    for raw in names:
        name = normalise_skill(raw)[:120]
        if name:
            wanted.setdefault(name.lower(), name)
    if not wanted:
        return {}
    rows = [{"name": n, "category": skill_info(n)[0], "kind": skill_info(n)[1]} for n in wanted.values()]
    db.execute(insert(Skill).values(rows).on_conflict_do_nothing())
    found = db.scalars(select(Skill).where(func.lower(Skill.name).in_(wanted)))
    return {skill.name: skill for skill in found}
