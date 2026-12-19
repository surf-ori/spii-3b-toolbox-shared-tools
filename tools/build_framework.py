"""Turn the SPII 3A Interoperability Guidelines into an alignment framework for the SPII 1B tool.

Reads the guidelines' Markdown source (draft.md) and writes data/frameworks/spii-interop-v<version>.json in the
framework format of the SPII Principles Alignment Self-Assessment Tool (1B): sections with principles, each with an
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
    ("Findable", ("F1", "F2", "F3"), "3-findable", "B"),
    ("Accessible", ("A1",), "4-accessible", "B"),
    ("Interoperable and reusable", ("IR1", "IR2", "IR3", "IR4"), "5-interoperable-and-reusable", "B"),
    ("Decentralised tool discovery (G1)", ("G1.",), "g1-decentralised-tool-discovery", "C"),
    ("Tool and service description (G2)", ("G2.",), "g2-tool-and-service-description", "C"),
    ("Open data contracts (G3)", ("G3.",), "g3-open-data-contracts", "C"),
    ("Agent access, AI readiness (G4)", ("G4.",), "g4-agent-access-ai-readiness", "C"),
]
# The two kinds of interoperability (guidelines, section 2), named by what they are about rather than by the
# guidelines' part letters, with their GORC elements. The assessment shows them above their sections.
PARTS = {
    "B": {"title": "Interoperability of the research objects in your service",
          "about": "Can the research objects in your service (publications, data, software) be found, accessed and read "
                   "for reuse, by people and by machines? These are the FAIR metadata recommendations (Part B of the guidelines).",
          "gorc": {"primary": ["research-objects", "interoperability", "standards"], "secondary": []}},
    "C": {"title": "Interoperability of the service",
          "about": "Can your service talk with the other services in the ecosystem and exchange research objects with them: "
                   "be found, describe itself, promise its data exchanges in open data contracts, and be reachable for AI "
                   "agents? These are the recommendations for the hand-over between tools (Part C of the guidelines).",
          "gorc": {"primary": ["services", "interoperability", "standards"], "secondary": ["ict"]}},
}
# A concrete question per Part B recommendation, answered by ticking what the records have. The choices follow the
# lists of the guidelines (draft.md, Part B); each carries the level the guidelines give it ("?": if applicable).
# All choices of the highest level (critical, then recommended, important, useful) ticked means compliant, some of
# them making progress, none not compliant; choices marked "if applicable" do not count for that.
QUESTIONS = {
    "F1": ("Which persistent identifiers do the records of the research objects in your service carry?", [
        ("critical", "publications and datasets: a DOI (or a Handle for publications)"),
        ("critical", "software: a DOI or a SWHID"),
        ("critical", "people: ORCID or ISNI"),
        ("critical", "affiliations: ROR"),
        ("important", "funding: the funder's ROR with a grant DOI, or with the grant number"),
        ("important", "versions: each version its own PID, related to the earlier one"),
        ("important", "RAiD for research projects"),
        ("useful", "PIDINST for instruments"),
        ("useful", "IGSN for samples")]),
    "F2": ("Which of these elements are in the records of the research objects in your service?", [
        ("critical", "resource type"), ("critical", "name or title"), ("critical", "creator"), ("critical", "creation date"),
        ("critical", "date of open availability"), ("critical", "version"),
        ("important?", "publisher (if applicable)")]),
    "F3": ("In which format and schemas does your service exchange the metadata of its research objects?", [
        ("recommended", "JSON-LD as the serialisation"),
        ("recommended", "a recommended schema for each kind of object it holds: DCAT for research data, CodeMeta (or schema.org) for research software, the OpenAIRE Guidelines for publications"),
        ("recommended?", "RO-Crate, where a set of related resources is exchanged as one package"),
        ("important", "schema.org in JSON-LD for discovery, for example embedded in the landing page")]),
    "A1": ("Through which routes can machines retrieve the metadata of the research objects in your service?", [
        ("recommended", "JSON-LD embedded in, or linked from, the landing page of each resource"),
        ("recommended", "a sitemap that lists the landing pages"),
        ("recommended", "FAIR Signposting on the landing pages"),
        ("useful", "OAI-PMH, to harvest a collection"),
        ("useful", "an API endpoint documented with OpenAPI"),
        ("useful", "a SPARQL endpoint"),
        ("useful", "COAR Notify, for notifications about new or changed resources"),
        ("useful", "FAIRiCat, to advertise the available interfaces"),
        ("useful", "a bulk download in an open, documented format such as Apache Parquet")]),
    "IR1": ("Which vocabularies do the records of the research objects in your service use?", [
        ("important", "COAR Resource Types for the resource type"),
        ("important", "COAR Access Rights for the access status"),
        ("useful", "IRI-identified controlled vocabularies chosen by the domain")]),
    "IR2": ("What do the records of the research objects in your service say about access and reuse?", [
        ("critical", "the access status in every record: open, embargoed, restricted or metadata only (COAR Access Rights)"),
        ("critical", "the licence as an IRI (SPDX or Creative Commons)")]),
    "IR3": ("If access to some research objects is restricted: how are the conditions stated?", [
        ("useful", "machine-readable conditions in ODRL, linked from the record")]),
    "IR4": ("Which provenance, attribution and credit do the records of the research objects in your service carry?", [
        ("important", "RAiD for research projects"),
        ("important", "relations to source output and versions (for example IsDerivedFrom, IsNewVersionOf, IsSupplementTo)"),
        ("useful", "detailed provenance (PROV-O)"),
        ("useful", "contributor roles with CRediT")]),
}
# The same for Part C (G1.1-G4.7): the elements each recommendation names, from its text in the guidelines.
# Each element carries the recommendation's own level; "?" marks what applies only where the tool offers it
# ("where available", "may", "where …"). Questions whose choices all depend on that leave the level to the person.
QUESTIONS.update({
    "G1.1": ("What does the API catalogue of your service offer?", [
        ("critical", "a catalogue of its machine interfaces at /.well-known/api-catalog"),
        ("critical", "served as a Link Set (application/linkset+json, RFC 9264)"),
        ("critical", "per interface: human-readable documentation (service-doc)"),
        ("critical", "per interface: a machine-readable description, such as an OpenAPI document (service-desc)"),
        ("critical?", "per interface: a status or metadata endpoint (service-meta), where available")]),
    "G1.2": ("Where is the service description of your service published and linked?", [
        ("critical", "at a stable address"),
        ("critical", "linked from the API catalogue"),
        ("critical", "linked from the home page with describedby")]),
    "G1.3": ("Which FAIR Signposting links do the landing pages of the research objects in your service carry?", [
        ("important", "cite-as"), ("important", "describedby"), ("important", "item"), ("important", "license"),
        ("important", "type"), ("important", "author"), ("important", "a linkset (level 2)")]),
    "G1.4": ("What does your service list next to its own interfaces?", [
        ("important", "the data contracts it offers"),
        ("important", "the data contracts it consumes"),
        ("important", "the tools at the other end")]),
    "G1.5": ("If your service takes part in hand-overs by notification: how can its inbox be found?", [
        ("important", "a Linked Data Notifications (LDN) inbox"),
        ("important", "a link with relation http://www.w3.org/ns/ldp#inbox on the home page or landing pages"),
        ("important", "a link with relation https://eventnotifications.net/profile naming the community profile, such as COAR Notify"),
        ("important", "the inbox and its service description listed in the API catalogue")]),
    "G1.6": ("How does your service keep track of compatible services?", [
        ("useful", "a table of compatible services, harvested from its partners' catalogues"),
        ("useful", "a link to its own catalogue when it starts using another tool's contract"),
        ("useful?", "a notification announcing the new relation (Announce; COAR Notify Announce Relationship)")]),
    "G1.7": ("Which registered well-known addresses does your service publish, for the functions it offers?", [
        ("useful?", "/.well-known/resourcesync: a ResourceSync Source Description"),
        ("useful?", "/.well-known/void: a VoID description of a Linked Data set or SPARQL endpoint"),
        ("useful?", "/.well-known/openid-configuration, for sign-in"),
        ("useful?", "/.well-known/oauth-protected-resource (RFC 9728), for protected APIs"),
        ("useful?", "/.well-known/security.txt (RFC 9116): whom to tell about a security problem")]),
    "G1.8": ("Which public files of your service are served with Access-Control-Allow-Origin: *?", [
        ("useful", "the API catalogue"), ("useful", "the service description"), ("useful", "the data contracts"),
        ("useful?", "the MCP Server Card"), ("useful?", "ard.json"), ("useful?", "the RSL file"),
        ("useful?", "the registered well-known files (G1.7)")]),
    "G2.1": ("Which required fields does the service description (EOSC Service Bundle) of your service have?", [
        ("critical", "id"), ("critical", "name"), ("critical", "webpage"), ("critical", "description"),
        ("critical", "scientific domains"), ("critical", "categories"), ("critical", "target users"),
        ("critical", "language availabilities"), ("critical", "technology readiness level"), ("critical", "order type")]),
    "G2.2": ("How does the description classify your service?", [
        ("critical", "with the EOSC service classification")]),
    "G2.3": ("What does the description say about the place of your service on the landscape?", [
        ("important", "the research object types it serves, with the ids of the 2A taxonomy"),
        ("important", "the research activities it supports, with the ids of the 2A taxonomy")]),
    "G2.4": ("What does the description of your service link?", [
        ("important", "the API catalogue (G1.1)"),
        ("important?", "the data contracts (G3)"),
        ("important?", "an MCP server (G4)")]),
    "G2.5": ("Where is your service registered?", [
        ("important", "in the catalogue of an EOSC Node"),
        ("important", "harvested from there by the EOSC EU Node")]),
    "G2.6": ("How are the endpoints and the software of your service described?", [
        ("important", "each endpoint in the API catalogue as a dcat:DataService (DCAT 3)"),
        ("important", "with its endpoint URL"),
        ("important", "with its endpoint description (the OpenAPI document)"),
        ("important", "with the datasets it serves"),
        ("important", "the software behind the tool with CodeMeta (version and licence)")]),
    "G3.1": ("What does your service do for every exchange it offers?", [
        ("critical", "a data contract in the Open Data Contract Standard (ODCS v3.2.0)"),
        ("critical", "published"),
        ("critical", "linked from the API catalogue (G1.4)")]),
    # G3.2 (draft 0.5): a choice per section of ODCS, with what it reuses (a third item) and the guidelines whose
    # answers the assessment shows next to it (a fourth item)
    "G3.2": ("Which sections of ODCS do the data contracts of your service fill in?", [
        ("critical", "Fundamentals: the id, name, version, status and purpose",
         "the name, description, web page and provider of your description; the principles Living will and Transparent operations", []),
        ("critical", "Terms of use: the licence of the metadata and of the objects, and the conditions for access",
         "the terms of use and access policy of your description", ["IR2", "IR3"]),
        ("critical", "Schema: the community metadata schema, with the FAIR fields as properties and their allowed values",
         "your answers on the research objects", ["F1", "F3", "IR1", "IR2", "IR4"]),
        ("critical", "Team: the owner and the data steward",
         "the provider of your description; the principles Stakeholder governed and Transparent governance", []),
        ("critical", "Support: the helpdesk and the other channels, with their addresses",
         "the helpdesk e-mail, security contact and documentation of your description", []),
        ("critical", "Servers: the endpoint URL and the exchange protocol, one server per route",
         "the machine interfaces of your description", ["A1"]),
        ("critical", "Custom properties: the SPII terms (research object type, interaction type, research activities)",
         "the stages of research of your description (2A)", []),
        ("recommended", "Data quality: rules a machine runs on every delivery", "your answers at F2 and IR1", ["IR1"]),
        ("recommended", "Service-level agreement: how often new records come, retention, end of support",
         "the principles Available and preserved, and Living will", []),
        ("recommended", "AI context: instructions, verified statements and constraints for AI agents",
         "your answers at G4.5 and IR3", ["G4.5"]),
        ("useful?", "Roles: the access roles and who approves them", "your answer at IR3; the access policy", ["IR3"]),
        ("useful?", "Pricing: the price, if any", "the principle Revenue generated from services, not data", [])]),
    "G3.3": ("How can a machine check what the data contracts of your service promise?", [
        ("important", "the schema states the allowed values of the FAIR fields (an enum, a pattern or a vocabulary)",
         "your answers at F1 and IR1", ["IR1"]),
        ("important", "quality rules count what breaks them"),
        ("important", "the contract is tested automatically, for example with the Data Contract CLI in a pipeline"),
        ("important?", "where the schema is an RDF application profile: the contract links its SHACL or LinkML shapes"),
        ("important?", "where the two sides use different schemas or vocabularies: the contract links the mapping, in SSSOM with SKOS mapping relations"),
        ("important?", "mappings and the elements they map have persistent identifiers, in a mapping registry once the EOSC Federation offers one")]),
    "G3.4": ("If a hand-over of your service is a request or an announcement: how does the contract describe it?", [
        ("important", "Linked Data Notifications that carry Activity Streams 2.0 messages"),
        ("important", "the pattern: one-way (Announce; Create, Update, Remove) or request and response (Offer, Accept or Reject; Undo)"),
        ("important", "the community profile, such as COAR Notify", "your answer at A1", ["A1"]),
        ("important", "the inbox (G1.5), as a server of the contract"),
        ("important", "notifications link to the research object and the service result, rather than carrying their metadata")]),
    "G4.1": ("Does your service offer an MCP server?", [
        ("useful", "an MCP server for the interfaces of its data contracts, as code or as a running service")]),
    "G4.2": ("Where does your service point agents to its MCP server?", [
        ("useful", "in its API catalogue (G1.1), with its server.json"),
        ("useful", "in its service description (G2.4)"),
        ("useful?", "from a landing page, with Signposting"),
        ("useful?", "an Agentic Resource Discovery document at /.well-known/ard.json"),
        ("useful?", "for an agent of its own: an A2A agent card at /.well-known/agent-card.json")]),
    "G4.3": ("What do the MCP tools of your service say about their exchange?", [
        ("useful", "each MCP tool refers to the data contract (G3) of the exchange it performs")]),
    "G4.4": ("How do agents get access to the MCP server of your service?", [
        ("useful", "OAuth 2.1 for authorisation"),
        ("useful", "protected resource metadata at /.well-known/oauth-protected-resource (RFC 9728)"),
        ("useful?", "agents are asked to sign in, with limits set")]),
    "G4.5": ("How does your service state what AI systems may do with its content?", [
        ("useful", "a license.xml file in Really Simple Licensing (RSL 1.0)"),
        ("useful", "it permits or prohibits uses such as ai-train, ai-input, ai-all and search"),
        ("useful", "pointed to by a License: line in robots.txt, or a <link rel=\"license\" type=\"application/rsl+xml\">"),
        ("useful?", "it refers to an open licence such as Creative Commons")]),
    "G4.6": ("If your service holds datasets meant for machine learning: how are they described?", [
        ("useful", "a Croissant description in JSON-LD (MLCommons, version 1.0)"),
        ("useful", "with their files, record sets, fields and how they relate")]),
    "G4.7": ("When an agent works for your service: what does the result record?", [
        ("useful", "which tool or model made it"), ("useful", "from which inputs"), ("useful", "in which version"),
        ("useful", "whether a person reviewed it"), ("useful?", "recorded with PROV-O")]),
})

# Where the one app (1B, 2B and 3B) does a step for you: added to "What to do" of these recommendations.
IN_THE_TOOL = {
    "G1.1": "In this tool: fill in the machine interfaces in the Describe step; under “Files for your web server” it makes "
            "this api-catalog file for you to download.",
    "G1.2": "In this tool: the Describe step makes eosc-service.json, the api-catalog that lists it, and the <link> for your "
            "home page, under “Files for your web server”.",
    "G2.1": "In this tool: what you fill in in the Describe step is this EOSC Service Bundle. Download it as eosc-service.json "
            "under “Files for your web server”, put it on your server at the address shown, and put the api-catalog file there "
            "too, so that machines find it (G1.1, G1.2).",
    "G3.1": "In this tool: the Describe step makes a first data contract (ODCS) from your description and your answers on the "
            "research objects, under “Files for your web server”. Complete it, publish it, and list it in your API catalogue.",
    "G3.2": "In this tool: the first data contract that the Describe step makes follows these sections, and fills them from "
            "your description and your answers on the research objects; the lines marked with # are still yours to fill in.",
    "G3.3": "In this tool: the first data contract already states allowed values for the creators (ORCID) and the access "
            "status (COAR Access Rights), and a quality rule on the titles.",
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
                             + (f" Easiest route: {r['effort']}" if r["effort"] else "")
                             + (" " + IN_THE_TOOL[r["gid"]] if r["gid"] in IN_THE_TOOL else ""),
        "guideline": r["gid"], "levels": r["levels"], "effort": r["effort"], "check": r["check"], "automatic": auto,
        "sourceUrl": GUIDELINES + "#" + r["anchor"],
        **question(r["gid"]),
    }


def question(gid: str) -> dict:
    if gid not in QUESTIONS:
        return {}
    q, choices = QUESTIONS[gid]
    out = []
    for level, label, *more in choices:  # (level, label[, what it reuses[, guidelines whose answers it shows]])
        c = {"id": slug(label)[:40], "label": label, "level": level.rstrip("?")}
        if level.endswith("?"):
            c["ifApplicable"] = True
        if more and more[0]:
            c["reuses"] = more[0]
        if len(more) > 1 and more[1]:
            c["from"] = more[1]
        out.append(c)
    return {"question": q, "choices": out}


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
