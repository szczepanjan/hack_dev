"""Download the public (Open Government Licence) corpus into data/.

Run once:  python scripts/fetch_corpus.py
The generated files are committed, so this is only needed to refresh them.
"""

from __future__ import annotations

import html
import io
import re
import sys
import time
from pathlib import Path
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
UA = {"User-Agent": "hack_dev-corpus-fetcher/1.0 (research; OGL content)"}
OGL = "Contains public sector information licensed under the Open Government Licence v3.0."

# --- DSPCR 2011 (legislation.gov.uk) -----------------------------------------
# Point-in-time version on the day before revocation by the Procurement Act 2023
# (still applies to procurements commenced before 24 Feb 2025).
DSPCR_URL = "https://www.legislation.gov.uk/uksi/2011/1848/2025-02-23/data.xml"
DSPCR_SKIP_PARTS = {"part-A10", "part-10"}  # consequential amendments / transitional only
LEG = "{http://www.legislation.gov.uk/namespaces/legislation}"
SKIP_TAGS = {"Footnote", "FootnoteRef", "CommentaryRef", "Commentary", "Pnumber", "Title", "Number"}

# --- Current regime (legislation.gov.uk, latest revised versions) -------------
# (data.xml URL, short name used in section headings, provision word, file slug, regime)
CURRENT_LAW = [
    ("https://www.legislation.gov.uk/ukpga/2023/54", "Procurement Act 2023", "section", "procurement_act_2023", "pa2023"),
    ("https://www.legislation.gov.uk/uksi/2024/692", "Procurement Regulations 2024", "regulation",
     "procurement_regulations_2024", "pa2023"),
    # The transitional rules decide which regime a procurement falls under, so they apply to both.
    ("https://www.legislation.gov.uk/uksi/2024/716", "Procurement Act 2023 Transitional and Saving Regulations 2024",
     "regulation", "procurement_act_transitional_regulations_2024", "both"),
]
PA_GUIDANCE_COLLECTION = "government/collections/procurement-act-2023-guidance-documents"

# --- DEFCONs ----------------------------------------------------------------
# Current DEFCON texts sit behind the MOD Knowledge in Defence (KiD) login.
# The last publicly hosted editions were on the MOD Acquisition Operating
# Framework site (aof.mod.uk), preserved by the Internet Archive.
AOF = "https://web.archive.org/web/2010id_/http://www.aof.mod.uk/aofcontent/tactical/toolkit/downloads/defcons/pdf/{}.pdf"
DEFCONS = {
    "129": "Packaging (For Articles Other Than Ammunition and Explosives)",
    "513": "Value Added Tax",
    "531": "Disclosure of Information",
    "532a": "Protection of Personal Data (Where Personal Data is not being processed on behalf of the Authority)",
    "532b": "Protection of Personal Data (Where Personal Data is being processed on behalf of the Authority)",
    "609": "Contractor's Records",
    "632": "Third Party Intellectual Property - Rights and Restrictions",
    "659": "Security Measures",
    "703": "Intellectual Property Rights - Vesting in the Authority",
    "705": "Intellectual Property Rights - Research and Technology",
}

# --- gov.uk guidance (Content API) ----------------------------------------------
DSPCR_GUIDE = "government/publications/the-european-union-defence-and-security-public-contracts-regulations-dspcr-2011/"
GOVUK_PAGES = {
    "dspcr_guidance_ch08_procurement_procedures": DSPCR_GUIDE + "dspcr-chapter-8-procurement-procedures",
    "dspcr_guidance_ch12_security_of_information": DSPCR_GUIDE + "dspcr-chapter-12-security-of-information",
    "dspcr_guidance_ch13_security_of_supply": DSPCR_GUIDE + "dspcr-chapter-13-security-of-supply",
    "dspcr_guidance_ch14_subcontracting": DSPCR_GUIDE + "dspcr-chapter-14-subcontracting-under-the-dspcr",
    "mod_cyber_security_model_defcon658": "guidance/cyber-security-model",
    "mod_ukdi_terms_defcon705": "guidance/defence-and-security-accelerator-terms-and-conditions-and-contract-guidance",
}
ISC_TERMS_PDF = (
    "https://assets.publishing.service.gov.uk/media/60b74c4ee90e0732b6d706ba/"
    "20210602__b__DASA_OPEN_CALL_ONLY_ISC_terms_Edn1120_inc_LoCL.pdf"
)

# --- Sample MOD contract notice (Contracts Finder) --------------------------
CF_NOTICE_ID = "987ae7f8-c258-4c84-97f2-667e9af086bc"
CF_API = "https://www.contractsfinder.service.gov.uk/api/rest/2/get_published_notice/json/{}"
CF_PAGE = "https://www.contractsfinder.service.gov.uk/notice/{}"


def get(url: str, attempts: int = 5) -> requests.Response:
    for i in range(attempts):
        try:
            r = requests.get(url, headers=UA, timeout=120)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if i == attempts - 1:
                raise
            time.sleep(10 * (i + 1))  # the Internet Archive rate-limits bursts
    raise RuntimeError("unreachable")


def front_matter(**kv: str) -> str:
    lines = ["---"] + [f"{k}: {v}" for k, v in kv.items()] + ["---", ""]
    return "\n".join(lines)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    path.write_text(re.sub(r"\n{3,}", "\n\n", text).strip() + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)} ({len(text.split())} words)")


def _text(el: ET.Element) -> str:
    parts = []
    if el.text:
        parts.append(el.text)
    for child in el:
        if child.tag.replace(LEG, "") not in {"Footnote", "FootnoteRef", "CommentaryRef"}:
            parts.append(_text(child))
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)


def _render_provision(el: ET.Element, depth: int, out: list[str]) -> None:
    tag = el.tag.replace(LEG, "")
    if re.fullmatch(r"P[2-7]", tag):
        num = el.find(f"{LEG}Pnumber")
        label = f"({_text(num).strip()}) " if num is not None else ""
        indent = "  " * max(depth - 2, 0)
        for child in el:
            if child.tag.replace(LEG, "").endswith("para"):
                for g in child:
                    if g.tag == f"{LEG}Text":
                        text = _text(g).strip()
                        if text:
                            out.append(f"{indent}{label}{text}")
                            label = ""
                    else:
                        if label:
                            out.append(f"{indent}{label.rstrip()}")
                            label = ""
                        _render_provision(g, depth + 1, out)
        if label:
            out.append(f"{indent}{label.rstrip()}")
        return
    if tag == "Text":
        out.append("  " * max(depth - 2, 0) + _text(el).strip())
        return
    if tag in SKIP_TAGS:
        return
    if tag in {"tr"}:
        out.append(" | ".join(_text(c).strip() for c in el))
        return
    for child in el:
        _render_provision(child, depth if tag not in {"P1para"} else 2, out)


def fetch_dspcr() -> None:
    root = ET.fromstring(get(DSPCR_URL).content)
    for part in root.find(f".//{LEG}Body").findall(f"{LEG}Part"):
        num = _text(part.find(f"{LEG}Number")).strip()
        title = _text(part.find(f"{LEG}Title")).strip()
        pid = part.get("id", "")
        if pid in DSPCR_SKIP_PARTS:
            continue
        n = pid.removeprefix("part-")
        out = [
            front_matter(
                title=f"Defence and Security Public Contracts Regulations 2011 - {num.title()}: {title.title()}",
                source="legislation.gov.uk (SI 2011/1848, version as at 23 February 2025)",
                url=f"https://www.legislation.gov.uk/uksi/2011/1848/part/{n}",
                doc_type="regulation",
                licence="Open Government Licence v3.0",
            ),
            f"# DSPCR 2011 {num.title()} - {title.title()}",
            "",
        ]
        for group in part.iter(f"{LEG}P1group"):
            gtitle = _text(group.find(f"{LEG}Title")).strip()
            for p1 in group.findall(f"{LEG}P1"):
                rnum = _text(p1.find(f"{LEG}Pnumber")).strip()
                out += ["", f"## DSPCR Regulation {rnum} - {gtitle}", ""]
                lines: list[str] = []
                for child in p1:
                    if child.tag.replace(LEG, "") == "P1para":
                        _render_provision(child, 2, lines)
                out += [ln for ln in lines if ln.strip()]
        out += ["", OGL]
        write(DATA / "dspcr" / f"dspcr_2011_part_{n.zfill(2)}.md", "\n".join(out))


def _provisions(parent: ET.Element, name: str, word: str, out: list[str]) -> None:
    for group in parent.iter(f"{LEG}P1group"):
        title = group.find(f"{LEG}Title")
        gtitle = _text(title).strip() if title is not None else ""
        for p1 in group.findall(f"{LEG}P1"):
            num = _text(p1.find(f"{LEG}Pnumber")).strip()
            out += ["", f"## {name} {word} {num} - {gtitle}", ""]
            lines: list[str] = []
            for child in p1:
                if child.tag.replace(LEG, "") == "P1para":
                    _render_provision(child, 2, lines)
            out += [ln for ln in lines if ln.strip()]


def fetch_current_law() -> None:
    for url, name, word, slug, regime in CURRENT_LAW:
        root = ET.fromstring(get(f"{url}/data.xml").content)
        body = root.find(f".//{LEG}Body")
        divisions = [(f"part_{p.get('id', '').removeprefix('part-').zfill(2)}",
                      f"{_text(p.find(f'{LEG}Number')).strip().title()}: {_text(p.find(f'{LEG}Title')).strip()}", p, word, "")
                     for p in body.findall(f"{LEG}Part")] or [("all", "Regulations", body, word, "")]
        for sched in root.iter(f"{LEG}Schedule"):
            number = _text(sched.find(f"{LEG}Number")).strip().title()
            title = sched.find(f"{LEG}TitleBlock/{LEG}Title")
            sid = re.sub(r"\W+", "_", number.lower()).strip("_")
            divisions.append((sid, f"{number}: {_text(title).strip() if title is not None else ''}", sched,
                              "paragraph", f" {number}"))
        for sid, title, element, unit, prefix in divisions:
            out = [
                front_matter(
                    title=f"{name} - {title}", source="legislation.gov.uk (latest revised version)", url=url,
                    doc_type="current_law", regime=regime, licence="Open Government Licence v3.0",
                ),
                f"# {name} - {title}",
            ]
            _provisions(element, f"{name}{prefix}", unit, out)
            if not any(line.startswith("## ") for line in out):
                continue  # tables and amendments carry no numbered provisions
            out += ["", OGL]
            write(DATA / "current" / f"{slug}_{sid}.md", "\n".join(out))


def fetch_current_guidance() -> None:
    collection = get(f"https://www.gov.uk/api/content/{PA_GUIDANCE_COLLECTION}").json()
    for phase in collection["links"]["documents"]:
        publication = get(f"https://www.gov.uk/api/content{phase['base_path']}").json()
        for attachment in publication["details"].get("attachments", []):
            if attachment.get("attachment_type") != "html":
                continue
            d = get(f"https://www.gov.uk/api/content{attachment['url']}").json()
            slug = re.sub(r"\W+", "_", attachment["url"].rsplit("/", 1)[1].removesuffix("-html")).strip("_")
            md = [
                front_matter(
                    title=f"Procurement Act 2023 guidance: {d['title']}", source="GOV.UK (Cabinet Office)",
                    url=f"https://www.gov.uk{attachment['url']}", updated=d.get("public_updated_at", ""),
                    doc_type="guidance", regime="pa2023", licence="Open Government Licence v3.0",
                ),
                f"# Procurement Act 2023 guidance: {d['title']}",
                "",
                html_to_md(d["details"].get("body", "")),
                "",
                OGL,
            ]
            write(DATA / "current" / f"pa2023_guidance_{slug}.md", "\n".join(md))


def pdf_text(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    text = re.sub(r"Page \d+ of \d+", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    return "\n".join(ln.strip() for ln in text.splitlines())


def fetch_defcons() -> None:
    for d, dtitle in DEFCONS.items():
        url = AOF.format(d)
        text = pdf_text(get(url).content)
        ed = re.search(r"(?:Edition|Edn)\s*([0-9]{2}/[0-9]{2})", text)
        name = f"DEFCON {d.upper()}"
        body = [
            front_matter(
                title=f"{name} - {dtitle}",
                source="MOD Acquisition Operating Framework (aof.mod.uk), archived by the Internet Archive",
                url=url.replace("id_/", "/"),
                edition=ed.group(1) if ed else "unknown",
                doc_type="defcon",
                licence="Crown copyright, Open Government Licence v3.0",
                note="Historic public edition; current editions are published on the MOD KiD portal.",
            ),
            f"# {name} - {dtitle} (Edition {ed.group(1) if ed else 'unknown'})",
            "",
            text,
            "",
            OGL,
        ]
        write(DATA / "defcons" / f"defcon_{d.lower()}.md", "\n".join(body))


def html_to_md(body_html: str) -> str:
    soup = BeautifulSoup(body_html, "html.parser")
    out = []
    for el in soup.find_all(["h2", "h3", "h4", "p", "li", "td"]):
        txt = " ".join(el.get_text(" ", strip=True).split())
        if not txt:
            continue
        if el.name in {"h2", "h3", "h4"}:
            out += ["", "#" * int(el.name[1]) + " " + txt, ""]
        elif el.name == "li":
            out.append(f"- {txt}")
        else:
            out.append(txt)
    return "\n".join(out)


def fetch_govuk() -> None:
    for slug, path in GOVUK_PAGES.items():
        d = get(f"https://www.gov.uk/api/content/{path}").json()
        md = [
            front_matter(
                title=d["title"],
                source="GOV.UK",
                url=f"https://www.gov.uk/{path}",
                updated=d.get("public_updated_at", ""),
                doc_type="guidance",
                licence="Open Government Licence v3.0",
            ),
            f"# {d['title']}",
            "",
            html_to_md(d["details"].get("body", "")),
            "",
            OGL,
        ]
        write(DATA / "guidance" / f"{slug}.md", "\n".join(md))

    text = pdf_text(get(ISC_TERMS_PDF).content)
    md = [
        front_matter(
            title="MOD Innovation Standard Contract (ISC) terms - incorporated DEFCONs and editions",
            source="GOV.UK (UK Defence Innovation / DASA)",
            url=ISC_TERMS_PDF,
            doc_type="contract_terms",
            licence="Open Government Licence v3.0",
        ),
        "# MOD Innovation Standard Contract (ISC) terms",
        "",
        text,
        "",
        OGL,
    ]
    write(DATA / "guidance" / "mod_isc_terms_defcon_list.md", "\n".join(md))


def fetch_sample_notice() -> None:
    d = get(CF_API.format(CF_NOTICE_ID)).json()
    n = d["notice"]
    c = n.get("contactDetails") or {}
    fields = {
        "Notice identifier": n.get("identifier"),
        "Contracting authority": n.get("organisationName"),
        "Buyer team / address": ", ".join(x for x in [c.get("address1"), c.get("town"), c.get("postcode")] if x),
        "Notice type": n.get("type"),
        "Procedure type": n.get("procedureType"),
        "Contract type": n.get("ojeuContractType"),
        "CPV": f"{', '.join(n.get('cpvCodes') or [])} - {n.get('cpvDescription')}",
        "Estimated value (GBP, ex VAT)": n.get("valueLow"),
        "Published": n.get("publishedDate"),
        "Contract start": n.get("start"),
        "Contract end": n.get("end"),
        "Region": n.get("region"),
        "Suitable for SME": n.get("isSuitableForSme"),
    }
    md = [
        front_matter(
            title=n["title"],
            source="Contracts Finder",
            url=CF_PAGE.format(CF_NOTICE_ID),
            doc_type="contract_notice",
            licence="Open Government Licence v3.0",
        ),
        f"# {html.unescape(n['title'])}",
        "",
        *[f"- **{k}:** {v}" for k, v in fields.items() if v not in (None, "")],
        "",
        "## Description",
        "",
        html.unescape(n.get("description") or ""),
        "",
        OGL,
    ]
    write(DATA / "sample" / "mod_contract_notice_crarrv_brake_lights.md", "\n".join(md))


if __name__ == "__main__":
    steps = {"dspcr": fetch_dspcr, "defcons": fetch_defcons, "govuk": fetch_govuk, "current_law": fetch_current_law,
             "current_guidance": fetch_current_guidance, "sample": fetch_sample_notice}
    for name in sys.argv[1:] or steps:
        steps[name]()
