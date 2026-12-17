"""Turn the SPII 3A Interoperability Guidelines into an alignment framework for the SPII 1B tool.

Reads the guidelines' Markdown source (draft.md) and writes data/frameworks/spii-interop-v0.3.json in the
framework format of the SPII Principles Alignment Assessment Tool (1B): sections with principles, each with an
id, title, text and criteria for its three levels. Every recommendation of Part B (F1-F3, A1, IR1-IR4) and
Part C (G1.1-G4.7) becomes a principle. The principle keeps the recommendation's level(s), effort, check and
a link to its place in the guidelines, and says whether this tool can check it automatically.

    python tools/build_framework.py                      # reads the published draft.md
    python tools/build_framework.py ../spii-3a-capabilities-interoperability/guidelines/draft.md
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
GUIDELINES = "https://surf-ori.github.io/spii-3a-capabilities-interoperability/guidelines/"
SOURCE = GUIDELINES + "draft.md"
# What tools/assess.py (with spii_check) decides from an address or a service description.
AUTO = {"A1", "G1.1", "G1.2", "G1.3", "G1.4", "G1.5", "G1.7", "G1.8", "G2.1", "G2.2", "G2.3", "G2.4", "G2.5", "G2.6",
        "G3.1", "G3.2", "G4.1", "G4.2", "G4.3", "G4.4", "G4.5"}
SECTIONS = [  # (title, guideline ids by prefix, anchor in the guidelines, part)
    ("Part B · Findable", ("F1", "F2", "F3"), "3-findable", "B"),
    ("Part B · Accessible", ("A1",), "4-accessible", "B"),
    ("Part B · Interoperable and reusable", ("IR1", "IR2", "IR3", "IR4"), "5-interoperable-and-reusable", "B"),
    ("G1 · Decentralised tool discovery", ("G1.",), "g1-decentralised-tool-discovery", "C"),
    ("G2 · Tool and service description", ("G2.",), "g2-tool-and-service-description", "C"),
    ("G3 · Open data contracts", ("G3.",), "g3-open-data-contracts", "C"),
    ("G4 · Agent access (AI readiness)", ("G4.",), "g4-agent-access-ai-readiness", "C"),
]
# Part B is about the research objects, Part C about the service (guidelines, section 2), with their GORC elements
PARTS = {
    "B": {"title": "Part B · Research objects", "about": "The FAIR metadata of the research objects the service holds (publications, data, software).",
          "gorc": {"primary": ["research-objects", "interoperability", "standards"], "secondary": []}},
    "C": {"title": "Part C · The service", "about": "How the service is found, described, connected to other tools and used by agents.",
          "gorc": {"primary": ["services", "interoperability", "standards"], "secondary": ["ict"]}},
}


def plain(md: str) -> str:
    """Markdown to plain text: links to their text, no emphasis or code marks, one line."""
    md = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    md = re.sub(r"[*`]", "", md)
    return re.sub(r"\s+", " ", md).strip()


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def part_b(md: str) -> list[dict]:
    out = []
    for m in re.finditer(r"^### (F[1-3]|A1|IR[1-4])\. (.+?)\n(.*?)(?=^#{1,3} )", md, re.S | re.M):
        gid, title, body = m[1], m[2].strip(), m[3]
        items = re.findall(r"^- (.*?)(?=^- |\Z)", body, re.S | re.M)
        levels = [l.lower() for l in re.findall(r"^\*\*(Critical|Important|Useful)\b", "\n".join(items), re.M)]
        field = lambda name: next((plain(i.split(":**", 1)[1]) for i in items if i.startswith(f"**{name}:**")), "")
        intro = plain(body.split("\n- ", 1)[0])
        req = "; ".join(plain(i) for i in items if re.match(r"\*\*(Critical|Important|Useful|Recommended)", i))
        out.append({"gid": gid, "title": title, "levels": list(dict.fromkeys(levels)), "text": (intro + " " + req).strip(),
                    "check": field("Check"), "effort": field("Effort"), "todo": field("What to do"), "anchor": slug(f"{gid}. {title}")})
    return out


def part_c(md: str) -> list[dict]:
    out = []
    body = md[md.index("# Part C"):]
    for m in re.finditer(r"^- \*\*(G[1-4]\.[1-9]) (.+?) \((critical|important|useful)\)\.\*\* (.*?)(?=^- \*\*G|^\S|\Z)", body, re.S | re.M):
        gid, title, level, rest = m[1], m[2], m[3], m[4]
        rest = re.sub(r"<details>.*?</details>", "", rest, flags=re.S)  # an example (G3.2) is not part of the text
        text = plain(re.sub(r"\n\s*\|.*\|", "", re.split(r"\*What to do:\*|\*Check:\*|\*Effort:\*", rest)[0]))
        todo = re.search(r"\*What to do:\*(.*?)(?:\*Check:\*|\*Effort:\*|\n\s*\n|$)", rest, re.S)
        check = re.search(r"\*Check:\*(.*?)(?:\*Effort:\*|$)", rest, re.S)
        effort = re.search(r"\*Effort:\*(.*?)(?:\n\s*\n|$)", rest, re.S)
        out.append({"gid": gid, "title": title, "levels": [level], "text": text, "check": plain(check[1]) if check else "",
                    "effort": plain(effort[1]) if effort else "", "todo": plain(todo[1]) if todo else "", "anchor": gid.lower().replace(".", "-")})
    return out


def principle(r: dict) -> dict:
    auto = r["gid"] in AUTO
    how = "checked automatically from the address and the service description" if auto else "assessed by a person"
    check = r["check"] or "see the guidelines"
    return {
        "id": "spii-" + r["gid"].lower().replace(".", "-"),
        "title": f"{r['gid']}: {r['title']} ({', '.join(r['levels']) or 'no level'})",
        "text": r["text"],
        "criteria": {
            "compliant": f"Found and valid ({how}). Check: {check}",
            "progress": f"Found, but not (yet) valid or complete. Check: {check}",
            "non-compliant": "Not found.",
        },
        # What to do: the concrete steps from the guidelines, and the easiest route
        "improvementAction": (r["todo"][:1].upper() + r["todo"][1:] if r["todo"] else f"Follow {r['gid']} of the SPII Interoperability Guidelines.")
                             + (f" Easiest route: {r['effort']}" if r["effort"] else ""),
        "guideline": r["gid"], "levels": r["levels"], "effort": r["effort"], "check": r["check"], "automatic": auto,
        "sourceUrl": GUIDELINES + "#" + r["anchor"],
    }


def main(args):
    md = Path(args[0]).read_text(encoding="utf-8") if args else urlopen(SOURCE, timeout=20).read().decode("utf-8")
    version = re.search(r"Draft (\d+\.\d+)", md)[1]
    recs = part_b(md) + part_c(md)
    sections = []
    for title, prefixes, anchor, part in SECTIONS:
        ps = [principle(r) for r in recs if r["gid"].startswith(prefixes) and (len(prefixes[0]) > 2 or r["gid"] in prefixes)]
        sections.append({"section": title, "part": part, "sourceUrl": GUIDELINES + "#" + anchor, "principles": ps})
    n = sum(len(s["principles"]) for s in sections)
    fw = {
        "id": "spii-interop",
        "title": f"SPII Interoperability v{version} – FAIR metadata and the hand-over between tools",
        "shortName": "SPII Interop",
        "version": version,
        "description": f"The {n} recommendations of the SPII Practical Interoperability Guidelines (deliverable 3A, draft {version}): "
                       "FAIR metadata for every infrastructure (Part B) and the hand-over between tools (Part C, G1-G4). "
                       f"{sum(p['automatic'] for s in sections for p in s['principles'])} of them are checked automatically by the "
                       "SPII Interoperability Assessment Tool (3B); the others are assessed by a person.",
        # About: the introduction the assessment app shows at the top of this assessment (plain text; links as [text](url))
        "about": ("The SPII Practical Interoperability Guidelines (deliverable 3A) describe what makes an infrastructure work smoothly "
                  "with other tools: FAIR metadata for the research objects it holds (Part B), and the hand-over between tools (Part C): "
                  "being found, describing itself, open data contracts, and access for AI agents.\n\n"
                  "This assessment follows those guidelines, one recommendation at a time. The automatic checks look at what machines "
                  "can see from your infrastructure's address and fill in those answers; for a service in the catalogue, the weekly check "
                  "of SPII 3B gives a start. You answer the rest, and explain each answer in your reflection.\n\n"
                  "Each recommendation says what to do to meet it. Use the assessment to see where your infrastructure already connects "
                  "well, where it does not yet, and what to do first. You can export your findings as a report for discussion and revisit "
                  "the assessment at any time to track your progress.\n\n"
                  f"Generated from the [SPII Practical Interoperability Guidelines]({GUIDELINES}), draft {version}, by "
                  "[tools/build_framework.py](https://github.com/surf-ori/spii-3b-toolbox-shared-tools/blob/main/tools/build_framework.py). "
                  "Compliant means found and valid, making progress means found but not valid, not compliant means not found."),
        "aboutHtml": f'<p>Generated from the <a href="{GUIDELINES}">SPII Practical Interoperability Guidelines</a>, draft {version}, '
                     'by <a href="https://github.com/surf-ori/spii-3b-toolbox-shared-tools/blob/main/tools/build_framework.py">tools/build_framework.py</a> '
                     'of the <a href="https://surf-ori.github.io/spii-3b-toolbox-shared-tools/">Interoperability Assessment Tool (3B)</a>. '
                     'Compliant means found and valid, making progress means found but not valid, not compliant means not found.</p>',
        "draft": True,
        "parts": PARTS,
        "sections": sections,
    }
    out = ROOT / "data" / "frameworks" / f"spii-interop-v{version}.json"
    out.write_text(json.dumps(fw, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{out.relative_to(ROOT)}: {n} principles in {len(sections)} sections", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
