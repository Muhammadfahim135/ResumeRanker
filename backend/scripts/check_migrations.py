"""Upgrade, compare with the models, downgrade and upgrade again on the test database."""

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[1]


def config(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["url"] = url
    return cfg


def main() -> None:
    from app.core.config import get_settings

    url = get_settings().database_url.rsplit("/", 1)[0] + "/resumeranker_test"
    cfg = config(url)
    command.upgrade(cfg, "head")
    command.check(cfg)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    print("Migrations are reversible and match the models")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
