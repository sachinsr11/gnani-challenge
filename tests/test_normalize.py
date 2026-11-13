import pytest

from app.normalize import key, keys, skeleton, tamil_to_roman, to_roman

SAME = [
    ["inum", "innum", "innumm", "இன்னும்"],
    ["varala", "varalla", "வரல"],
    ["seekiram", "sikiram", "cheekiram", "சீக்கிரம்"],
    ["pannunga", "panunga", "pannungo", "பண்ணுங்க"],
    ["romba", "rombha", "ரொம்ப"],
    ["nethu", "nethhu", "nedhu", "நேத்து"],
    ["aagudhu", "aaguthu", "agudu", "ஆகுது"],
    ["vanakkam", "vanakam", "wanakkam", "வணக்கம்"],
    ["purinjuthu", "purinjudhu", "புரிஞ்சுது"],
    ["approval", "approvel", "aproval"],
    ["kodunga", "kudunga", "kodungo", "குடுங்க"],
]

DIFFERENT = [
    ("innum", "inga"),
    ("varala", "vandhachu"),
    ("claim", "cashless"),
    ("hospital", "policy"),
    ("panam", "pannunga"),
    ("approval", "rejected"),
]


@pytest.mark.parametrize("group", SAME, ids=lambda g: g[0])
def test_variants_share_key_or_skeleton(group):
    ks = {key(w) for w in group}
    sks = {skeleton(w) for w in group}
    assert len(ks) == 1 or len(sks) == 1, (group, ks, sks)


@pytest.mark.parametrize("a,b", DIFFERENT)
def test_different_words_differ(a, b):
    assert key(a) != key(b)
    assert skeleton(a) != skeleton(b)


def test_tamil_transliteration_readable():
    assert tamil_to_roman("இன்னும்") == "innum"
    assert tamil_to_roman("வணக்கம்") == "vanakkam"
    assert to_roman("claim இன்னும் varala") == "claim innum varala"


def test_keys_handles_mixed_script_sentence():
    assert keys("Cashless approval இன்னும் வரல") == keys("cashless aproval inum varala")


def test_numbers_preserved():
    assert key("4521") == "4521"


@pytest.mark.parametrize(
    "tamil,roman",
    [
        ("பண்ணுங்க", "pannunga"),
        ("ஆகுது", "aagudhu"),
        ("ஆகிட்டேன்", "aagitten"),
        ("நன்றி", "nandri"),
        ("புரிஞ்சுது", "purinjudhu"),
        ("தம்பி", "thambi"),
        ("எங்கே", "enge"),
    ],
)
def test_readable_tanglish(tamil, roman):
    assert tamil_to_roman(tamil) == roman
