"""Path sandbox: the agent can only read inside the challenge folder.

Tools take paths from the model, and the model's input is ultimately shaped by
text it read (code comments, test output). Treat every path from the model as
untrusted: resolve it, then check it's still inside the allowed root. This
blocks `../../.ssh/id_rsa` and symlink tricks.
"""
from __future__ import annotations

from pathlib import Path

TEXT_SUFFIXES = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".cpp", ".cc", ".c", ".h", ".hpp", ".java", ".go", ".rs",
    ".rb", ".kt", ".swift", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".cfg", ".ini", ".sh",
    ".html", ".css", ".sql", ".mk", "",
}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "build", "dist", ".pytest_cache"}
MAX_FILE_BYTES = 200_000


class SandboxError(Exception):
    pass


class Sandbox:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def resolve(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise SandboxError(f"'{rel}' is outside the challenge folder")
        return p

    def read(self, rel: str) -> str:
        p = self.resolve(rel)
        if not p.is_file():
            raise SandboxError(f"'{rel}' is not a file")
        if p.stat().st_size > MAX_FILE_BYTES:
            raise SandboxError(f"'{rel}' is too large to read")
        return p.read_text(encoding="utf-8", errors="replace")

    def list_files(self) -> list[str]:
        out = []
        for p in sorted(self.root.rglob("*")):
            if any(part in SKIP_DIRS for part in p.relative_to(self.root).parts):
                continue
            if p.is_file() and p.suffix in TEXT_SUFFIXES and p.stat().st_size <= MAX_FILE_BYTES:
                out.append(str(p.relative_to(self.root)))
        return out
