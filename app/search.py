"""Spelling-tolerant search over call lines, SMS and WhatsApp.

TheduSearch scores each item by how much of the query it covers, weighting
each query token by IDF. A query token matches a document token when:

  * their phonetic keys are equal                    -> 1.0
  * their vowel-less skeletons are equal (len >= 3)  -> 0.8
  * their keys are close (rapidfuzz ratio >= 85)     -> 0.6 * ratio

Document tokens come from both the Roman view (so Tamil script and every
Tanglish spelling meet in one space) and the English view (so an English
query like "cashless approval pending" finds Tamil lines too).

KeywordSearch is the baseline a typical CRM offers: BM25 over the raw text,
exact tokens, no normalisation.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from rank_bm25 import BM25Okapi
from rapidfuzz import fuzz

from app.normalize import key, skeleton, tokens

STOP = {
    # English function words
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "am", "to", "of", "for",
    "and", "or", "in", "on", "at", "by", "it", "its", "my", "me", "i", "you", "your", "we",
    "our", "he", "she", "they", "them", "this", "that", "these", "those", "with", "from",
    "will", "would", "can", "could", "should", "shall", "do", "does", "did", "has", "have",
    "had", "not", "no", "yes", "what", "when", "where", "why", "how", "which", "who",
    "any", "some", "there", "here", "so", "if", "then", "than", "about", "into", "up",
    # Tanglish fillers and courtesy words
    "la", "le", "um", "ah", "ok", "okay", "pls", "please", "sir", "madam", "mam", "tq",
    "thanks", "thank", "hello", "hi",
}


@dataclass
class Word:
    """A document token as indexed, with where it came from."""

    word: str    # Roman / English token
    orig: str    # surface form in the original text (Tamil script word, or same token)
    source: str  # "roman" | "tamil" | "english"


@dataclass
class DocIndex:
    item: dict
    keys: set[str]
    skels: dict[str, str]  # skeleton -> phonetic key
    words: dict[str, Word] = field(default_factory=dict)  # phonetic key -> first Word


@dataclass
class Match:
    """Why one query word matched one document word."""

    query: str  # query word as typed (or from the LLM rewrite)
    word: str   # matched document token (Roman / English)
    orig: str   # matched surface form (Tamil script when the line is in Tamil)
    how: str    # exact | spelling | tamil | english | close | rewrite


@dataclass
class Hit:
    item: dict
    score: float
    matches: list[Match] = field(default_factory=list)

    @property
    def matched(self) -> list[str]:
        """Document surface forms to highlight (Roman/English and Tamil script)."""
        return list(dict.fromkeys(w for m in self.matches for w in (m.word, m.orig) if w))

    def as_dict(self) -> dict:
        seen, explain = set(), []
        for m in self.matches:
            if m.how != "exact" and (m.query, m.word) not in seen:
                seen.add((m.query, m.word))
                explain.append(asdict(m))
        return {**self.item, "score": round(self.score, 3), "matched": self.matched, "explain": explain}


_TAMIL_RUN = re.compile(r"[\u0B80-\u0BFF]+")


def _index_words(item: dict) -> list[Word]:
    raw = item.get("text_raw") or ""
    tamil = {}
    for run in _TAMIL_RUN.findall(raw):
        for t in tokens(run):
            tamil.setdefault(t, run)
    out = [
        Word(t, tamil[t], "tamil") if t in tamil else Word(t, t, "roman")
        for t in tokens(item.get("text_roman") or raw)
    ]
    out += [Word(t, t, "english") for t in tokens(item.get("text_en") or "")]
    return out


class TheduSearch:
    name = "thedu"

    def __init__(self, items: list[dict]):
        self.docs: list[DocIndex] = []
        df: Counter[str] = Counter()
        for it in items:
            ks, sk, words = set(), {}, {}
            for w in _index_words(it):
                if w.word in STOP:
                    continue
                k = key(w.word)
                if not k:
                    continue
                ks.add(k)
                words.setdefault(k, w)  # Roman/Tamil tokens come first, so they win over English
                s = skeleton(w.word)
                if len(s) >= 3:
                    sk.setdefault(s, k)
            self.docs.append(DocIndex(it, ks, sk, words))
            df.update(ks)
        n = max(len(items), 1)
        self.idf = {k: math.log(1 + n / (1 + c)) for k, c in df.items()}
        self.default_idf = math.log(1 + n)

    @staticmethod
    def _how(qword: str, w: Word) -> str:
        if w.source == "tamil":
            return "tamil"
        if w.source == "english":
            return "exact" if w.word == qword else "english"
        return "exact" if w.word == qword else "spelling"

    def _match(self, qword: str, qk: str, qs: str, d: DocIndex) -> tuple[float, Match | None]:
        if qk in d.keys:
            w = d.words[qk]
            return 1.0, Match(qword, w.word, w.orig, self._how(qword, w))
        if len(qs) >= 3 and qs in d.skels:
            w = d.words[d.skels[qs]]
            return 0.8, Match(qword, w.word, w.orig, self._how(qword, w))
        best, bk = 0.0, None
        if len(qk) >= 4:
            for k in d.keys:
                if abs(len(k) - len(qk)) > 2:
                    continue
                r = fuzz.ratio(qk, k)
                if r >= 85 and r > best:
                    best, bk = r, k
        if not bk:
            return 0.0, None
        w = d.words[bk]
        return 0.6 * best / 100, Match(qword, w.word, w.orig, "close")

    def _score_all(self, query: str, customer_id: str | None) -> dict[int, tuple[float, list[Match]]]:
        q = [(w, key(w), skeleton(w)) for w in tokens(query) if w not in STOP]
        q = [t for t in q if t[1]]
        if not q:
            return {}
        weights = [self.idf.get(qk, self.default_idf) for _, qk, _ in q]
        total = sum(weights)
        out = {}
        for idx, d in enumerate(self.docs):
            if customer_id and d.item.get("customer_id") != customer_id:
                continue
            score, matches = 0.0, []
            for (qw, qk, qs), wt in zip(q, weights):
                s, m = self._match(qw, qk, qs, d)
                if s:
                    score += s * wt
                    matches.append(m)
            if score > 0:
                out[idx] = (score / total, matches)
        return out

    def search(
        self,
        query: str,
        k: int = 10,
        *,
        expansions: list[str] | None = None,
        customer_id: str | None = None,
        expansion_weight: float = 0.9,
    ) -> list[Hit]:
        """Rank items for `query`.

        `expansions` are extra phrasings of the same query (e.g. an English
        translation and a Tanglish rewrite from the LLM). Each item keeps its
        best score across the original (weight 1.0) and expansions (weight
        `expansion_weight`), so expansion can rescue cross-language matches
        without overriding a strong literal match. Matches found only through
        an expansion are labelled `rewrite`.
        """
        best: dict[int, tuple[float, list[Match]]] = self._score_all(query, customer_id)
        for exp in expansions or []:
            for idx, (s, ms) in self._score_all(exp, customer_id).items():
                s *= expansion_weight
                if idx not in best or s > best[idx][0]:
                    prev = best.get(idx, (0.0, []))[1]
                    have = {m.word for m in prev}
                    extra = [Match(m.query, m.word, m.orig, "rewrite") for m in ms if m.word not in have]
                    best[idx] = (s, prev + extra)
        hits = [Hit(self.docs[i].item, s, m) for i, (s, m) in best.items()]
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]


_RAW_TOKEN = re.compile(r"\w+", re.UNICODE)


class KeywordSearch:
    """Baseline: BM25 on raw text, exact lowercase tokens."""

    name = "keyword"

    def __init__(self, items: list[dict]):
        self.items = items
        self.corpus = [_RAW_TOKEN.findall((it.get("text_raw") or "").lower()) for it in items]
        self.bm25 = BM25Okapi(self.corpus) if items else None

    def search(self, query: str, k: int = 10, *, customer_id: str | None = None, **_: object) -> list[Hit]:
        if not self.bm25:
            return []
        q = _RAW_TOKEN.findall(query.lower())
        scores = self.bm25.get_scores(q)
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        if customer_id:
            order = [i for i in order if self.items[i].get("customer_id") == customer_id]
        out = []
        for i in order[:k]:
            if scores[i] <= 0:
                break
            matches = [Match(w, w, w, "exact") for w in dict.fromkeys(q) if w in self.corpus[i]]
            out.append(Hit(self.items[i], float(scores[i]), matches))
        return out
