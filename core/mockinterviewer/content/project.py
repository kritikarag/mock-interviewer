"""Your own project: read a candidate's repository so the interviewer can question them on it.

The candidate gives the folder open in their editor, or a public Git link that is cloned (shallow) into the
tool's own data folder. The reader then:

- walks the project, skipping what an interviewer would never read: dependencies, build output, caches,
  lockfiles, binaries, huge files and anything that looks like a secret (.env files, private keys);
- picks the files that explain the project best (README, manifests, entry points, then the main source files)
  within a size budget, numbered by line so questions can point at exact lines;
- adds the recent commit history;
- blanks out values that look like credentials before any text reaches the model.

`ProjectReader` also backs the interviewer's read-only tools during the round: list, read and search, always
inside the project folder and never in skipped files.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "bower_components", "dist", "build", "out", "target", "bin", "obj",
    "venv", ".venv", "env", ".env", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".nox",
    ".next", ".nuxt", ".svelte-kit", ".turbo", ".parcel-cache", ".cache", "coverage", "htmlcov", ".idea", ".vscode",
    "vendor", ".gradle", ".terraform", "site-packages", "Pods", "DerivedData", ".dart_tool", "mock-interviews",
}
LOCKFILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "Cargo.lock", "poetry.lock", "Pipfile.lock",
    "uv.lock", "go.sum", "composer.lock", "Gemfile.lock", "mix.lock", "pubspec.lock", "packages.lock.json",
}
SECRET_NAME = re.compile(
    r"(^\.env($|\.)|\.pem$|\.key$|\.p12$|\.pfx$|\.keystore$|\.jks$|^id_(rsa|dsa|ecdsa|ed25519)|credentials|"
    r"secrets?\.(json|ya?ml|toml|ini)$|\.npmrc$|\.pypirc$|\.netrc$)", re.I)
BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff", ".psd", ".svgz", ".pdf", ".zip", ".gz", ".tgz",
    ".bz2", ".xz", ".7z", ".rar", ".jar", ".war", ".class", ".so", ".dylib", ".dll", ".exe", ".o", ".a", ".lib",
    ".pyc", ".pyo", ".whl", ".mp3", ".mp4", ".mov", ".avi", ".wav", ".flac", ".ogg", ".webm", ".ttf", ".otf",
    ".woff", ".woff2", ".eot", ".db", ".sqlite", ".sqlite3", ".parquet", ".feather", ".h5", ".pkl", ".pt", ".onnx",
    ".bin", ".npy", ".npz", ".vsix", ".min.js", ".map", ".lockb",
}
CODE_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin",
    ".scala": "Scala", ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++", ".hpp": "C++", ".cs": "C#",
    ".rb": "Ruby", ".php": "PHP", ".swift": "Swift", ".m": "Objective-C", ".dart": "Dart", ".ex": "Elixir",
    ".exs": "Elixir", ".clj": "Clojure", ".hs": "Haskell", ".lua": "Lua", ".r": "R", ".jl": "Julia",
    ".sql": "SQL", ".sh": "Shell", ".vue": "Vue", ".svelte": "Svelte", ".ipynb": "Notebook", ".cls": "Apex",
    ".tf": "Terraform", ".sol": "Solidity",
}
MANIFESTS = {
    "package.json", "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Cargo.toml", "go.mod", "pom.xml",
    "build.gradle", "build.gradle.kts", "Gemfile", "composer.json", "Dockerfile", "docker-compose.yml",
    "docker-compose.yaml", "compose.yaml", "Makefile", "CMakeLists.txt", "tsconfig.json", "pubspec.yaml", "mix.exs",
    "serverless.yml", "app.yaml", "Procfile", "vercel.json", "netlify.toml", "sfdx-project.json",
}
ENTRY_STEMS = {"main", "app", "index", "server", "cli", "__main__", "manage", "wsgi", "asgi", "routes", "api",
               "handler", "lambda_function", "program", "startup", "extension"}
MAX_FILE_BYTES = 300_000
PICK_FILES = 40
PICK_CHARS = 100_000
PER_FILE_CHARS = 6_000      # READMEs, configs, docs, tests
CODE_FILE_CHARS = 18_000    # main source files: long enough that the planner sees whole modules
MAX_LISTED = 400
GIT_HOSTS = ("github.com", "gitlab.com", "bitbucket.org")
REPO_URL = re.compile(r"^https://(github\.com|gitlab\.com|bitbucket\.org)/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(\.git)?/?$")

# Values that look like credentials are blanked before any text reaches the model.
_SECRET_VALUE = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
]
_SECRET_ASSIGN = re.compile(
    r"""(?i)((?:api[_-]?key|secret|token|passw(?:or)?d|pwd|private[_-]?key|access[_-]?key|client[_-]?secret)\w*"""
    r"""["']?\s*[:=]\s*)(["'])([^"'\n]{6,})\2""")


class ProjectError(Exception):
    pass


def redact(text: str) -> str:
    for pat in _SECRET_VALUE:
        text = pat.sub("[redacted]", text)
    return _SECRET_ASSIGN.sub(lambda m: f"{m.group(1)}{m.group(2)}[redacted]{m.group(2)}", text)


def _git(cwd: Path | None, *args: str, timeout: int = 30) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def resolve_source(source: str, data_dir: Path) -> tuple[Path, str]:
    """The project folder for a local path or a public Git link, and a short display name.

    Links are cloned shallowly into data_dir/projects (and refreshed if already there). Only https links to
    GitHub, GitLab or Bitbucket are accepted, and git never asks for a password: private repositories should
    be opened in the editor instead.
    """
    source = (source or "").strip()
    if not source:
        raise ProjectError("Pick the folder open in VS Code, or paste a link to a public repository.")
    if source.startswith(("http://", "https://", "git@")):
        m = REPO_URL.match(source)
        if not m:
            raise ProjectError("Use a link like https://github.com/owner/repo (GitHub, GitLab or Bitbucket).")
        host, owner, repo = m.group(1), m.group(2), m.group(3)
        url = f"https://{host}/{owner}/{repo}.git"
        key = hashlib.sha1(url.lower().encode()).hexdigest()[:8]
        dest = data_dir / "projects" / f"{owner}-{repo}-{key}"
        if (dest / ".git").exists():
            _git(dest, "pull", "--ff-only", "--depth", "50", timeout=120)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if _git(None, "clone", "--depth", "50", "--single-branch", url, str(dest), timeout=180) is None:
                raise ProjectError(f"Couldn't download {owner}/{repo}. Check the link, and that the repository is "
                                   "public. For a private one, open it in VS Code and pick \"The folder open in VS Code\".")
        return dest, f"{owner}/{repo}"
    root = Path(source).expanduser()
    if not root.is_dir():
        raise ProjectError(f"Couldn't find the folder {source}.")
    return root.resolve(), root.resolve().name


def _skipped_file(rel: PurePosixPath, size: int) -> bool:
    name = rel.name
    if name in LOCKFILES or SECRET_NAME.search(name) or size > MAX_FILE_BYTES:
        return True
    low = name.lower()
    return any(low.endswith(ext) for ext in BINARY_EXT)


def _looks_binary(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return b"\0" in f.read(4096)
    except OSError:
        return True


@dataclass
class ProjectScan:
    root: Path
    name: str
    files: list[str] = field(default_factory=list)          # every readable file, posix paths relative to root
    skipped: int = 0                                         # files left out (secrets, binaries, generated, huge)
    languages: dict[str, int] = field(default_factory=dict)  # lines of code per language
    lines: int = 0
    picked: list[str] = field(default_factory=list)          # files shown in full to the planner
    history: str = ""
    line_counts: dict[str, int] = field(default_factory=dict)


class ProjectReader:
    """Read-only access to a candidate's project, used to plan the round and by the interviewer's tools."""

    def __init__(self, root: Path, name: str = ""):
        self.root = Path(root).resolve()
        self.name = name or self.root.name
        self._scan: ProjectScan | None = None

    # ---- walking --------------------------------------------------------------
    def scan(self) -> ProjectScan:
        if self._scan:
            return self._scan
        s = ProjectScan(self.root, self.name)
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")
                                 and not (d.startswith(".") and d not in {".github"}))
            for fn in sorted(filenames):
                p = Path(dirpath) / fn
                try:
                    if p.is_symlink() or not p.is_file():
                        continue
                    size = p.stat().st_size
                except OSError:
                    continue
                rel = PurePosixPath(p.relative_to(self.root).as_posix())
                if _skipped_file(rel, size) or _looks_binary(p):
                    s.skipped += 1
                    continue
                s.files.append(str(rel))
                try:
                    n = p.read_text(encoding="utf-8", errors="replace").count("\n") + 1
                except OSError:
                    n = 0
                s.line_counts[str(rel)] = n
                lang = CODE_EXT.get(rel.suffix.lower())
                if lang:
                    s.languages[lang] = s.languages.get(lang, 0) + n
                    s.lines += n
        s.picked = self._pick(s)
        log = _git(self.root, "log", "-n", "40", "--date=short", "--pretty=format:%h %ad %s")
        s.history = redact(log or "")
        self._scan = s
        return s

    def _score(self, rel: str, s: ProjectScan) -> float:
        p = PurePosixPath(rel)
        depth = len(p.parts) - 1
        stem, low = p.stem.lower(), p.name.lower()
        if depth == 0 and low.startswith("readme"):
            return 1000
        if p.name in MANIFESTS:
            return 500 - depth * 20
        is_test = bool(re.search(r"(^|/)(tests?|spec|__tests__)(/|$)|(^test_|_test\.|\.test\.|\.spec\.)", rel.lower()))
        if p.suffix.lower() in CODE_EXT:
            base = 300 if stem in ENTRY_STEMS else 200
            if is_test:
                base = 90
            size = s.line_counts.get(rel, 0)
            return base - depth * 12 + min(size, 400) / 20
        if low.startswith("readme") or p.suffix.lower() in {".md", ".rst"}:
            return 120 - depth * 10
        if p.suffix.lower() in {".yml", ".yaml", ".toml", ".json", ".ini", ".cfg"}:
            return (110 if ".github" in p.parts else 60) - depth * 10
        return 20 - depth

    def _pick(self, s: ProjectScan) -> list[str]:
        ranked = sorted(s.files, key=lambda r: (-self._score(r, s), r))
        out, total = [], 0
        for rel in ranked:
            if len(out) >= PICK_FILES or total >= PICK_CHARS:
                break
            try:
                size = min((self.root / rel).stat().st_size + s.line_counts.get(rel, 0) * 6, self._budget_for(rel, s))
            except OSError:
                continue
            out.append(rel)
            total += size
        return out

    def _budget_for(self, rel: str, s: ProjectScan) -> int:
        is_code = PurePosixPath(rel).suffix.lower() in CODE_EXT
        return CODE_FILE_CHARS if is_code and self._score(rel, s) >= 150 else PER_FILE_CHARS

    # ---- reading (also the interviewer's tools) -------------------------------
    def path(self, rel: str) -> Path:
        rel = (rel or "").strip().replace("\\", "/").lstrip("/")
        if not rel:
            raise ProjectError("Give a file path relative to the project root.")
        p = (self.root / rel).resolve()
        try:
            p.relative_to(self.root)
        except ValueError:
            raise ProjectError(f"'{rel}' is outside the project.") from None
        rp = PurePosixPath(p.relative_to(self.root).as_posix())
        if any(part in SKIP_DIRS for part in rp.parts[:-1]) or SECRET_NAME.search(rp.name):
            raise ProjectError(f"'{rel}' is skipped (dependencies, build output or a secrets file).")
        if not p.is_file():
            raise ProjectError(f"No file '{rel}'. Call list_project_files to see the files.")
        return p

    def read(self, rel: str, start: int = 1, end: int | None = None, limit: int = 12_000) -> str:
        p = self.path(rel)
        try:
            if p.stat().st_size > MAX_FILE_BYTES or _looks_binary(p):
                raise ProjectError(f"'{rel}' is binary or too large to read.")
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as e:
            raise ProjectError(f"Couldn't read '{rel}': {e}") from None
        start = max(1, int(start or 1))
        end = min(len(lines), int(end)) if end else len(lines)
        body = "\n".join(f"{i:5} {lines[i - 1]}" for i in range(start, end + 1))
        body = redact(body)
        if len(body) > limit:
            body = body[:limit] + f"\n... (cut; read a smaller range with start and end, the file has {len(lines)} lines)"
        return body

    def search(self, text: str, limit: int = 40) -> str:
        """Lines containing `text` (case-insensitive), across the project's readable files."""
        text = (text or "").strip()
        if len(text) < 2:
            raise ProjectError("Search for at least 2 characters.")
        needle, hits = text.lower(), []
        for rel in self.scan().files:
            try:
                for i, line in enumerate((self.root / rel).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if needle in line.lower():
                        hits.append(f"{rel}:{i}: {line.strip()[:200]}")
                        if len(hits) >= limit:
                            return redact("\n".join(hits)) + f"\n... (first {limit} matches)"
            except OSError:
                continue
        return redact("\n".join(hits)) if hits else f"No lines contain '{text}'."

    def listing(self) -> str:
        s = self.scan()
        shown = s.files[:MAX_LISTED]
        more = f"\n... and {len(s.files) - MAX_LISTED} more files" if len(s.files) > MAX_LISTED else ""
        return "\n".join(f"{r} ({s.line_counts.get(r, 0)} lines)" for r in shown) + more

    def line_count(self, rel: str) -> int:
        return self.scan().line_counts.get(rel.strip().replace("\\", "/").lstrip("/"), 0)

    # ---- the planner's view ---------------------------------------------------
    def digest(self) -> str:
        s = self.scan()
        if not s.files:
            raise ProjectError("That folder has no source files to read (only dependencies, build output or binaries).")
        langs = ", ".join(f"{k} ({v} lines)" for k, v in sorted(s.languages.items(), key=lambda kv: -kv[1])[:8])
        parts = [
            f"Project: {s.name}",
            f"Files: {len(s.files)} readable ({s.skipped} skipped: dependencies, build output, binaries, lockfiles, "
            f"secrets). Code: {s.lines} lines. Languages: {langs or 'none detected'}.",
            "",
            "All files (path, lines):",
            self.listing(),
            "",
            "Recent commits (newest first):",
            s.history.strip() or "(no git history)",
            "",
            f"The {len(s.picked)} most informative files, with line numbers:",
        ]
        for rel in s.picked:
            body = self.read(rel, limit=self._budget_for(rel, s))
            parts += [f'<file path="{rel}" lines="{s.line_counts.get(rel, 0)}">', body, "</file>"]
        return "\n".join(parts)

    def stats(self) -> dict:
        s = self.scan()
        return {"name": s.name, "files": len(s.files), "skipped": s.skipped, "lines": s.lines,
                "languages": sorted(s.languages, key=lambda k: -s.languages[k])[:5],
                "commits": len([l for l in s.history.splitlines() if l.strip()])}
