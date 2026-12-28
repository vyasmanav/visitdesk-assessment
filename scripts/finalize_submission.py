"""Publish the two mock assessment traces and package the project with their review URLs."""

import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlparse
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def package(trace_dir, destination):
    links = json.loads((trace_dir / "langsmith-links.json").read_text())
    if (
        set(links) != {"success", "failure"}
        or not all(
            urlparse(url).scheme == "https" and urlparse(url).hostname
            for url in links.values()
        )
        or links["success"] == links["failure"]
    ):
        raise ValueError("Two distinct hosted review links are required.")
    roots = ["README.md", ".gitignore", "requirements.txt", "compose.yaml", "demo.mp4"]
    files = [ROOT / name for name in roots]
    for name in ("data", "docs", "evidence", "scripts", "tests", "visitdesk"):
        files.extend(
            f
            for f in (ROOT / name).rglob("*")
            if f.is_file()
            and "__pycache__" not in f.parts
            and f.suffix
            in {".py", ".json", ".sql", ".js", ".jsonl", ".pdf", ".md", ".html"}
            and f.parent != ROOT / "evidence/traces"
        )
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "submission.zip"
        with ZipFile(staged, "w", ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, "VisitDesk/" + path.relative_to(ROOT).as_posix())
            for name in ("success.json", "failure.json", "langsmith-links.json"):
                archive.write(trace_dir / name, "VisitDesk/evidence/traces/" + name)
        with ZipFile(staged) as archive:
            if archive.testzip():
                raise RuntimeError("Archive check failed.")
        staged.replace(destination)


def main():
    env = os.environ.copy()
    if not (env.get("LANGSMITH_API_KEY") or env.get("LANGCHAIN_API_KEY")):
        key = getpass.getpass("Enter your LangSmith API key (hidden): ").strip()
        if not key:
            raise SystemExit("A LangSmith API key is required to publish review links.")
        env["LANGSMITH_API_KEY"] = key
    trace_dir = ROOT / "evidence/traces"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/traces.py"),
            "--hosted",
            "--share",
            "--out",
            str(trace_dir),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    destination = ROOT.parent / "VisitDesk-Final-Submission.zip"
    package(trace_dir, destination)
    print(f"Submission archive with both hosted links: {destination}")


if __name__ == "__main__":
    main()
