"""Keeps personal data out of the server's logs.

Exception messages can quote what was being handled, such as a line of a resume or a database row, and
query strings can hold the name someone searched for. Logs therefore show where an error happened and
its type, but not its message, and web addresses without their query.
"""

import logging
import traceback


def location(exc: BaseException) -> str:
    """The traceback with the type of each exception in place of its message."""
    parts, seen = [], set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        frames = "".join(traceback.format_tb(current.__traceback__))
        parts.append(f"{type(current).__module__}.{type(current).__name__}\n{frames}".rstrip())
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return "\ncaused by ".join(parts)


class _Private(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and record.exc_info[1] is not None:
            record.exc_text = location(record.exc_info[1])  # formatters use this instead of the message
        if record.name == "uvicorn.access" and isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, path, version, status = record.args
            record.args = (client, method, str(path).split("?")[0], version, status)
        return True


def configure() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    private = _Private()
    # Filters on a logger do not apply to the loggers below it, so the handlers get one too.
    for handler in logging.getLogger().handlers:
        handler.addFilter(private)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.addFilter(private)
        for handler in logger.handlers:
            handler.addFilter(private)
