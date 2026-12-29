"""Management commands.

    python manage.py setup      create .env, download language data and models, prepare the database
    python manage.py env        create .env with new secrets; needs nothing but Python
    python manage.py models     download NLTK data, Tesseract language data and the embedding model
    python manage.py db ACTION  start | stop | status   the private development PostgreSQL
    python manage.py migrate    apply database migrations
    python manage.py admin      create or update the first admin from FIRST_ADMIN_* settings
    python manage.py demo       create demo accounts and process the sample resumes
"""

import argparse
import base64
import re
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT.parent / ".env"
PGDATA = ROOT / "var" / "pgdata"
PGLOG = ROOT / "var" / "postgres.log"
DB_PORT = 5433
DB_USER = "resumeranker"
DB_NAMES = ("resumeranker", "resumeranker_test")


def _env_value(name: str) -> str | None:
    if not ENV_FILE.exists():
        return None
    match = re.search(rf"^{name}=(.*)$", ENV_FILE.read_text(encoding="utf-8"), re.MULTILINE)
    return match.group(1).strip() if match else None


def write_env() -> None:
    """Create .env for local development with freshly generated secrets."""
    if ENV_FILE.exists():
        print(f"Keeping existing {ENV_FILE}")
        return
    template = (ROOT.parent / ".env.example").read_text(encoding="utf-8")
    password = secrets.token_urlsafe(18)
    values = {
        "POSTGRES_PASSWORD": password,
        "DATABASE_URL": f"postgresql://{DB_USER}:{password}@127.0.0.1:{DB_PORT}/{DB_NAMES[0]}",
        "SECRET_KEY": secrets.token_urlsafe(48),
        "FILE_ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        "DEMO_PASSWORD": f"Demo-{secrets.token_urlsafe(9)}7",
    }
    for key, value in values.items():
        template = re.sub(rf"^{key}=.*$", lambda _, k=key, v=value: f"{k}={v}", template, flags=re.M)
    ENV_FILE.write_text(template, encoding="utf-8", newline="\n")
    print(f"Created {ENV_FILE} with new secrets")


# --- Development database ----------------------------------------------------------------------


def _pg(tool: str, *args: str, check: bool = True, **kwargs) -> subprocess.CompletedProcess:
    import pixeltable_pgserver

    binary = Path(pixeltable_pgserver.__file__).parent / "pginstall" / "bin" / tool
    if sys.platform == "win32":
        binary = binary.with_suffix(".exe")
    return subprocess.run([str(binary), *args], check=check, **kwargs)


def db_running() -> bool:
    if not (PGDATA / "PG_VERSION").exists():
        return False
    return _pg("pg_ctl", "-D", str(PGDATA), "status", check=False, stdout=subprocess.DEVNULL,
               stderr=subprocess.DEVNULL).returncode == 0


def db_start() -> None:
    url = _env_value("DATABASE_URL") or ""
    password = _env_value("POSTGRES_PASSWORD")
    if f":{DB_PORT}/" not in url or not password:
        print("DATABASE_URL does not point at the private development database; nothing to start.")
        return
    if not (PGDATA / "PG_VERSION").exists():
        PGDATA.parent.mkdir(parents=True, exist_ok=True)
        pwfile = PGDATA.parent / "pw.tmp"
        pwfile.write_text(password, encoding="utf-8")
        try:
            _pg("initdb", "-D", str(PGDATA), "-U", DB_USER, "-A", "scram-sha-256", "-E", "UTF8",
                "--locale=C", f"--pwfile={pwfile}", stdout=subprocess.DEVNULL)
        finally:
            pwfile.unlink(missing_ok=True)
    if db_running():
        print(f"PostgreSQL is running on 127.0.0.1:{DB_PORT}")
    else:
        # Handles are not inherited, so the server outlives this command.
        _pg("pg_ctl", "-D", str(PGDATA), "-l", str(PGLOG), "-w", "-o",
            f"-p {DB_PORT} -c listen_addresses=127.0.0.1", "start",
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"Started PostgreSQL on 127.0.0.1:{DB_PORT}")
    _create_databases(password)


def _create_databases(password: str) -> None:
    import psycopg

    with psycopg.connect(host="127.0.0.1", port=DB_PORT, user=DB_USER, password=password,
                         dbname="postgres", autocommit=True) as connection:
        existing = {row[0] for row in connection.execute("select datname from pg_database")}
        for name in DB_NAMES:
            if name not in existing:
                connection.execute(f'create database "{name}"')
                print(f"Created database {name}")


def db_stop() -> None:
    if db_running():
        _pg("pg_ctl", "-D", str(PGDATA), "-m", "fast", "stop", stdout=subprocess.DEVNULL)
        print("Stopped PostgreSQL")
    else:
        print("PostgreSQL is not running")


# --- Application commands ----------------------------------------------------------------------


def migrate() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(config, "head")
    print("Database schema is up to date")


def models() -> None:
    from app.nlp.resources import download_all

    download_all(lambda message: print(f"Downloading {message}"))
    print("Language resources are ready")


def admin() -> None:
    from app.core.db import session_scope
    from app.services.accounts import ensure_first_admin

    with session_scope() as db:
        print(ensure_first_admin(db))


def demo() -> None:
    from scripts.demo import run

    run()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("setup", "env", "models", "migrate", "admin", "demo"):
        commands.add_parser(name)
    commands.add_parser("db").add_argument("action", choices=("start", "stop", "status"))
    args = parser.parse_args()

    if args.command == "setup":
        write_env()
        db_start()
        migrate()
        models()
    elif args.command == "db":
        if args.action == "status":
            print("running" if db_running() else "stopped")
        else:
            {"start": db_start, "stop": db_stop}[args.action]()
    else:
        {"env": write_env, "models": models, "migrate": migrate, "admin": admin, "demo": demo}[args.command]()


if __name__ == "__main__":
    main()
