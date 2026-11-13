# Search evaluation: Thedu vs keyword search

40 queries over 122 items (68 call lines transcribed by Prisma v3.0, 54 SMS/WhatsApp messages), 8 synthetic customers.

- **keyword**: BM25 over the raw text as transcribed or typed. This is what a typical CRM search does.
- **thedu**: Tanglish phonetic keys + vowel-less skeletons + fuzzy match, over the Roman and English views.
- **thedu+expand**: thedu, plus the query rewritten into English and Tanglish by an LLM.

Queries and gold labels were drafted by an LLM from each customer's timeline (`eval/make_queries.py`), so they may contain labelling mistakes. The set is small and synthetic: treat the numbers as indicative, not as a benchmark.

## Within the customer (primary)

| Engine | Recall@5 | Hit@1 | MRR |
| --- | --- | --- | --- |
| keyword | 0.92 | 0.72 | 0.82 |
| thedu | 0.91 | 0.82 | 0.88 |
| thedu+expand | 0.96 | 0.88 | 0.91 |

## Across all customers

Stricter. Many customers share phrases like *approval innum varala*, and the gold labels only list the intended customer's items, so correct answers from other customers count as misses.

| Engine | Recall@5 | Hit@1 | MRR |
| --- | --- | --- | --- |
| keyword | 0.77 | 0.47 | 0.63 |
| thedu | 0.86 | 0.62 | 0.74 |
| thedu+expand | 0.86 | 0.72 | 0.81 |

## By query style (within customer)

### english (8 queries)

| Engine | Recall@5 | Hit@1 | MRR |
| --- | --- | --- | --- |
| keyword | 0.94 | 0.38 | 0.59 |
| thedu | 0.78 | 0.38 | 0.57 |
| thedu+expand | 0.78 | 0.62 | 0.69 |

### mixed (8 queries)

| Engine | Recall@5 | Hit@1 | MRR |
| --- | --- | --- | --- |
| keyword | 0.96 | 0.88 | 0.94 |
| thedu | 1.00 | 1.00 | 1.00 |
| thedu+expand | 1.00 | 1.00 | 1.00 |

### tamil (8 queries)

| Engine | Recall@5 | Hit@1 | MRR |
| --- | --- | --- | --- |
| keyword | 0.88 | 0.88 | 0.88 |
| thedu | 0.79 | 0.88 | 0.88 |
| thedu+expand | 1.00 | 1.00 | 1.00 |

### tanglish (16 queries)

| Engine | Recall@5 | Hit@1 | MRR |
| --- | --- | --- | --- |
| keyword | 0.91 | 0.75 | 0.84 |
| thedu | 1.00 | 0.94 | 0.97 |
| thedu+expand | 1.00 | 0.88 | 0.94 |

## Where Thedu (+expand) fails or is incomplete (within customer)

2 of 40 queries have Recall@5 < 1.

- **`How to submit missing hospital documents?`** (english): recall 0.25 (lexical 0.25, keyword 0.50). Expansions: Submit missing claim documents; Missing claim documents submit pannunga
  - missed `C02-m4`: Portal-la summary and bills upload pannunga.
  - missed `C02-m5`: I will send pdf soon from Kumaraswamy, innoru day la.
  - missed `C02-call1-L05`: Hospital oda medical officer kittaa contact pannunga. Summary and bills issue solraranga. PDF format la upload
  - top-1 `C02-call1-L03`: Sorry, I'm looking for missing documents. Submit pannna mudiyuma?
- **`When will the payment be made?`** (english): recall 0.00 (lexical 0.00, keyword 1.00). Expansions: Claim payment date?; Claim payment eppadi?
  - missed `C06-m8`: Amount will be credited by tomorrow end of day.
  - top-1 `C06-call1-L00`: நில்கிரி Health Insurance-ல வணக்கம், நான் ரமேஷ், நீங்க எப்படி இருக்கீங்க?

## Where keyword search beats Thedu (+expand)

2 queries.

- `How to submit missing hospital documents?`: keyword 0.50 vs Thedu 0.25
- `When will the payment be made?`: keyword 1.00 vs Thedu 0.00
