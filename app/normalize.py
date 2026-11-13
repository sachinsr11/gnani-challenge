"""Tanglish normalisation: the core of Thedu's spelling-tolerant search.

Tamil written in Roman letters has no standard spelling ("inum", "innum",
"innumm" and "இன்னும்" are the same word). We map every token, whatever its
script, onto a coarse phonetic key so that variant spellings collide while
different words mostly do not.

Pipeline per token:
  1. Tamil script -> casual Roman ("Tanglish") via a hand-written table.
  2. lowercase, keep [a-z0-9].
  3. merge sounds Tamil does not distinguish in writing or that Tanglish
     spellers mix (th/t/d/dh, zh/l/z, ch/s/j, w/v, b/p, g/k, ee/i, oo/u ...).
  4. collapse doubled letters, drop a final "u" on longer words.

`skeleton()` additionally drops vowels for a looser second-tier match
("varala" vs "varla").
"""

from __future__ import annotations

import re
import unicodedata

# --------------------------------------------------------------------------- Tamil -> Roman

_VOWELS = {
    "அ": "a", "ஆ": "aa", "இ": "i", "ஈ": "ee", "உ": "u", "ஊ": "oo",
    "எ": "e", "ஏ": "ae", "ஐ": "ai", "ஒ": "o", "ஓ": "oa", "ஔ": "au",
}
_CONSONANTS = {
    "க": "k", "ங": "ng", "ச": "s", "ஞ": "nj", "ட": "d", "ண": "n",
    "த": "th", "ந": "n", "ப": "p", "ம": "m", "ய": "y", "ர": "r",
    "ல": "l", "வ": "v", "ழ": "zh", "ள": "l", "ற": "r", "ன": "n",
    "ஜ": "j", "ஷ": "sh", "ஸ": "s", "ஹ": "h",
}
_SIGNS = {
    "ா": "aa", "ி": "i", "ீ": "ee", "ு": "u", "ூ": "oo", "ெ": "e",
    "ே": "e", "ை": "ai", "ொ": "o", "ோ": "o", "ௌ": "au",
}
_VIRAMA = "்"
_AYTHAM = "ஃ"
_TAMIL_RE = re.compile(r"[஀-௿]")
_NASALS = set("ஙஞணநமன")

# Sound of a stop consonant by context, the way Tanglish writers spell it:
# (word-initial, after a nasal, between vowels, geminate/after other consonant)
_STOPS = {
    "க": ("k", "g", "g", "k"),
    "ச": ("s", "j", "s", "ch"),
    "ட": ("d", "d", "d", "t"),
    "த": ("th", "dh", "dh", "th"),
    "ப": ("p", "b", "p", "p"),
    "ற": ("r", "dr", "r", "r"),
}


def has_tamil(text: str) -> bool:
    return bool(_TAMIL_RE.search(text))


def _units(word: str) -> list[tuple[str | None, str | None]]:
    """Split a Tamil word into (consonant, vowel) units; vowel None = virama."""
    units: list[tuple[str | None, str | None]] = []
    i, n = 0, len(word)
    while i < n:
        ch = word[i]
        nxt = word[i + 1] if i + 1 < n else ""
        if ch in _CONSONANTS:
            if nxt == _VIRAMA:
                units.append((ch, None))
                i += 2
            elif nxt in _SIGNS:
                units.append((ch, _SIGNS[nxt]))
                i += 2
            else:
                units.append((ch, "a"))
                i += 1
        elif ch in _VOWELS:
            units.append((None, _VOWELS[ch]))
            i += 1
        elif ch == _AYTHAM:
            units.append(("ஹ", None))
            i += 1
        else:
            i += 1  # stray sign
    return units


def _consonant(units: list, j: int) -> str:
    c, _ = units[j]
    nxt = units[j + 1] if j + 1 < len(units) else None
    prev = units[j - 1] if j > 0 else None
    # Geminate first half: க்க -> "k"+"k", ச்ச -> "c"+"ch", ட்ட -> "t"+"t", ற்ற -> "t"+"r"
    if nxt and units[j][1] is None and nxt[0] == c and c in _STOPS:
        return {"ச": "c", "த": "t", "ற": "t"}.get(c, _STOPS[c][3][0])
    if c not in _STOPS:
        if c == "ங" and nxt and nxt[0] == "க":
            return "n"  # ங்க -> "ng" (the க supplies the g)
        if c == "ஞ" and nxt and nxt[0] == "ச":
            return "n"  # ஞ்ச -> "nj" (the ச supplies the j)
        return _CONSONANTS[c]
    initial, after_nasal, between_vowels, other = _STOPS[c]
    if prev is None:
        return initial
    pc, pv = prev
    if pv is None:  # previous consonant has a virama: cluster
        if pc == c:
            return {"ற": "r", "த": "th", "ச": "h"}.get(c, other)
        if pc in _NASALS:
            return after_nasal
        return other
    return between_vowels


def tamil_to_roman(text: str) -> str:
    """Transliterate Tamil script to casual, readable Tanglish.

    Context rules follow how Tamil speakers type: voiced after a nasal
    (கும்பகோணம் -> kumbakonam, பண்ணுங்க -> pannunga), soft between vowels
    (ஆகுது -> aagudhu), doubled stops stay hard (ஆகிட்டேன் -> aagitten).
    Non-Tamil characters pass through unchanged.
    """
    text = unicodedata.normalize("NFC", text)
    out: list[str] = []
    for part in re.split(r"([஀-௿]+)", text):
        if not part or not _TAMIL_RE.match(part):
            out.append(part)
            continue
        units = _units(part)
        for j, (c, v) in enumerate(units):
            if c is not None:
                out.append(_consonant(units, j))
            if v is not None:
                out.append(v)
    return "".join(out)


# --------------------------------------------------------------------------- phonetic key

# Order matters: multi-letter rules before single letters.
_RULES: list[tuple[str, str]] = [
    ("ksh", "ks"), ("zh", "l"), ("sh", "s"), ("ch", "s"), ("th", "t"), ("dh", "t"),
    ("bh", "p"), ("ph", "p"), ("gh", "k"), ("kh", "k"), ("ng", "nk"),
    ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"), ("aa", "a"),
    ("ae", "e"), ("ai", "e"), ("ay", "e"), ("ei", "e"), ("oa", "o"), ("ou", "u"),
    ("ck", "k"), ("x", "ks"), ("q", "k"),
    ("d", "t"), ("b", "p"), ("g", "k"), ("j", "s"), ("w", "v"), ("f", "p"),
    ("z", "l"), ("c", "k"), ("y", "i"), ("h", ""),
]
_RULE_RE = re.compile("|".join(re.escape(a) for a, _ in _RULES))
_RULE_MAP = dict(_RULES)
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_VOWEL_RE = re.compile(r"[aeiou]")
_DOUBLE_RE = re.compile(r"(.)\1+")


def to_roman(text: str) -> str:
    """Readable Roman view of mixed Tamil/Roman text."""
    return tamil_to_roman(text) if has_tamil(text) else text


def tokens(text: str) -> list[str]:
    """Lowercase Roman tokens of any Tamil/Roman/English text."""
    return _TOKEN_RE.findall(to_roman(text).lower())


def key(token: str) -> str:
    """Phonetic key for one token (already Roman or Tamil)."""
    t = "".join(tokens(token))
    if not t:
        return ""
    if t.isdigit():
        return t
    t = _RULE_RE.sub(lambda m: _RULE_MAP[m.group(0)], t)
    t = _DOUBLE_RE.sub(r"\1", t)
    if len(t) > 3 and t.endswith("u"):
        t = t[:-1]
    return t


def skeleton(token: str) -> str:
    """Looser key: phonetic key with non-initial vowels removed."""
    k = key(token)
    if len(k) <= 2:
        return k
    return k[0] + _VOWEL_RE.sub("", k[1:])


def keys(text: str) -> list[str]:
    return [k for k in (key(t) for t in tokens(text)) if k]


def skeletons(text: str) -> list[str]:
    return [s for s in (skeleton(t) for t in tokens(text)) if s]
