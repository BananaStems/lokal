#!/usr/bin/env python3
"""Trim each skill's frontmatter description to its first sentence.

Only the description loads into every prompt; the body loads when the skill triggers.
The first sentence is enough for the model to pick the skill. Idempotent. Only the
description value changes: the body and every other frontmatter field stay byte-for-byte.
Re-sync workflow: re-copy skills from upstream, then run this again.

Usage: python3 scripts/trim-skill-descriptions.py [skills_dir] [--descriptions file.tsv]   (default: skills/)
--descriptions: after trimming, set the description of each `name<TAB>description` line in the file.
"""
import json, re, sys, pathlib, yaml

_ABBR = {"e.g", "i.e", "vs", "etc", "resp", "incl", "approx", "cf", "al", "no", "inc", "st"}
_DESC_BLOCK = re.compile(r"^description:.*(?:\n[ \t].*)*", re.M)  # the key line plus any folded continuation

def first_sentence(text):
    text = " ".join(text.split())  # collapse folded/multi-line whitespace
    for m in re.finditer(r"\. ", text):
        head = text[:m.start()]
        last = re.split(r"[\s(]", head)[-1].rstrip(".").lower()
        if last in _ABBR or re.fullmatch(r"[a-z]", last):  # abbreviation or single initial: not a boundary
            continue
        return head + "."
    return text  # no boundary: keep the whole thing

def split_frontmatter(src):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", src, re.S)
    if not m:
        raise ValueError("no frontmatter")
    return m.group(1), m.group(2)

def trim_frontmatter(fm):
    """Return fm with only the description value trimmed; all other keys untouched."""
    meta = yaml.safe_load(fm)
    new_desc = first_sentence(meta["description"])
    new_fm, n = _DESC_BLOCK.subn(lambda _: "description: " + json.dumps(new_desc, ensure_ascii=False), fm)
    if n != 1:
        raise ValueError(f"expected one description block, found {n}")
    after = yaml.safe_load(new_fm)  # must still parse, keep every key, change only the description
    if set(after) != set(meta) or after["description"] != new_desc:
        raise ValueError("rewrite changed a field other than description")
    return new_fm, len(meta["description"]), len(new_desc)

def trim_file(path):
    src = path.read_text()
    fm, body = split_frontmatter(src)
    new_fm, before, after = trim_frontmatter(fm)
    out = f"---\n{new_fm}\n---\n{body}"
    if out != src:
        path.write_text(out)
    return before, after

def apply_descriptions(root, tsv):
    """Set the description of root/<name>/SKILL.md for each name<TAB>description line; returns how many were set."""
    n = 0
    for line in pathlib.Path(tsv).read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, desc = line.split("\t", 1)
        path = root / name / "SKILL.md"
        if not path.is_file():
            continue  # a skill missing upstream is skipped, not fatal
        fm, body = split_frontmatter(path.read_text())
        new_fm, k = _DESC_BLOCK.subn(lambda _: "description: " + json.dumps(desc, ensure_ascii=False), fm)
        if k != 1 or yaml.safe_load(new_fm)["description"] != desc:
            raise ValueError(f"{path}: could not set the description")
        path.write_text(f"---\n{new_fm}\n---\n{body}")
        n += 1
    return n

def _self_check():
    assert first_sentence("One two three. Four five.") == "One two three."
    assert first_sentence("Uses e.g. tools and more. Second.") == "Uses e.g. tools and more."
    assert first_sentence("Covers CVE-2021-34527 for RCE. Second.") == "Covers CVE-2021-34527 for RCE."
    assert first_sentence("Escalate to NT AUTHORITY\\SYSTEM now. Next.") == "Escalate to NT AUTHORITY\\SYSTEM now."
    assert first_sentence("No period here") == "No period here"
    assert first_sentence("Abbrev at end etc. and on. Done.") == "Abbrev at end etc. and on."
    # Other frontmatter fields survive, and a folded description collapses to one line.
    fm = 'name: x\ndescription: >\n  First one.\n  Second two.\nallowed-tools: Bash, Read\nlicense: MIT'
    new_fm, _, _ = trim_frontmatter(fm)
    m = yaml.safe_load(new_fm)
    assert m == {"name": "x", "description": "First one.", "allowed-tools": "Bash, Read", "license": "MIT"}, m
    new_fm, _, _ = trim_frontmatter("name: x\ndescription: Get NT AUTHORITY\\SYSTEM now. Next.")  # a backslash survives the rewrite
    assert yaml.safe_load(new_fm)["description"] == "Get NT AUTHORITY\\SYSTEM now.", new_fm
    # descriptions_file_applied: the named skill gets the file's text, the others keep the trimmed one.
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        for n in ("a", "b"):
            (root / n).mkdir()
            (root / n / "SKILL.md").write_text(f"---\nname: {n}\ndescription: Old {n}{n}. Extra.\n---\nBody\n")
        (root / "d.tsv").write_text("a\tHand-written: with colon.\nmissing\tx\n")
        for p in root.glob("*/SKILL.md"):
            trim_file(p)
        assert apply_descriptions(root, root / "d.tsv") == 1
        a, b = (yaml.safe_load(split_frontmatter((root / n / "SKILL.md").read_text())[0]) for n in "ab")
        assert a["description"] == "Hand-written: with colon." and b["description"] == "Old bb.", (a, b)
        assert (root / "a" / "SKILL.md").read_text().endswith("---\nBody\n")

if __name__ == "__main__":
    _self_check()
    if len(sys.argv) > 1 and sys.argv[1] == "--self-check":
        print("self-check ok"); sys.exit(0)
    args = sys.argv[1:]
    tsv = args.pop(args.index("--descriptions") + 1) if "--descriptions" in args else None
    if tsv is not None:
        args.remove("--descriptions")
    root = pathlib.Path(args[0] if args else "skills")
    before = after = n = 0
    for p in sorted(root.glob("*/SKILL.md")):
        b, a = trim_file(p)
        before += b; after += a; n += 1
    print(f"{n} skills: descriptions {before} -> {after} bytes (~{before//4} -> ~{after//4} tokens)")
    if tsv:
        print(f"{apply_descriptions(root, tsv)} descriptions set from {tsv}")
