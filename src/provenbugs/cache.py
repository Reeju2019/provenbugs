"""The answers of a model, kept on this computer, so that the same question is asked once."""

import contextlib
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

# An answer older than this is deleted.
DAYS = 30
# Only files with these names are ever deleted.
OURS = re.compile(r"[0-9a-f]{64}\.(json|\d+\.part)")


class Cache:
    """One file for each answer.

    Its name is a hash of the question, the options and the build of the model. It holds the
    answer of the model, not the question, which contains your code.
    """

    def __init__(self, folder: Path, fresh: bool = False):
        self.folder = folder
        # Ask again, and keep the new answer.
        self.fresh = fresh
        # How many answers were used again.
        self.used = 0

    def get(self, build: str, question: dict) -> str | None:
        """Return the answer that the model gave to this question before, or None."""
        if self.fresh:
            return None
        try:
            answer = json.loads(self._path(build, question).read_text(encoding="utf-8"))["answer"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if not isinstance(answer, str):
            return None
        self.used += 1
        return answer

    def put(self, build: str, question: dict, answer: str) -> None:
        path = self._path(build, question)
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            # Written whole, so that another review never reads half an answer.
            part = path.with_suffix(f".{os.getpid()}.part")
            part.write_text(json.dumps({"answer": answer}), encoding="utf-8")
            part.replace(path)
        except OSError as error:
            print(f"provenbugs: the answer could not be kept: {error}", file=sys.stderr)

    def forget_old(self) -> None:
        oldest = time.time() - DAYS * 24 * 60 * 60
        # What cannot be deleted now is only old, not wrong.
        with contextlib.suppress(OSError):
            for path in self.folder.iterdir():
                if OURS.fullmatch(path.name) and path.stat().st_mtime < oldest:
                    path.unlink(missing_ok=True)

    def _path(self, build: str, question: dict) -> Path:
        key = json.dumps([build, question], sort_keys=True)
        return self.folder / f"{hashlib.sha256(key.encode()).hexdigest()}.json"
