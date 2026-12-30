#!/usr/bin/env python3
"""Generate .claude-plugin/marketplace.json and the README skill list from
catalog.toml and each skills/<name>/SKILL.md, and check every skill.

  python3 scripts/catalog.py           write both files
  python3 scripts/catalog.py --check   fail if a skill is invalid or a file is stale
"""
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- skills:start -->", "<!-- skills:end -->"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    out = {}
    for line in (m.group(1) if m else "").splitlines():
        k = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if k:
            v = k.group(2).strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1].replace('\\"', '"')
            out[k.group(1)] = v
    return out


def first_sentence(s: str) -> str:
    s = " ".join(s.split())
    m = re.match(r"(.+?[.!?])(\s|$)", s)
    s = m.group(1) if m else s
    return s[0].lower() + s[1:] if s else s


def build():
    cat = tomllib.loads((ROOT / "catalog.toml").read_text())
    errors = []
    skills = {}
    for d in sorted((ROOT / "skills").iterdir()):
        if not (d / "SKILL.md").is_file():
            continue
        fm = frontmatter(d / "SKILL.md")
        name, desc = fm.get("name", ""), fm.get("description", "")
        if name != d.name:
            errors.append(f"skills/{d.name}: name `{name}` must equal the folder name")
        if not NAME_RE.match(d.name):
            errors.append(f"skills/{d.name}: folder name must be lowercase letters, digits and dashes")
        if not desc or len(desc) > 1024:
            errors.append(f"skills/{d.name}: description missing or over 1024 characters")
        skills[d.name] = desc
    entries = cat.get("skill", {})
    for n in entries:
        if n not in skills:
            errors.append(f"catalog.toml lists `{n}` but skills/{n} does not exist")
    for b, e in cat.get("bundle", {}).items():
        for n in e["skills"]:
            if n not in skills:
                errors.append(f"bundle {b}: unknown skill `{n}`")

    lines = [START, ""]
    for c in cat["categories"]:
        names = [n for n in skills if entries.get(n, {}).get("category", "More") == c]
        if not names:
            continue
        lines += [f"### {c}", ""]
        for n in names:
            link = f"skills/{n}/README.md" if (ROOT / "skills" / n / "README.md").exists() else f"skills/{n}/SKILL.md"
            lines.append(f"- [{n}]({link}): {entries.get(n, {}).get('summary') or first_sentence(skills[n])}")
        lines.append("")
    lines.append(END)
    block = "\n".join(lines)

    def describe(n):
        s = entries.get(n, {}).get("summary") or first_sentence(skills[n])
        return s[0].upper() + s[1:]

    plugins = [
        {"name": n, "source": "./", "description": describe(n), "skills": [f"./skills/{n}"]}
        for n in skills
    ]
    plugins += [
        {"name": b, "source": "./", "description": e["description"], "skills": [f"./skills/{n}" for n in e["skills"]]}
        for b, e in cat.get("bundle", {}).items()
    ]
    market = {
        "name": "castlelli-agents",
        "description": "Skills for ambitious builders.",
        "owner": {"name": "castlelli"},
        "plugins": plugins,
    }
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if START in readme:
        readme = readme[: readme.index(START)] + block + readme[readme.index(END) + len(END) :]
    else:
        errors.append(f"README.md has no {START} marker")
    return errors, {"README.md": readme, ".claude-plugin/marketplace.json": json.dumps(market, indent=2, ensure_ascii=False) + "\n"}


def main():
    errors, files = build()
    check = "--check" in sys.argv
    for rel, text in files.items():
        p = ROOT / rel
        if check:
            if p.read_text(encoding="utf-8") != text:
                errors.append(f"{rel} is stale: run python3 scripts/catalog.py")
        else:
            p.write_text(text, encoding="utf-8")
    for e in errors:
        print(f"error: {e}")
    print(f"{len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
