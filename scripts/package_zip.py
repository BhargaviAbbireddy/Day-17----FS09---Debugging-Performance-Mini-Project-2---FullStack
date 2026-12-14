from __future__ import annotations

"""Bundle Day 17 source code, screenshots, and final DOCX report into a clean ZIP archive."""

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_ZIP = ROOT / "deliverables" / "Day17_FS09_Code_And_Document.zip"

EXCLUDE_DIRS = {
    ".venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".git",
    ".tmp-chrome-profile",
    "dist",
}

EXCLUDE_EXTS = {".pyc", ".zip", ".db", ".sqlite"}


def build_zip() -> Path:
    OUT_ZIP.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT)
            if path.name.startswith("~$"):
                continue
            if rel.as_posix() in {
                "Day17_FS09_Debugging_Performance_MiniProject2.docx",
                "Day17_FS09_Final_Submission.docx",
            }:
                continue
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            if path.suffix.lower() in EXCLUDE_EXTS:
                continue
            zf.write(path, arcname=rel.as_posix())
    print(f"Created zip bundle: {OUT_ZIP} ({OUT_ZIP.stat().st_size // 1024} KB)")
    return OUT_ZIP


if __name__ == "__main__":
    build_zip()
