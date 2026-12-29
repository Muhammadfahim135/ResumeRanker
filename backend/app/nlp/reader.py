"""Reads uploaded files in a separate process.

PDF libraries are written in C and the files come from strangers. In its own process, a file that
crashes the library or keeps it busy costs one resume, not the whole server. Each worker thread
keeps one reader open, so the start-up cost is paid once and scans are read side by side.

Messages are a length followed by that many bytes: the file goes in, JSON comes back.
"""

import contextlib
import json
import logging
import os
import struct
import subprocess
import sys
import threading
from dataclasses import asdict

from app.core.config import BACKEND_DIR, get_settings
from app.nlp.extraction import ExtractedDocument, ExtractionError, extract

logger = logging.getLogger("resumeranker.reader")
_LENGTH = struct.Struct(">I")


def _send(stream, *parts: bytes) -> None:
    for part in parts:
        stream.write(_LENGTH.pack(len(part)) + part)
    stream.flush()


def _receive(stream) -> bytes | None:
    header = stream.read(_LENGTH.size)
    if len(header) < _LENGTH.size:
        return None
    size = _LENGTH.unpack(header)[0]
    data = stream.read(size)
    return data if len(data) == size else None


class Reader:
    """One child process, started when first needed and again after a failure."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None

    def read(self, data: bytes, kind: str | None = None) -> ExtractedDocument:
        if self._process is None or self._process.poll() is not None:
            self._process = subprocess.Popen(  # noqa: S603
                [sys.executable, "-m", "app.nlp.reader"], cwd=BACKEND_DIR,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        process, timed_out = self._process, threading.Event()

        def give_up() -> None:
            timed_out.set()
            process.kill()

        timer = threading.Timer(get_settings().extraction_timeout_seconds, give_up)
        timer.start()
        try:
            _send(process.stdin, (kind or "").encode(), data)
            answer = _receive(process.stdout)
        except OSError:  # the process ended while it was being written to
            answer = None
        finally:
            timer.cancel()
        if answer is None:
            self.close()
            logger.warning("The file reader stopped (%s)", "time limit" if timed_out.is_set() else "crash")
            raise ExtractionError("Reading this file took too long." if timed_out.is_set()
                                  else "This file could not be read. It may be damaged.")
        result = json.loads(answer)
        if "error" in result:
            raise ExtractionError(result["error"])
        return ExtractedDocument(**result)

    def close(self) -> None:
        if self._process:
            self._process.kill()
            self._process.wait()
            for stream in (self._process.stdin, self._process.stdout):
                with contextlib.suppress(OSError):  # unsent data cannot be flushed any more
                    stream.close()
            self._process = None


_local = threading.local()
_open: list[Reader] = []


def read_file(data: bytes, kind: str | None = None) -> ExtractedDocument:
    """Like `extraction.extract`, in the reader process of the calling thread."""
    if not hasattr(_local, "reader"):
        _local.reader = Reader()
        _open.append(_local.reader)
    return _local.reader.read(data, kind)


def close_all() -> None:
    while _open:
        _open.pop().close()


def _serve() -> None:
    """The child process. It ends when the server closes the pipe, also if the server crashes."""
    source, answers = sys.stdin.buffer, os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # anything a library prints must not end up between the answers
    while (kind := _receive(source)) is not None and (data := _receive(source)) is not None:
        try:
            result = asdict(extract(data, kind.decode() or None))
        except ExtractionError as exc:
            result = {"error": str(exc)}
        except Exception as exc:  # the text of the error may quote the resume, so only its type is kept
            logger.error("Unexpected %s while reading a file", type(exc).__name__)
            result = {"error": "This file could not be read. It may be damaged."}
        _send(answers, json.dumps(result).encode())


if __name__ == "__main__":
    _serve()
