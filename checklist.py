"""The compliance checklist built into the bidready-defence model, and which checks apply to a given case.

Every check names its published source. Which checks apply is decided here, from the notice (buyer, regime,
what is being bought) and the submission (subcontractors, prices, personal data, intellectual property),
so the page flags only what is relevant and says why the others were left out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

GOV = "https://www.gov.uk/government/publications/procurement-act-2023-guidance-documents-"
DEFCON = "https://web.archive.org/web/2010/http://www.aof.mod.uk/aofcontent/tactical/toolkit/downloads/defcons/pdf/"
DSPCR = "https://www.gov.uk/government/publications/the-european-union-defence-and-security-public-contracts-regulations-dspcr-2011/"


@dataclass(frozen=True)
class Case:
    """What relevance is decided on: the notice and the whole submission."""
    buyer: str
    regime: str
    scope: str        # notice title and requirement text
    submission: str


@dataclass(frozen=True)
class Check:
    key: str
    topic: str
    text: str          # what the model checks the submission for
    background: str
    source: str
    url: str
    applies: Callable[[Case], bool]
    why: str           # shown when it applies
    why_not: str       # shown when it does not


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.I) is not None


PA2023 = lambda c: c.regime == "pa2023"  # noqa: E731
DEFENCE = lambda c: _has(r"defence|\bMOD\b", c.buyer) or c.regime == "dspcr"  # noqa: E731
GOODS = lambda c: _has(r"vehicle|fleet|van|truck|equipment|goods|supply", c.scope)  # noqa: E731
SUBCONTRACTS = lambda c: _has(r"subcontract", c.submission)  # noqa: E731
PRICES = lambda c: _has(r"£|\bprice|\bVAT\b|\binvoice", c.submission)  # noqa: E731
PERSONAL_DATA = lambda c: _has(r"personal data|data processing|patient records", c.scope + c.submission)  # noqa: E731
IP = lambda c: _has(r"software|research|design work|intellectual property|licen[cs]e", c.scope + c.submission)  # noqa: E731
DSPCR_ONLY = lambda c: c.regime == "dspcr"  # noqa: E731

ALWAYS_PA = ("Applies to every procurement under the Procurement Act 2023.",
             "The notice is not under the Procurement Act 2023.")
MOD = ("The buyer is the Ministry of Defence.", "The buyer is not a defence authority.")

LIBRARY: dict[str, Check] = {c.key: c for c in (
    Check("C01", "Exclusion grounds",
          "The supplier confirms that none of the mandatory or discretionary exclusion grounds apply to it, its "
          "connected persons or its subcontractors.",
          "Exclusion grounds include serious offences, insolvency, professional misconduct and poor past performance.",
          "Procurement Act 2023 guidance: Exclusions", GOV + "procure-phase/guidance-exclusions-html", PA2023, *ALWAYS_PA),
    Check("C02", "Debarment",
          "The supplier confirms that it is not on the central debarment list.",
          "Suppliers on the debarment list may be excluded from procurements by any contracting authority.",
          "Procurement Act 2023 guidance: Debarment", GOV + "procure-phase/guidance-debarment-html", PA2023, *ALWAYS_PA),
    Check("C03", "Financial standing",
          "The supplier gives evidence of its financial standing, such as audited accounts, turnover or insurance.",
          "Conditions of participation may ask for proof that the supplier can carry the contract financially.",
          "Procurement Act 2023 guidance: Conditions of Participation",
          GOV + "procure-phase/guidance-conditions-of-participation-html", PA2023, *ALWAYS_PA),
    Check("C04", "Technical ability",
          "The supplier gives evidence of relevant experience and technical ability to perform the contract.",
          "Conditions of participation may ask for past contracts, qualifications or quality systems.",
          "Procurement Act 2023 guidance: Conditions of Participation",
          GOV + "procure-phase/guidance-conditions-of-participation-html", PA2023, *ALWAYS_PA),
    Check("C05", "Conflicts of interest",
          "The supplier declares any conflicts of interest, or confirms that it has none.",
          "Suppliers must declare actual or potential conflicts so the buyer can manage them.",
          "Procurement Act 2023 guidance: Conflicts of Interest",
          GOV + "define-phase/guidance-conflicts-of-interest-html", PA2023, *ALWAYS_PA),
    Check("C06", "National security",
          "The supplier confirms that neither it nor its owners, directors or subcontractors are a threat to UK "
          "national security.",
          "National security is a discretionary exclusion ground, assessed with particular care for defence buyers.",
          "Procurement Act 2023 guidance: Exclusions Annex 2: National Security Grounds",
          GOV + "procure-phase/guidance-exclusions-annex-2-national-security-grounds-html", DEFENCE, *MOD),
    Check("C07", "Security measures",
          "The supplier commits to protect sensitive and classified information under the contract's security measures.",
          "Defence contracts may require the contractor to protect classified material and report security incidents.",
          "DEFCON 659 - Security Measures (archived MOD copy)", DEFCON + "659.pdf", DEFENCE, *MOD),
    Check("C08", "Cyber security",
          "The supplier commits to complete the MOD Cyber Security Model risk assessment and Supplier Assurance "
          "Questionnaire.",
          "MOD contracts use the Cyber Security Model (DEFCON 658); suppliers self-assess with a Supplier Assurance "
          "Questionnaire.",
          "MOD Cyber Security Model (DEFCON 658)", "https://www.gov.uk/guidance/cyber-security-model", DEFENCE, *MOD),
    Check("C09", "Contract records",
          "The supplier commits to keep contract records and make them available to the buyer.",
          "MOD contracts require the contractor to keep records of the contract and give the buyer access to them.",
          "DEFCON 609 - Contractor's Records (archived MOD copy)", DEFCON + "609.pdf", DEFENCE, *MOD),
    Check("C10", "Technical specification",
          "The supplier states that the goods meet the buyer's specification or an equivalent standard.",
          "Specifications refer to UK or international standards; equivalent standards must be accepted.",
          "Procurement Act 2023 guidance: Technical Specifications",
          GOV + "define-phase/guidance-technical-specifications-html", GOODS,
          "The notice buys goods (vehicles).", "The notice does not buy goods."),
    Check("C11", "Packaging and delivery",
          "The supplier describes how the goods will be packed and protected for delivery.",
          "Goods delivered to MOD must be packed to protect them in transit and storage.",
          "DEFCON 129 - Packaging (archived MOD copy)", DEFCON + "129.pdf", GOODS,
          "The notice buys goods that must be delivered.", "The notice does not buy goods."),
    Check("C12", "Performance measures",
          "The supplier commits to measurable delivery or service levels that the buyer can monitor.",
          "Contracts over £5 million generally need at least three key performance indicators.",
          "Procurement Act 2023 guidance: Key Performance Indicators",
          GOV + "manage-phase/guidance-key-performance-indicators-html", GOODS,
          "A fleet contract with after-sales support is managed against performance measures.",
          "The notice does not buy goods or services to be managed."),
    Check("C13", "Paying subcontractors",
          "The supplier commits to pay its subcontractors within 30 days of receiving a valid invoice.",
          "Public contracts require suppliers to pay relevant subcontractors within 30 days.",
          "Procurement Act 2023 guidance: Electronic Invoicing and Payment",
          GOV + "manage-phase/guidance-electronic-invoicing-and-payment-html", SUBCONTRACTS,
          "Your submission uses a subcontractor.", "Your submission uses no subcontractors."),
    Check("C14", "Social value",
          "The supplier describes the social value it will deliver, such as local jobs, skills or training.",
          "The National Procurement Policy Statement asks buyers to consider wider social and economic benefits.",
          "Procurement Act 2023 guidance: National Procurement Policy Statement",
          GOV + "plan-phase/guidance-national-procurement-policy-statement-html", PA2023, *ALWAYS_PA),
    Check("C15", "Personal data",
          "The supplier commits to protect personal data processed under the contract.",
          "Where personal data is processed for the buyer, DEFCON 532B sets data protection obligations.",
          "DEFCON 532B - Protection of Personal Data (archived MOD copy)", DEFCON + "532b.pdf", PERSONAL_DATA,
          "The contract involves personal data.", "Neither the notice nor your submission involves personal data."),
    Check("C16", "Third-party intellectual property",
          "The supplier declares any third-party intellectual property used and its restrictions.",
          "DEFCON 632 covers rights and restrictions on third-party intellectual property.",
          "DEFCON 632 - Third Party Intellectual Property (archived MOD copy)", DEFCON + "632.pdf", IP,
          "The contract involves intellectual property.", "Off-the-shelf goods: no intellectual property is created or licensed."),
    Check("C17", "Ownership of results",
          "The supplier accepts that intellectual property created under the contract vests in the buyer.",
          "DEFCON 703 vests intellectual property generated under the contract in the Authority.",
          "DEFCON 703 - IPR Vesting in the Authority (archived MOD copy)", DEFCON + "703.pdf", IP,
          "The contract creates intellectual property.", "No design or research work is bought."),
    Check("C18", "VAT",
          "The supplier states whether its prices include VAT.",
          "DEFCON 513 sets how VAT is treated in MOD contract prices.",
          "DEFCON 513 - Value Added Tax (archived MOD copy)", DEFCON + "513.pdf", PRICES,
          "Your submission contains prices.", "Your submission contains no prices yet."),
    Check("C19", "Electronic invoicing",
          "The supplier confirms that it can submit electronic invoices in the buyer's format.",
          "Contracting authorities must accept electronic invoices that meet the required standard.",
          "Procurement Act 2023 guidance: Electronic Invoicing and Payment",
          GOV + "manage-phase/guidance-electronic-invoicing-and-payment-html", PRICES,
          "Your submission contains prices or invoicing terms.", "Your submission contains no prices or invoicing terms yet."),
    Check("C20", "Security of supply (DSPCR)",
          "The supplier shows it can secure supply of the goods during a crisis.",
          "Under the DSPCR, buyers may require guarantees of security of supply.",
          "DSPCR Chapter 13: security of supply", DSPCR + "dspcr-chapter-13-security-of-supply", DSPCR_ONLY,
          "The notice is under the DSPCR.", "The notice is under the Procurement Act 2023, not the DSPCR."),
    Check("C21", "Subcontracting (DSPCR)",
          "The supplier states the share of the contract it will subcontract and to whom.",
          "Under the DSPCR, buyers may ask for subcontracting plans and require competition for subcontracts.",
          "DSPCR Chapter 14: subcontracting", DSPCR + "dspcr-chapter-14-subcontracting-under-the-dspcr", DSPCR_ONLY,
          "The notice is under the DSPCR.", "The notice is under the Procurement Act 2023, not the DSPCR."),
    Check("C22", "Security of information (DSPCR)",
          "The supplier shows it can protect classified information to the level the buyer requires.",
          "Under the DSPCR, buyers may require evidence of capability to safeguard classified information.",
          "DSPCR Chapter 12: security of information", DSPCR + "dspcr-chapter-12-security-of-information", DSPCR_ONLY,
          "The notice is under the DSPCR.", "The notice is under the Procurement Act 2023, not the DSPCR."),
)}


def case(notice, submission: str) -> Case:
    scope = " ".join([notice.title, *notice.requirements.values()])
    return Case(notice.buyer, notice.regime, scope, submission)


def relevant(c: Case) -> tuple[dict[str, Check], dict[str, Check]]:
    """(checks that apply, checks left out), each keyed by ID in library order."""
    applies = {k: check for k, check in LIBRARY.items() if check.applies(c)}
    return applies, {k: check for k, check in LIBRARY.items() if k not in applies}
