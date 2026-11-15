# Thedu (தேடு): solution pitch

**One spelling-tolerant search across call transcripts, SMS and WhatsApp for Tamil–English (Tanglish) claims desks.** Built on Gnani Prisma v3.0 and Gnani Timbre v3.0.

## Problem
Customers speak Tamil on calls but type it in Roman letters on SMS and WhatsApp, with no fixed spelling: *inum*, *innum* and *இன்னும்* are one word. CRM search matches exact tokens, so it misses most of the conversation. **Users:** claims supervisors and QA teams at insurers, TPAs and contact centres.

## Solution
- One query finds the matching **call line, SMS and WhatsApp message**, however each is spelled.
- **One timeline per customer**; calls play from the **exact second** of the matched line.
- **Original, Roman and English views** of every line, for staff who don't read Tamil script.
- A **Tamil case summary** read aloud by Gnani Timbre.
- **Live ingest:** upload a call and it's searchable in about 20 s.

## How it works
- **Prisma v3.0 Batch STT:** `ta-IN,en-IN` with `codemix`. Stereo uses `multi_channel` (speaker from the channel); mono uses `speakers=2`. Segment timestamps drive seek-to-line.
- **Normalisation:** a context-aware Tamil→Roman transliterator, plus an LLM English view.
- **Phonetic keys:** merge th/t/d, zh/l, ee/i, oo/u, collapse doubles, and add a vowel-less skeleton. Tamil script, Tanglish and English meet in one index.
- **Scoring:** IDF-weighted query coverage. Each token scores 1.0 for an exact key, 0.8 for a skeleton match, or 0.6 × fuzzy ratio. Optional LLM query rewrites are scored at 0.9.
- **Serving:** FastAPI + SQLite and a vanilla-JS UI. Uploads run as a background Prisma job, then the index is rebuilt. Gnani calls go through a rate-limited queue with a disk cache.

## Results
On 40 queries, Thedu ranks the right answer first **72%** of the time across all customers, against **47%** for BM25 keyword search. On Tanglish queries it's **94% vs 75%**. BM25 still has higher recall on plain-English queries. The data is synthetic; the full report is in `eval/REPORT.md`.

**Stack:** Python, FastAPI, SQLite, RapidFuzz, vanilla JS; Groq/Gemini for translation and summaries. **Demo:** https://x.com/Sachin1614728/status/2121898750541234367
