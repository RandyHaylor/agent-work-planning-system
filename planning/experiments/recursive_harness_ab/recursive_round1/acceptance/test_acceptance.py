"""Hidden acceptance tests for the wordcount project (written before any run; never shown to either arm).

Run by run_acceptance.py with WC_CMD (JSON list: how to call the tool) and WC_PY (the venv's python) set.
Tolerant of layout: it checks numbers and word/count pairs, not exact formatting.
"""
import json
import os
import re
import subprocess

import pytest

CMD = json.loads(os.environ.get("WC_CMD", '["wcount"]'))
PY = os.environ.get("WC_PY", "python3")


def run(args, stdin_text=None, cwd=None):
    return subprocess.run(CMD + list(args), input=stdin_text, capture_output=True, text=True, timeout=30, cwd=cwd)


def pairs(output):
    """(word, count) pairs from lines that are a word then a number."""
    found = []
    for line in output.splitlines():
        m = re.match(r"^\s*([A-Za-z']+)\s*[:\-=\t ]\s*(\d+)\s*$", line)
        if m:
            found.append((m.group(1), int(m.group(2))))
    return found


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    return p


def test_total_words_single_file(tmp_path):
    f = write(tmp_path, "a.txt", "one two three\nfour five six seven\n")
    r = run([str(f)])
    assert r.returncode == 0
    assert re.search(r"\b7\b", r.stdout)


def test_ignore_case(tmp_path):
    f = write(tmp_path, "a.txt", "The the THE cat\n")
    r = run([str(f)])
    assert ("the", 3) in [(w.lower(), c) for w, c in pairs(r.stdout)]


def test_apostrophe_is_part_of_word(tmp_path):
    f = write(tmp_path, "a.txt", "don't don't stop\n")
    r = run([str(f)])
    assert ("don't", 2) in [(w.lower(), c) for w, c in pairs(r.stdout)]
    assert re.search(r"\b3\b", r.stdout)


def test_digits_separate_and_do_not_count(tmp_path):
    f = write(tmp_path, "a.txt", "abc123def 42 abc\n")
    r = run([str(f)])
    got = dict((w.lower(), c) for w, c in pairs(r.stdout))
    assert got.get("abc") == 2 and got.get("def") == 1
    assert "42" not in [w for w, _ in pairs(r.stdout)]
    assert re.search(r"\b3\b", r.stdout)


def _ranked_text():
    words = [("alpha", 12), ("bravo", 11), ("charlie", 10), ("delta", 9), ("echo", 8), ("foxtrot", 7),
             ("golf", 6), ("hotel", 5), ("india", 4), ("juliet", 3), ("kilo", 2), ("lima", 1)]
    return " ".join(" ".join([w] * n) for w, n in words) + "\n"


def test_top_ten_by_default(tmp_path):
    f = write(tmp_path, "a.txt", _ranked_text())
    r = run([str(f)])
    shown = [w.lower() for w, _ in pairs(r.stdout)]
    assert "juliet" in shown
    assert "kilo" not in shown and "lima" not in shown


def test_most_common_first(tmp_path):
    f = write(tmp_path, "a.txt", _ranked_text())
    r = run([str(f)])
    shown = [w.lower() for w, _ in pairs(r.stdout)]
    order = [w for w in shown if w in {"alpha", "bravo", "charlie", "delta"}]
    assert order[:4] == ["alpha", "bravo", "charlie", "delta"]


def test_top_option(tmp_path):
    f = write(tmp_path, "a.txt", _ranked_text())
    r = run(["--top", "3", str(f)])
    shown = [w.lower() for w, _ in pairs(r.stdout)]
    assert {"alpha", "bravo", "charlie"} <= set(shown)
    assert "delta" not in shown


def test_reads_stdin_without_files():
    r = run([], stdin_text="red red blue\n")
    assert r.returncode == 0
    assert ("red", 2) in [(w.lower(), c) for w, c in pairs(r.stdout)]


def test_total_line_for_several_files(tmp_path):
    a = write(tmp_path, "a.txt", "one two three\n")
    b = write(tmp_path, "b.txt", "four five six seven eight\n")
    r = run([str(a), str(b)])
    assert r.returncode == 0
    total_lines = [l for l in r.stdout.splitlines() if re.search(r"total", l, re.I)]
    assert total_lines and re.search(r"\b8\b", " ".join(total_lines))


def test_unreadable_file_exits_1(tmp_path):
    r = run([str(tmp_path / "missing.txt")])
    assert r.returncode == 1
    assert (r.stderr + r.stdout).strip()


def test_entry_point_wcount_installed():
    assert CMD == ["wcount"] or os.path.basename(CMD[0]) == "wcount"


def test_package_importable():
    r = subprocess.run([PY, "-c", "import wordcount"], capture_output=True, text=True)
    assert r.returncode == 0
