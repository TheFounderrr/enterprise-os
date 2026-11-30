"""Check public example settings and local ignore rules without printing values."""

from pathlib import Path
import re
import subprocess

BASE = {
    "POSTGRES_DB": "enterprise", "APP_ENV": "development", "POSTGRES_USER": "enterprise",
    "POSTGRES_PORT": "5432", "WEB_PORT": "3000", "APP_ORIGIN": "http://localhost:3000",
    "COOKIE_SECURE": "false", "APP_DEBUG": "false", "DEMO_SEED": "false", "SMTP_PORT": "587",
    "ALLOWED_ORIGINS": "https://workspace.example.invalid", "TRUSTED_HOSTS": "workspace.example.invalid",
    "TRUSTED_PROXIES": "192.0.2.10/32", "CLAMD_LOCAL_PORT": "3310",
}
LOCAL_FILES = (
    ".env", ".env.production", "backend/.env", "frontend/.env.local", ".local/dev.env",
    ".local/demo-credentials.txt", ".pgpass", ".npmrc", ".pypirc", "secrets/key.txt",
    "credentials.json", "tls.key", "backup/example.dump",
)

for number, line in enumerate(Path(".env.example").read_text(encoding="utf-8").splitlines(), 1):
    match = re.fullmatch(r"\s*(?:#\s*)?(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
    if line.strip() and not line.lstrip().startswith("#") and not match:
        raise SystemExit(f".env.example:{number} has an invalid assignment.")
    if match and match[2] not in ("", BASE.get(match[1])):
        raise SystemExit(f".env.example:{number} has a non-placeholder assignment.")

for path in LOCAL_FILES:
    ignored = subprocess.run(["git", "check-ignore", "--quiet", "--no-index", "--", path], check=False)
    if ignored.returncode:
        raise SystemExit(f"Sensitive local path is not ignored: {path}")
tracked = subprocess.check_output(["git", "ls-files", "-ci", "--exclude-standard", "-z"])
if tracked:
    raise SystemExit("The Git index contains ignored files. Inspect git ls-files -ci --exclude-standard locally.")
print("Example configuration and local ignore rules verified.")
