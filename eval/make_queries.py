"""Draft eval queries with gold labels from the ingested items.

For each customer, an LLM sees the timeline (item ids + text) and writes
queries the way a supervisor would type them: Tanglish with *different*
spellings from the documents, English paraphrases, and Tamil script. Each
query lists the item ids that answer it. The output is a draft: review
eval/queries.jsonl by hand before trusting the numbers.

Usage: .venv/Scripts/python -m eval.make_queries
"""

from __future__ import annotations

import json
from pathlib import Path

from app import db, llm

OUT = Path(__file__).parent / "queries.jsonl"

PROMPT = """Below is one customer's timeline from a Tamil Nadu insurance claims desk.
Each line is: item_id | kind | text.

{timeline}

Write 5 search queries a claims supervisor might type to find specific lines here:
- 2 queries in casual Tanglish (Roman letters) that deliberately spell Tamil words
  DIFFERENTLY from how they appear in the lines (e.g. innum->inum, varala->varla,
  seekiram->sikram, panunga->pannunga, aagala->agala) or use Tamil words for a line
  that is written in Tamil script.
- 1 query in Tamil script.
- 1 query in plain English that paraphrases (not copies) a Tamil/Tanglish line.
- 1 mixed Tanglish+English query.
Queries are 2-6 words, never include the claim id, customer name or phone number.
For each, list ALL item_ids from this timeline that genuinely answer it (1-4 ids).

Return JSON {{"queries": [{{"query": str, "style": "tanglish"|"tamil"|"english"|"mixed", "gold": [item_id, ...]}}]}}
"""


def main() -> None:
    rows = []
    for c in db.customers():
        items = db.timeline(c["customer_id"])
        timeline = "\n".join(f"{i['item_id']} | {i['kind']} | {i['text_raw']}" for i in items)
        valid = {i["item_id"] for i in items}
        out = llm.generate_json(PROMPT.format(timeline=timeline))
        for q in out.get("queries", []):
            gold = [g for g in q.get("gold", []) if g in valid]
            if q.get("query") and gold:
                rows.append({"customer_id": c["customer_id"], "query": q["query"], "style": q.get("style", "?"), "gold": gold})
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} queries to {OUT}")


if __name__ == "__main__":
    main()
