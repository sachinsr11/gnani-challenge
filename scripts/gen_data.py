"""Generate synthetic claims-desk data: customers, call scripts, SMS and WhatsApp.

Everything is fictional: the insurer ("Nilgiri Health Insurance"), the customers,
their phone numbers (+91-90000-xxxxx), policy and claim IDs. Messages are
deliberately written with inconsistent Tanglish spellings, some in Tamil
script, so that plain keyword search struggles the way it does in real CRMs.

Output: data/synthetic.json

Usage: .venv/Scripts/python -m scripts.gen_data [--n 8]
"""

from __future__ import annotations

import argparse
import json
import logging

from app import llm
from app.config import DATA_DIR

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

INSURER = "Nilgiri Health Insurance"

SCENARIOS = [
    "cashless pre-authorisation pending while patient is admitted; hospital waiting for approval",
    "reimbursement claim stuck because discharge summary and original bills are missing",
    "claim partially rejected due to room rent cap; customer angry about deduction amount",
    "customer wants cashless enhancement after surgery cost increased beyond initial approval",
    "claim rejected citing pre-existing disease waiting period; customer disputes it",
    "approved claim amount not yet credited to bank account after 10 days",
    "policy renewal grace period confusion; customer worried claim will not be covered",
    "maternity claim query about which documents and hospital bills are needed",
]

# Alternating male/female to match CUSTOMER_VOICES in synth_calls.py.
NAMES = [
    "Murugan Selvaraj", "Meenakshi Sundaram", "Senthil Kumar", "Priya Ramalingam",
    "Selvam Arumugam", "Revathi Natarajan", "Karthikeyan Pandian", "Kowsalya Ramesh",
]

SYSTEM = (
    "You write realistic synthetic test data for a Tamil Nadu health-insurance claims "
    "desk. Customers speak Tanglish: Tamil mixed with English insurance words. "
    "All people, numbers and IDs are fictional. Never use real company names other "
    f"than the fictional insurer '{INSURER}'."
)

PROMPT = """Create one customer case for this scenario: {scenario}

Customer index: {idx}. Use customer_id "C{idx:02d}", claim_id "CL-{claim}",
policy "NHI-{policy}", phone "+91-90000-{phone}". The customer's name is "{name}".

Return JSON:
{{
  "customer_id": str, "name": str, "phone": str, "policy": str, "claim_id": str,
  "hospital": str (fictional hospital in a Tamil Nadu town),
  "issue": str (one English sentence),
  "calls": [
    {{
      "call_id": "C{idx:02d}-call1",
      "date": "2026-11-0X HH:MM",
      "turns": [{{"speaker": "agent"|"customer", "text": str}}]
    }}
  ],
  "messages": [
    {{"msg_id": "C{idx:02d}-m1", "channel": "sms"|"whatsapp", "direction": "in"|"out",
      "date": "2026-11-0X HH:MM", "text": str}}
  ]
}}

Rules:
- 1 or 2 calls. Each call 6-9 turns, starting with the agent greeting for {insurer}.
  Call turns are spoken Tanglish written in ROMAN letters (this is fed to a TTS
  engine), one or two short sentences each, no emojis, numbers spoken naturally.
  Both agent and customer speak MOSTLY TAMIL (at least 70% Tamil words, Tamil
  grammar and verbs) with only English insurance/hospital terms mixed in, e.g.
  "Sir, unga cashless request innum pending la irukku, hospital kitta pesitu
  sollren." Do NOT write full English sentences.
- 5-8 messages across sms and whatsapp. Inbound messages are typed by the customer
  in casual Tanglish with INCONSISTENT spellings across messages (e.g. inum/innum,
  varala/varla, seekiram/sikram, pannunga/panunga, approvel/approval), sometimes
  short forms (pls, ok, tq) and at least one inbound message fully in Tamil script.
  Inbound messages are mostly Tamil words too, not English sentences.
  Outbound messages are short agent/system updates, half in English, half in Tanglish.
- Messages and calls must refer to the same facts (claim id, amounts, documents,
  hospital) so a supervisor could search across them.
- Dates between 2026-11-02 and 2026-11-10, in chronological order overall.
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=len(SCENARIOS))
    args = ap.parse_args()

    customers = []
    for i, scenario in enumerate(SCENARIOS[: args.n], start=1):
        logging.info("customer %d: %s", i, scenario[:60])
        case = llm.generate_json(
            PROMPT.format(
                scenario=scenario,
                idx=i,
                name=NAMES[(i - 1) % len(NAMES)],
                claim=4500 + i * 37,
                policy=230000 + i * 911,
                phone=f"{10000 + i * 123:05d}",
                insurer=INSURER,
            ),
            system=SYSTEM,
        )
        case["scenario"] = scenario
        customers.append(case)

    out = DATA_DIR / "synthetic.json"
    out.write_text(json.dumps({"insurer": INSURER, "customers": customers}, ensure_ascii=False, indent=2), encoding="utf-8")
    n_calls = sum(len(c.get("calls", [])) for c in customers)
    n_msgs = sum(len(c.get("messages", [])) for c in customers)
    logging.info("wrote %s: %d customers, %d calls, %d messages", out, len(customers), n_calls, n_msgs)


if __name__ == "__main__":
    main()
