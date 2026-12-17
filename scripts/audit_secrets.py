"""Publication-oriented secret scan. Output contains paths/rules, never values."""
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".git", ".venv", ".n8n", "node_modules", "__pycache__", ".pytest_cache", "secrets"}
TEXT = {".py", ".ts", ".tsx", ".js", ".cjs", ".json", ".jsonl", ".md", ".txt", ".yml", ".yaml", ".log", ".html", ".toml", ".csv", ".sql", ".mmd"}
PATTERNS = {
    "nvidia_key": re.compile(r"nvapi-[A-Za-z0-9_-]{30,}"),
    "groq_key": re.compile(r"gsk_[A-Za-z0-9]{30,}"),
    "google_key": re.compile(r"AIza[A-Za-z0-9_-]{30,}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "generic_provider_key": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    "meta_access_token": re.compile(r"\bEAA[A-Za-z0-9]{70,}"),
    "credential_in_url": re.compile(r"(?:https?|postgres(?:ql)?|mysql|mongodb(?:\+srv)?)://[^\s:/@]+:[^\s/@]+@"),
}

SECRET_SETTING = re.compile(r"(?:_API_KEY|_ACCESS_TOKEN|_VERIFY_TOKEN|_REVIEWER_TOKEN|_APP_SECRET|_PASSWORD)$")
def scan() -> dict:
    findings = []
    scanned = 0
    paths = []
    for directory, folders, files in os.walk(ROOT):
        folders[:] = [name for name in folders if name not in EXCLUDED]
        paths.extend(Path(directory) / name for name in files)
    for p in paths:
        rel = p.relative_to(ROOT)
        if not p.is_file() or set(rel.parts) & EXCLUDED:
            continue
        if p.name.startswith(".env") and p.name != ".env.example":
            continue
        if p.suffix not in TEXT and p.name not in {".gitignore", ".env.example"}:
            continue
        content = p.read_text(encoding="utf8", errors="replace")
        scanned += 1
        if p.name == ".env.example":
            for line_number, line in enumerate(content.splitlines(), 1):
                key, separator, value = line.partition("=")
                if separator and SECRET_SETTING.search(key.strip()) and value.strip():
                    findings.append({"path": rel.as_posix(), "line": line_number,
                                     "rule": "credential_environment_example_must_be_empty"})
        for name, pattern in PATTERNS.items():
            for match in pattern.finditer(content):
                findings.append({"path":rel.as_posix(), "line":content[:match.start()].count("\n")+1, "rule":name})
    return {"scanned_files":scanned, "findings":findings,
            "scope":"Source, public reports, samples, logs outside excluded folders, env examples, frontend/dist.",
            "limitations":"Heuristic working-tree scan. Local .env and private runtime directories excluded. Scan staged blobs and commit history separately before publishing."}

if __name__ == "__main__":
    result = scan()
    (ROOT / "docs/security_scan.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
    print(json.dumps(result, indent=2))

