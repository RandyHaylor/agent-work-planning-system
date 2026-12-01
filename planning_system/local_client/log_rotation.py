"""log_rotation: keeps a client log file and its folder to a size (build log #147; roadmap step 9: "The review log
grows fast (34 MB in a day)"). A full file moves aside whole to the next numbered part (`<stem>.<n><suffix>`, so the
same glob still finds it); past the total cap the oldest files of the same family are deleted. A record is never cut:
rotation happens between writes. The same idea as the standard library's RotatingFileHandler, for files we append to
directly (JSONL records, the reviewer's stream log), not through `logging`."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable


class SizeCappedLog:

    def __init__(self, max_file_bytes: int, max_total_bytes: int):
        self._max_file_bytes, self._max_total_bytes = max_file_bytes, max_total_bytes

    def before_write(self, path: Path, family: str) -> None:
        """Call before appending to `path`. family: the glob that finds every file of this log in its folder."""
        if path.exists() and path.stat().st_size >= self._max_file_bytes:
            path.rename(_next_part(path))
        self._prune(path, path.parent.glob(family))

    def _prune(self, keep: Path, files: Iterable[Path]) -> None:
        oldest_first = sorted((p for p in files if p != keep), key=_age_key)
        total = sum(p.stat().st_size for p in oldest_first) + (keep.stat().st_size if keep.exists() else 0)
        for path in oldest_first:
            if total <= self._max_total_bytes:
                return
            total -= path.stat().st_size
            path.unlink(missing_ok=True)


def oldest_first(files: Iterable[Path]) -> list[Path]:
    """A log's files in the order they were written: by base name (a review log's day), then part number."""
    return sorted(files, key=_age_key)


def _age_key(path: Path) -> tuple[str, float]:
    """(base name, part number); the file still being written (no number) is the newest of its base. File times are
    too coarse to order parts written within milliseconds of each other."""
    base, _, number = path.stem.rpartition(".")
    if base and number.isdigit():
        return base, int(number)
    return path.stem, float("inf")


def _next_part(path: Path) -> Path:
    """One past the highest part number of this base (pruned low numbers are never reused, so the order holds)."""
    keys = [_age_key(p) for p in path.parent.glob(f"{path.stem}.*{path.suffix}")]
    highest = max((number for base, number in keys if base == path.stem and number != float("inf")), default=0)
    return path.with_name(f"{path.stem}.{int(highest) + 1}{path.suffix}")
