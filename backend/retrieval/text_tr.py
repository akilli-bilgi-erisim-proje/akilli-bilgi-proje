"""BM25 için Türkçe metin ön işleme.

- Türkçeye uygun küçük harfe çevirme (İ→i, I→ı); Python'un str.lower() fonksiyonu "I"yı "i" yapar, bu yanlıştır.
- Noktalama temizliği, sayıların korunması (ihale kayıt no, yıl vb. aranabilsin diye).
- Durak kelimeleri (stopword) çıkarma.
- Üç gövdeleme modu (deneylerde karşılaştırılır):
    none     : gövdeleme yok
    snowball : Snowball Türkçe gövdeleyicisi (ek atma)
    prefix5  : kelimenin ilk 5 harfi (Can vd., 2008 — Türkçe IR için güçlü ve basit bir yöntem)
"""
from __future__ import annotations

import re
from functools import lru_cache

import snowballstemmer

STOPWORDS = set("""
acaba ama ancak artık aslında az bazı belki ben beni benim bile bir biri birkaç birşey biz bize
bizi bizim bu buna bunda bundan bunu bunun burada çok çünkü da daha de değil diğer diye dolayı
en gibi göre hem hep hepsi her hiç için ile ise işte kadar ki kim kime kimi mi mı mu mü nasıl ne
neden nerde nerede nereye niye niçin o olan olarak oldu olduğu olduğunu olmak olması olup olur
ona ondan onlar onların onu onun öyle sadece siz şey şu şunu tarafından ve veya ya yani yine yok
ayrıca bunlar bunların ise üzere dair ilişkin olan olacak edilecek edilir edilen yapılacak
a b c ç d e f g h ı i j k l m n o ö p r s ş t u ü v y z
""".split())

_TOKEN_RE = re.compile(r"[0-9a-zçğıöşüâîû]+")
_stemmer = snowballstemmer.stemmer("turkish")


def tr_lower(text: str) -> str:
    return text.replace("I", "ı").replace("İ", "i").lower()


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(tr_lower(text))


@lru_cache(maxsize=200_000)
def _snowball(word: str) -> str:
    return _stemmer.stemWord(word)


def stem(word: str, mode: str) -> str:
    if mode == "none" or word.isdigit():
        return word
    if mode == "prefix5":
        return word[:5]
    if mode == "snowball":
        return _snowball(word)
    raise ValueError(f"bilinmeyen gövdeleme modu: {mode}")


def analyze(text: str, mode: str = "snowball") -> list[str]:
    return [stem(t, mode) for t in tokenize(text) if t not in STOPWORDS]
