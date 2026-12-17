"""Saves temporary AWS keys in backend/.env. Never prints them.

Copy the whole Jenkins email, or save its attachment to Downloads, then run `make aws-keys` (macOS).
It tries the copied text first, then the files saved to Downloads in the last hour, newest first.
"""
import os
import re
import sys
import time
from pathlib import Path

NAMES = {
    "AWS_ACCESS_KEY_ID": r"(?:aws_access_key_id|AccessKeyId)",
    "AWS_SECRET_ACCESS_KEY": r"(?:aws_secret_access_key|SecretAccessKey)",
    "AWS_SESSION_TOKEN": r"(?:aws_session_token|SessionToken)",
}


def find_keys(text: str) -> dict[str, str]:
    found = {}
    for name, pattern in NAMES.items():
        match = re.search(pattern + r"[\"']?\s*[=:]?\s*[\"']?(?!aws_)([A-Za-z0-9/+=_-]{16,})", text, re.IGNORECASE)
        if match:
            found[name] = match.group(1)
    return found


def recent_downloads() -> list[Path]:
    files = [(f.stat().st_mtime, f) for f in (Path.home() / "Downloads").iterdir() if f.is_file() and f.stat().st_size < 100_000]
    return [f for changed, f in sorted(files, reverse=True) if time.time() - changed < 3600]


def main(env_file: Path) -> int:
    found, where = find_keys(sys.stdin.read()), "the copied text"
    if len(found) < len(NAMES):
        for file in recent_downloads():
            keys = find_keys(file.read_text(encoding="utf-8", errors="ignore").replace("\0", ""))
            if len(keys) == len(NAMES):
                found, where = keys, file.name
                break
    for name in NAMES:
        print(f"{name}: {'found' if name in found else 'NOT FOUND'}")
    if len(found) < len(NAMES):
        print("\nNothing was saved. Copy the whole email, or save its attachment to Downloads, then try again.")
        return 1

    source = env_file if env_file.exists() else env_file.with_name(".env.example")
    kept = [line for line in source.read_text().splitlines() if line.split("=")[0].replace("export ", "").strip() not in NAMES]
    env_file.touch(mode=0o600)
    os.chmod(env_file, 0o600)
    env_file.write_text("\n".join(kept + [f"{k}={v}" for k, v in found.items()]) + "\n")
    print(f"\nSaved from {where}. Now run: make test-ai")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parents[1] / ".env"))
