import json
import os
import re
import urllib.request
from itertools import zip_longest
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWNER = "ArnabHira03"
REPOS = {
    "steady": "Steady",
    "rem": "rem",
    "historian": "git-repository-historian",
    "bluff": "Bluff_online",
    "pinpoint": "pinpoint",
}
EACH, TOTAL, FEWEST = 40, 60, 4

SKIPPED_KINDS = {"chore", "docs", "doc", "test", "tests", "ci", "build", "style", "revert", "wip"}
KIND = re.compile(r"^([a-z]+)(\([^)]*\))?!?:\s*", re.I)
PHASE = re.compile(r"^(design )?phase \w+( \w+)?:\s*|^v\d+\s+|^analytics:\s*", re.I)
ROUTINE = re.compile(r"^(merge|revert|bump|wip|update readme|rename to)\b", re.I)
SENSITIVE = re.compile(
    r"secur|vulnerab|exploit|\bcve\b|passw|secret|token|credential|api.?key|private|leak|inject|\bauth|bypass|saniti|xss|csrf|redact",
    re.I,
)
TECHNICAL = re.compile(r"[/\\@{}<>`$|#_]|\w- |\b[mv]\d\b|https?:|\.\w{2,}|\d+\.\d+|\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b", re.I)


def clean(subject):
    text = subject.strip()
    if ROUTINE.search(text) or SENSITIVE.search(text):
        return None
    kind = KIND.match(text)
    if kind:
        if kind[1].lower() in SKIPPED_KINDS:
            return None
        text = text[kind.end():]
    text = PHASE.sub("", text)
    text = re.sub(r"\s*\([^)]*\)$|;\s*docs\b.*$", "", text)
    text = re.sub(r"\s+", " ", text).strip(" .;")
    if ROUTINE.search(text) or TECHNICAL.search(text) or not text.isascii() or not 10 <= len(text) <= 76:
        return None
    return text


def fetch(repo):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-river"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    url = f"https://api.github.com/repos/{OWNER}/{repo}/commits?per_page=100"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as reply:
        return json.load(reply)


def subjects(commits):
    seen, kept = set(), []
    for commit in commits:
        if len(commit["parents"]) > 1 or (commit.get("author") or {}).get("login") != OWNER:
            continue
        text = clean(commit["commit"]["message"].split("\n")[0])
        if text and text.lower() not in seen:
            seen.add(text.lower())
            kept.append(text)
    return kept[:EACH]


def main():
    found = {key: subjects(fetch(repo)) for key, repo in REPOS.items()}
    thin = [key for key, kept in found.items() if len(kept) < FEWEST]
    if thin:
        raise SystemExit(f"too few usable commits in {', '.join(thin)}, keeping the current art")
    words = HERE / "words.txt"
    own = [line.strip() for line in words.read_text().splitlines() if line.strip()] if words.exists() else []
    mixed = [text for row in zip_longest(*found.values()) for text in row if text]
    river = list(dict.fromkeys(own + mixed))[:TOTAL]
    (HERE / "commits.json").write_text(json.dumps({"river": river, **found}, indent=1) + "\n")
    print(f"river {len(river)}, " + ", ".join(f"{key} {len(kept)}" for key, kept in found.items()))


if __name__ == "__main__":
    main()
