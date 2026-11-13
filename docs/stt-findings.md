# Prisma STT findings for Tamil / Tanglish

Run on 2026-11-13. Spike script: `scripts/stt_spike.py`. Full outputs: [stt-spike-raw.md](stt-spike-raw.md).

**Test audio:** a 26 s synthetic claims call, 4 turns. The agent is Timbre v3.0 voice Kalpana and the customer is Prakash, at 16 kHz.

## Summary

| Path | Worked | Wall time | Timestamps | Speakers | Notes |
| --- | --- | --- | --- | --- | --- |
| Batch v3, stereo, `multi_channel` | yes | ~21 s | per segment | from channel | Exact turn boundaries |
| Batch v3, mono, `speakers=2` | yes | ~18 s | per segment | diarised, correct | Same segments as stereo |
| Batch v3, `format=codemix`, `ta-IN,en-IN` | yes | ~8 s | per segment | diarised | English words come back in Latin script, e.g. `Cashless approval இன்னும் வரால` |
| Batch v2.5, stereo | yes | ~28 s | per segment | from channel | Visibly worse: `இன்யூம்`, `பேண்ட்ரோம்` |
| REST v3 `ta-IN` / `indic-auto` / codemix | yes | 2–3 s | none | none | ~0.3 s server time per clip |
| REST v3 `format=transliterate` | yes | 2 s | none | none | Returns Roman Tanglish: `cashless approval innum varala hospital la wait panrom` |
| Stream v3 `ta-IN` | yes | 40 s (runs in real time) | durations only | none | Splits into shorter utterances; start times can't be recovered across silences |

- **No 504s** on `ta-IN`, though Discord had reported them. They may have been fixed since November 6.
- The batch status endpoint returned a few 429s. The SDK retried them on its own.

## Decision

Thedu ingests calls with **Batch STT, `prisma-v3.0`, stereo `multi_channel=True`, `format="codemix"`**:
- The agent is on the left channel and the customer on the right, as contact-centre recorders do. Speaker labels therefore come straight from the channel, with no guessing.
- `start_time` / `end_time` for each segment drive "play from this second" in the UI.
- Codemix output keeps English insurance terms (cashless, approval, discharge summary) searchable as plain English. Tamil stays in Tamil script; Thedu's normaliser transliterates it for the Roman view and for matching.

## Recognition errors seen (reported honestly)

| Spoken | Prisma v3 heard | Effect on search |
| --- | --- | --- |
| *Nethu* (yesterday) | நிறுத்து (*niruthu*, "stop") | The word "nethu" is lost from that line |
| *Purinjuthu* | புரிஞ்சத்து / புறிஞ்சத்து | The normaliser still matches it to *purinjuthu* via the skeleton |
| *varaadhu* | வராதது | Near-miss; fuzzy match catches it |
| *panniten* | பண்ணிவிட்டேன் / பண்ணித் தரும் | Second variant changes the meaning |
| "CL 4 5 2 1" | நான்கு ஐந்து இரண்டு ஒன்று (verbatim) / `CL-4521` (codemix) | Codemix renders the claim ID as digits, so it's searchable |
