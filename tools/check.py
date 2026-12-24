import re
import sys
from pathlib import Path
from xml.etree import ElementTree

from gather import REPOS

SMALLEST, LARGEST = 8_000, 1_500_000
BAD = re.compile(r'<script|href="(?!#)|\b(?:nan|inf)\b')


def faults(folder):
    names = ["hero", *REPOS, *(f"{key}-banner" for key in REPOS)]
    wanted = {f"{name}-{theme}.svg" for name in names for theme in ("light", "dark")}
    found = {path.name for path in folder.glob("*.svg")}
    if found != wanted:
        yield f"expected {len(wanted)} images, difference: {sorted(found ^ wanted)}"
    for name in sorted(found & wanted):
        text = (folder / name).read_text()
        if not SMALLEST < len(text) < LARGEST:
            yield f"{name} is {len(text)} bytes"
        markup = re.sub(r">[^<]*<", "><", re.sub(r"<style>.*?</style>", "", text, flags=re.S))
        bad = BAD.search(markup)
        if bad:
            yield f"{name} contains {bad[0]}"
        try:
            ElementTree.fromstring(text)
        except ElementTree.ParseError as problem:
            yield f"{name} is not valid: {problem}"


problems = list(faults(Path(sys.argv[1])))
print("\n".join(problems) or "all images are valid")
sys.exit(bool(problems))
