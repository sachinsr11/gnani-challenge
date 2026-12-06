# Thedu (தேடு): one search box for calls, SMS and WhatsApp in Tanglish

> *Thedu* means "search" in Tamil.
>
> **One-page solution pitch: [PITCH.md](PITCH.md)**

**Launch film:** [Thedu on X](https://x.com/Sachin1614728/status/2121898750541234367) — the ~86-second launch film, narrated by Gnani (Timbre v3.0) with a real call line and a Tamil case summary.

At a health-insurance claims desk in Tamil Nadu, customers **speak Tamil on calls** but **type Tamil in English letters** in SMS and WhatsApp, with no standard spelling. *inum*, *innum* and *இன்னும்* all mean "still", yet a CRM treats them as three unrelated words. Supervisors can't search calls and messages together, and those who don't read Tamil script can't review calls at all.

**Thedu fixes that:**

1. **Gnani Prisma v3.0** transcribes each call from a stereo recording. The agent is on one channel and the customer on the other, so every line has a speaker and a timestamp.
2. Every call line and message gets three views: the **original** text, a **Roman (Tanglish)** view, and an **English** view.
3. A **spelling-tolerant Tanglish matcher** lets one query, such as `cashless approval inum varala`, find the matching call line, SMS and WhatsApp message, however each one spells it.
4. The supervisor sees **one timeline per customer**. Clicking a call line plays the recording **from that exact second**.
5. **Gnani Timbre v3.0** reads a short **Tamil case summary** aloud.
6. **New calls and messages can be added in the app.** Upload a recording and Gnani Prisma transcribes it live (about 20–40 s); add an SMS or WhatsApp message and it's searchable at once.

All data is **synthetic**: a fictional insurer (*Nilgiri Health Insurance*), invented customers, `+91-90000-xxxxx` phone numbers, and calls voiced by Timbre. There are no real calls, phone numbers or ID numbers.

---

## Gnani models used

| Model | API | What Thedu uses it for |
| --- | --- | --- |
| **Prisma v3.0** (STT) | Batch STT, `format="codemix"`, `language_code="ta-IN,en-IN"`; `multi_channel=True` for stereo, `speakers=2` for mono | Transcribing call recordings, both the seed calls and **calls uploaded live in the app**. Speaker comes from the channel (stereo) or Prisma's diarisation (mono), timestamps come per segment, and English insurance terms stay in Latin script |
| **Prisma v3.0 / v2.5** (STT) | REST and WebSocket streaming | Compared in the [STT spike](docs/stt-findings.md) |
| **Timbre v3.0** (TTS) | REST `/api/v1/tts/inference` | Voicing the synthetic calls (agent: Kalpana; customers: 8 different voices, 8 kHz, light line noise) and reading the Tamil case summary |

The LLM is Groq `openai/gpt-oss-120b`, with Gemini as fallback; Gnani's Evon has no hosted API yet. It does four jobs:
- writing the synthetic scripts,
- translating lines into English,
- rewriting search queries,
- writing the case summary.

All speech work is done by Gnani models.

## How it works

```
 synthetic.json ──► Timbre v3.0 ──► stereo call.wav (agent L / customer R, 8 kHz + noise)
 (LLM-written                                │
  calls + SMS +                              ▼
  WhatsApp)                    Prisma v3.0 Batch STT (multi_channel, codemix)
       │                                     │  segments: start, end, speaker, text
       └──────────────┬──────────────────────┘
                      ▼
          items: call lines / SMS / WhatsApp
          + Roman view (Tamil→Tanglish transliterator, app/normalize.py)
          + English view (LLM)
                      │
                      ▼
          SQLite  ──►  FastAPI  ──►  web UI (search, timeline, play-from-second)
                      │
       query ──► Tanglish phonetic keys + skeletons + fuzzy  ──► ranked hits
             └─► (optional) LLM rewrite into English + Tanglish ─┘
```

### The Tanglish matcher (`app/normalize.py`, `app/search.py`)

Each token, in Tamil script or Roman letters, is mapped onto a coarse **phonetic key**:

1. **Tamil script → readable Tanglish.** The rules depend on context. Consonants are voiced after nasals (`பண்ணுங்க → pannunga`) and softened between vowels (`ஆகுது → aagudhu`), while doubled stops stay hard (`ஆகிட்டேன் → aagitten`).
2. **Merge sounds that Tanglish spellers mix up:**
   - `th / t / d / dh`
   - `zh / l / z`
   - `ch / s / j`
   - `w / v`
   - `b / p`
   - `g / k`
   - `ee / i`
   - `oo / u`
   - `ai / e`
3. **Collapse doubled letters** and drop a trailing *u*.

After this, `inum`, `innum`, `innumm` and `இன்னும்` share one key. A **vowel-less skeleton** adds a looser match (`varala` ≈ `varla`), and rapidfuzz catches what's left.

**Scoring.** Each item is scored by how much of the query it covers, with each query word weighted by IDF. Both the Roman and English views are indexed. As an option, an LLM rewrites the query into English and Tanglish, so `திருமண சான்று` can find "marriage certificate" and an English question can find a Tamil line.

## Results

### Prisma on Tamil / Tanglish ([docs/stt-findings.md](docs/stt-findings.md))

Discord reports mentioned `ta-IN` returning 504s, so we tested 10 STT paths on a synthetic Tanglish call before building anything. **All of them worked, with no 504s.**

- **Batch v3.0 on stereo audio** gave exact speaker turns and timestamps.
- **Codemix** kept *cashless*, *approval* and *discharge summary* in English.

Recognition errors we saw are listed in that file. For example, *nethu* ("yesterday") was heard as *நிறுத்து* ("stop").

### Search quality ([eval/REPORT.md](eval/REPORT.md))

**Test set:**
- 40 queries over 122 items: 68 call lines transcribed by Prisma, and 54 SMS/WhatsApp messages.
- Query styles: Tanglish with deliberately different spellings, Tamil script, English paraphrases, and mixed.
- **Baseline:** BM25 over the raw text, which is what a typical CRM search does.

| Engine | Within customer: Recall@5 | Hit@1 | MRR | Across all customers: Recall@5 | Hit@1 | MRR |
| --- | --- | --- | --- | --- | --- | --- |
| Keyword (BM25) | 0.92 | 0.72 | 0.82 | 0.77 | 0.47 | 0.63 |
| Thedu | 0.91 | 0.82 | 0.88 | 0.86 | 0.62 | 0.74 |
| **Thedu + query expansion** | **0.96** | **0.88** | **0.91** | **0.86** | **0.72** | **0.81** |

**What this means:**
- **Tanglish queries** benefit most: Hit@1 is 0.94 vs 0.75 for keyword search.
- **Across all customers**, the right line comes first 72% of the time with Thedu + expansion, against 47% for keyword search.

**Where Thedu loses, stated plainly:**
- **Plain-English queries.** Keyword search has better Recall@5 (0.94 vs 0.78), because English words are spelled consistently and fuzzy matching adds noise. Thedu + expansion still puts the right answer first more often (Hit@1 0.62 vs 0.38).
- **Without expansion, Tamil-script queries** looking for different words with the same meaning (e.g. *மூல பில்லுகள்* for "original bills") fail. Lexical matching can't bridge meaning; expansion fixes these (Recall@5 1.00).
- **Speech recognition errors carry through.** A misheard word (*nethu* → *niruthu*) can't be found by its real spelling.
- **The test set itself has limits.** Queries and gold labels were drafted by an LLM and the set is small, so treat the numbers as indicative. Every failing query is listed in the report.

## Add your own calls and messages

On any customer's page, the **Add to this timeline** card has two options:

- **Upload a call.** WAV, MP3, OGG or FLAC, up to 10 MB and 15 minutes.
  - **Stereo** files are read as agent on the left channel, customer on the right.
  - **Mono** files go through Prisma's speaker separation. The first speaker heard is labelled the agent, and the call is marked "speaker labels estimated".
  - Gnani Prisma v3.0 transcribes it in the background while the page shows progress. The lines then appear in the timeline with timestamps, Roman and English views, and play-from-second.
  - Murugan Selvaraj's page offers a **sample call** (`static/samples/sample-call-C01.wav`, made by `scripts/make_sample_call.py`), so no recording of your own is needed.
- **Add a message.** SMS or WhatsApp, from the customer or the desk. It's searchable as soon as it's added.

Added items carry an "Added" or "Uploaded" label. They're stored apart from the seed data (`source='upload'`), so **the evaluation never includes them**. **Reset demo data** in the footer removes them all. Use made-up calls only: recordings are sent to Gnani for transcription.

API, for reference:

| Endpoint | What it does |
| --- | --- |
| `POST /api/customers/{id}/calls` | Multipart `file` (+ optional `started_at`). Returns a job; Prisma runs in the background |
| `GET /api/jobs/{job_id}` | `queued` → `transcribing` → `translating` → `done` / `error` |
| `POST /api/customers/{id}/messages` | JSON `{channel: sms\|whatsapp, direction: in\|out, text, ts?}` |
| `POST /api/demo/reset` | Removes everything added through the app |

## Run it

You need Python 3.10 or newer. The repo ships with the generated data (`data/thedu.db`, `data/audio/calls/`), so **search and playback work without API keys**. The Tamil summary and query expansion need keys.

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt        # Windows (use .venv/bin on macOS/Linux)
cp .env.example .env                                 # add GNANI_API_KEY, GROQ_API_KEY and/or GEMINI_API_KEY
.venv/Scripts/uvicorn app.main:app --port 8765
```

Open http://localhost:8765.

**Rebuild everything from scratch.** This uses Gnani credits; responses are cached in `data/cache/`.

```bash
.venv/Scripts/python -m scripts.stt_spike      # optional: compare STT paths -> docs/stt-spike-raw.md
.venv/Scripts/python -m scripts.gen_data       # LLM writes 8 synthetic cases -> data/synthetic.json
.venv/Scripts/python -m scripts.synth_calls    # Timbre voices the calls -> data/audio/calls/
.venv/Scripts/python -m scripts.ingest         # Prisma transcribes, builds data/thedu.db
.venv/Scripts/python -m eval.make_queries      # draft eval queries (review by hand!)
.venv/Scripts/python -m eval.run_eval          # -> eval/REPORT.md
.venv/Scripts/python -m scripts.make_sample_call  # Timbre voices the upload sample call
.venv/Scripts/python -m pytest -q              # normaliser + upload API tests
```

## Project layout

```
app/
  main.py        FastAPI: search, timeline, summary, call upload jobs, messages, demo reset
  ingest_lib.py  Shared ingest steps (Prisma transcription -> timeline rows -> Roman/English -> DB)
  gnani.py       Prisma + Timbre wrappers: serial queue (free tier = 1 in-flight request), retry, disk cache
  normalize.py   Tamil→Tanglish transliteration and phonetic keys
  search.py      Thedu matcher and BM25 baseline
  llm.py         Groq/Gemini helper: translation, query expansion, Tamil summary
  db.py          SQLite schema and queries
scripts/         stt_spike, gen_data, synth_calls, ingest, make_sample_call
eval/            make_queries, run_eval, queries.jsonl, REPORT.md
docs/            STT findings
static/          web UI: index.html, app.js (landing, search, customer pages), app.css, samples/
tests/           normaliser and upload API tests
```

## Limitations and next steps

- **Synthetic audio is cleaner than real calls**, even with 8 kHz audio and added noise. The next step is testing on Gnani's denoise option with harder noise.
- **Mono uploads rely on Prisma's diarisation and a first-speaker-is-the-agent rule.** It gave the right turns in our spike, but we haven't evaluated it at scale; the UI marks these calls "speaker labels estimated".
- **Upload jobs live in memory.** A server restart forgets in-progress jobs (finished calls are already in the database). A production version would use a job queue.
- **The English view and query expansion depend on an external LLM.** Gnani's Evon v3.3 would be a natural replacement once it's hosted.
- **The eval needs a larger, hand-labelled query set**, including queries written by native Tanglish typists.
