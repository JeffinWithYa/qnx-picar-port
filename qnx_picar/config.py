"""Read and write SunFounder's key/value calibration file."""

from ast import literal_eval
import os
from pathlib import Path
import tempfile
from threading import RLock

_LOCK = RLock()


class Settings:
    def __init__(self, path):
        self.path = Path(path).expanduser()

    def _lines(self):
        try:
            return self.path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []

    def get(self, name, default):
        with _LOCK:
            for line in self._lines():
                key, separator, value = line.partition("=")
                if separator and key.strip() == name:
                    try:
                        return literal_eval(value.strip())
                    except (ValueError, SyntaxError) as exc:
                        raise ValueError(f"invalid {name} in {self.path}") from exc
        return default

    def set(self, name, value):
        with _LOCK:
            lines = [line for line in self._lines() if line.partition("=")[0].strip() != name]
            lines.append(f"{name} = {value!r}")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(dir=self.path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as file:
                    file.write("\n".join(lines) + "\n")
                os.replace(temporary, self.path)
            finally:
                Path(temporary).unlink(missing_ok=True)
