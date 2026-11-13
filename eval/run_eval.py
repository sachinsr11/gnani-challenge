"""Compare Thedu search with plain keyword search (BM25 on raw text).

Engines
  keyword          BM25 over raw text, exact tokens (typical CRM search)
  thedu            Tanglish phonetic + fuzzy matcher over Roman and English views
  thedu+expand     thedu, plus LLM rewrites of the query into English and Tanglish

Scopes
  customer         search within the customer the query was written for
                   (gold labels were drafted per customer, so this is the fair score)
  global           search across all customers (stricter: other customers' lines
                   that also answer the query count as misses)

Metrics: Recall@5, Hit@1, MRR. Writes eval/REPORT.md, including every query
where Thedu misses, so failures stay visible.

Usage: .venv/Scripts/python -m eval.run_eval
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from app import db, llm
from app.search import KeywordSearch, TheduSearch

HERE = Path(__file__).parent
K = 5


def metrics(ids: list[str], gold: set[str]) -> dict:
    top = ids[:K]
    return {
        "recall": len(gold & set(top)) / len(gold),
        "hit1": float(bool(ids) and ids[0] in gold),
        "mrr": next((1 / (r + 1) for r, i in enumerate(ids) if i in gold), 0.0),
        "top": top,
    }


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def main() -> None:
    queries = [json.loads(x) for x in (HERE / "queries.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    items = db.all_items(source="seed")  # uploads added through the app never change the eval
    by_id = {i["item_id"]: i for i in items}
    kw, th = KeywordSearch(items), TheduSearch(items)
    expansions = [llm.expand_query(q["query"]) for q in queries]

    engines = {
        "keyword": lambda q, e, cid: kw.search(q, 10, customer_id=cid),
        "thedu": lambda q, e, cid: th.search(q, 10, customer_id=cid),
        "thedu+expand": lambda q, e, cid: th.search(q, 10, customer_id=cid, expansions=e),
    }
    results: dict[str, dict[str, list[dict]]] = {}
    for scope in ("customer", "global"):
        results[scope] = {}
        for name, fn in engines.items():
            rs = []
            for q, e in zip(queries, expansions):
                cid = q["customer_id"] if scope == "customer" else None
                ids = [h.item["item_id"] for h in fn(q["query"], e, cid)]
                rs.append(metrics(ids, set(q["gold"])))
            results[scope][name] = rs

    def table(scope: str, subset: list[int]) -> list[str]:
        rows = ["| Engine | Recall@5 | Hit@1 | MRR |", "| --- | --- | --- | --- |"]
        for name, rs in results[scope].items():
            sel = [rs[i] for i in subset]
            rows.append(
                f"| {name} | {mean([r['recall'] for r in sel]):.2f} | "
                f"{mean([r['hit1'] for r in sel]):.2f} | {mean([r['mrr'] for r in sel]):.2f} |"
            )
        return rows

    allq = list(range(len(queries)))
    styles: dict[str, list[int]] = defaultdict(list)
    for i, q in enumerate(queries):
        styles[q["style"]].append(i)

    n_calls = sum(i["kind"] == "call_line" for i in items)
    out = [
        "# Search evaluation: Thedu vs keyword search",
        "",
        f"{len(queries)} queries over {len(items)} items ({n_calls} call lines transcribed by "
        f"Prisma v3.0, {len(items) - n_calls} SMS/WhatsApp messages), 8 synthetic customers.",
        "",
        "- **keyword**: BM25 over the raw text as transcribed or typed. This is what a typical CRM search does.",
        "- **thedu**: Tanglish phonetic keys + vowel-less skeletons + fuzzy match, over the Roman and English views.",
        "- **thedu+expand**: thedu, plus the query rewritten into English and Tanglish by an LLM.",
        "",
        "Queries and gold labels were drafted by an LLM from each customer's timeline "
        "(`eval/make_queries.py`), so they may contain labelling mistakes. The set is small and "
        "synthetic: treat the numbers as indicative, not as a benchmark.",
        "",
        "## Within the customer (primary)",
        "",
        *table("customer", allq),
        "",
        "## Across all customers",
        "",
        "Stricter. Many customers share phrases like *approval innum varala*, and the gold labels "
        "only list the intended customer's items, so correct answers from other customers count as misses.",
        "",
        *table("global", allq),
        "",
        "## By query style (within customer)",
        "",
    ]
    for style, idx in sorted(styles.items()):
        out += [f"### {style} ({len(idx)} queries)", "", *table("customer", idx), ""]

    best = results["customer"]["thedu+expand"]
    lex = results["customer"]["thedu"]
    base = results["customer"]["keyword"]
    misses = [i for i in allq if best[i]["recall"] < 1.0]
    out += [
        "## Where Thedu (+expand) fails or is incomplete (within customer)",
        "",
        f"{len(misses)} of {len(queries)} queries have Recall@5 < 1.",
        "",
    ]
    for i in misses:
        q = queries[i]
        top1 = best[i]["top"][0] if best[i]["top"] else None
        out += [
            f"- **`{q['query']}`** ({q['style']}): recall {best[i]['recall']:.2f} "
            f"(lexical {lex[i]['recall']:.2f}, keyword {base[i]['recall']:.2f}). "
            f"Expansions: {'; '.join(expansions[i]) or 'none'}",
            *[f"  - missed `{g}`: {by_id[g]['text_raw'][:110]}" for g in q["gold"] if g not in best[i]["top"]],
            f"  - top-1 `{top1}`: {by_id[top1]['text_raw'][:90]}" if top1 else "  - no results",
        ]
    wins = [i for i in allq if base[i]["recall"] > best[i]["recall"]]
    out += ["", "## Where keyword search beats Thedu (+expand)", "", f"{len(wins)} queries.", ""]
    out += [f"- `{queries[i]['query']}`: keyword {base[i]['recall']:.2f} vs Thedu {best[i]['recall']:.2f}" for i in wins]

    (HERE / "REPORT.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    for scope, engines_rs in results.items():
        for name, rs in engines_rs.items():
            print(
                f"{scope:8s} {name:13s} R@5={mean([r['recall'] for r in rs]):.2f} "
                f"Hit@1={mean([r['hit1'] for r in rs]):.2f} MRR={mean([r['mrr'] for r in rs]):.2f}"
            )
    print("wrote eval/REPORT.md")


if __name__ == "__main__":
    main()
