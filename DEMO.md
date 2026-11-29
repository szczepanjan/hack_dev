# Pitch demo: Bid Readiness (about 3 minutes)

## Before the meeting

1. Start the app and open http://localhost:8501. The sidebar should say **Engine ready**.
2. Do one full run of the sample so the model is warm. The first run after a restart is slower.
3. Close other heavy apps. A run takes about 80 seconds on an Apple-silicon Mac (11 requirements + 14 compliance rules). For the pitch, run it once just before you present; the result stays on the page.

## The example

- **Buyer's notice:** a real, public Find a Tender pipeline notice, *British Gurkhas Nepal White Fleet Vehicle Replacement* (019426-2025), from the Ministry of Defence. 11 vehicle lines.
- **Submission:** synthetic, four documents from the fictional *Annapurna Fleet Services*: Technical response, Delivery and service plan, Selection questionnaire, Company profile.
- **Compliance:** 22 rules are built into the model. For this case 14 apply (Procurement Act basics, MOD rules, goods delivery, a subcontractor is used) and 8 are left out with a reason (no prices yet, no personal data, no IP, not a DSPCR notice).

| Line | What's wrong | Shown as |
|---|---|---|
| R3 | Single cab offered, dual cab required | Missing: mentioned, but not as the buyer asks |
| R4 | 2 ambulances offered, 3 required | Missing: mentioned, but not as the buyer asks |
| R11 | Water tanker not offered | Missing: not found in your submission |
| C03 | No evidence of financial standing | Missing: not found |
| C08 | No commitment to the MOD Cyber Security Model | Missing: not found |
| C13 | No promise to pay the subcontractor within 30 days | Missing: not found |

Everything else is Existing: 8 of 11 requirements, 11 of 14 compliance rules.

## Talk track

1. **The problem.** "Suppliers to defence write bids of many documents against long notices and a thicket of rules. One wrong number or missing declaration can sink a bid, and you find out after submission."
2. **Load the sample** (*Load sample notice and submission*). "The buyer's notice comes straight from Find a Tender. The bid is four documents, one tab each."
3. **Compliance that applies.** Point at the panel: "The model has 22 compliance rules built in. For this case, 14 apply. It knows the buyer is the MOD, that this is a goods contract, and that the bid uses a subcontractor. And it tells you why the other 8 don't apply."
4. **Run it** (*Check my submission*, about 80 s, with a live counter). "All on this laptop. The bid never leaves the machine."
5. **Results.** "8 of 11 requirements are in the bid, and 11 of 14 compliance rules."
6. **Click R3.** The Technical response opens at the exact sentence, highlighted: "Single cab offered, the buyer asked for dual cab." Click **Buyer's notice · R3** to show the same line in the notice and the link to Find a Tender.
7. **Click C13.** "There's a subcontractor, so the 30-day payment rule applies, and the bid doesn't commit to it." Click **Rule source** to show the GOV.UK guidance.
8. **Close.** *Download readiness check*: "a checklist the bid team works through before submitting."

## Roadmap line (say at the close)

"Today the compliance checklist is built into a custom on-device model. Next we fine-tune it (LoRA, on Apple silicon) on real bids and their outcomes, so it learns each buyer's rules rather than just reading them."

## Things to say carefully

- Say "custom model with the compliance rules built in". It is **not fine-tuned yet**; fine-tuning is the roadmap.

- The headline is a **count of rows**, not a chance of winning. The page says so.
- The notice is real and public. The draft and supplier are made up for the demo.
- The local model can occasionally cite a similar passage. Every finding shows its quote, so a person can check it in seconds.
