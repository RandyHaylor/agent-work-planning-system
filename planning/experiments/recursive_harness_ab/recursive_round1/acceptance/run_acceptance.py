"""Run the hidden acceptance tests against a built repo: copy main, fresh venv, pip install -e ., pytest.
Usage: python3 run_acceptance.py REPO OUT_JSON
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sh(cmd, cwd=None, timeout=600):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def main(repo: str, out: str) -> None:
    result = {"repo": repo}
    tmp = Path(tempfile.mkdtemp(prefix="wc-accept-"))
    src = tmp / "src"
    r = sh(["git", "clone", "-q", "--branch", "main", repo, str(src)])
    if r.returncode != 0:
        r = sh(["git", "clone", "-q", repo, str(src)])
    result["clone_ok"] = r.returncode == 0
    venv = tmp / "venv"
    sh([sys.executable, "-m", "venv", str(venv)])
    py, pip = venv / "bin" / "python", venv / "bin" / "pip"
    sh([str(pip), "install", "-q", "pytest", "setuptools", "wheel"])
    inst = sh([str(pip), "install", "-q", "-e", str(src)])
    result["install_ok"] = inst.returncode == 0
    result["install_err"] = inst.stderr[-800:]
    wcount = venv / "bin" / "wcount"
    if wcount.exists():
        cmd = [str(wcount)]
    else:
        cmd = [str(py), "-m", "wordcount"]
    result["cmd"] = "wcount" if wcount.exists() else "python -m wordcount"
    env_cmd = json.dumps(["wcount"] if wcount.exists() else cmd)
    import os
    env = {**os.environ, "WC_CMD": env_cmd, "WC_PY": str(py),
           "PATH": f"{venv / 'bin'}:{os.environ['PATH']}", "PYTHONPATH": str(src)}
    junit = tmp / "junit.xml"
    t = subprocess.run([str(py), "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={junit}",
                        str(HERE / "test_acceptance.py")], capture_output=True, text=True, env=env, cwd=tmp, timeout=600)
    import xml.etree.ElementTree as ET
    cases = {}
    if junit.exists():
        for tc in ET.parse(junit).iter("testcase"):
            cases[tc.get("name")] = not any(ch.tag in ("failure", "error", "skipped") for ch in tc)
    result["cases"] = cases
    result["passed"] = sum(cases.values())
    result["total"] = 12
    result["pass_rate"] = round(result["passed"] / 12, 3)
    # the repo's own tests
    own = subprocess.run([str(py), "-m", "pytest", "-q", "-p", "no:cacheprovider"], capture_output=True, text=True,
                         env=env, cwd=src, timeout=600)
    result["own_tests_exit"] = own.returncode
    result["own_tests_tail"] = own.stdout[-400:]
    Path(out).write_text(json.dumps(result, indent=2))
    shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({k: result[k] for k in ("passed", "total", "own_tests_exit", "cmd")}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
