"""Stop private details from reaching this public repository.

Scans every file git would publish. Put your own words to block, one per line, in
.private-words (git ignores that file).
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = {
    "access key or token": r"\b(gh[pousr]_\w{20,}|github_pat_\w{20,}|sk-[\w-]{20,}|AKIA[0-9A-Z]{16})",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "scheduled task or session id": r"\b(trig|cse|session)_[0-9A-Za-z]{16,}",
    "email address": r"[\w.+-]+@(?!users\.noreply\.github\.com)[\w-]+\.(com|org|net|edu|ca|io|hk)\b",
    "artifact address": r"claude\.ai/(code/)?artifact/\w+",
    "home folder with a name": r"(/Users/|/home/|C:\\+Users\\+)(?!YOU\b)[A-Za-z][\w.-]+",
}
NEVER = re.compile(r"(\.jsonl|claude_desktop_config\.json.*|\.env.*|CLAUDE\.local\.md|\.private-words)$")


def main():
    listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT,
                            capture_output=True, check=True).stdout.decode().split("\0")
    words = ROOT / ".private-words"
    own = [w.strip() for w in words.read_text(encoding="utf-8").splitlines() if w.strip()] if words.exists() else []
    rules = {**RULES, **({"word in .private-words": "|".join(map(re.escape, own))} if own else {})}
    found = []
    for name in filter(None, listed):
        path = ROOT / name
        if NEVER.search(name):
            found.append(f"{name}: this file must not be published")
        if not path.is_file() or path.suffix == ".png":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for label, pattern in rules.items():
                # Show where, not what, so the detail is not printed in public logs.
                if re.search(pattern, line, re.I if label.startswith("word") else 0):
                    found.append(f"{name}:{number}: {label}")
    print("\n".join(found) or "No private details found. Look at any new picture yourself: pictures are not read.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
