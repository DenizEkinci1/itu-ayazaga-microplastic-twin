"""The repository's primary language is English.

Every tracked text file is scanned (``git ls-files``, so ignored outputs are skipped). A word is flagged when it
contains a Turkish letter and is not an allowed proper name or source-side label, or when it is a common Turkish
word written without Turkish letters. URLs and domain names are removed first because their paths are set by the
publisher. ``data/raw/`` (third-party source data) and the bibliographic metadata of articles are not scanned.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".py", ".md", ".yaml", ".yml", ".toml", ".cff", ".json", ".csv", ".txt", ".cfg", ".ini", ""}
SKIP_PREFIXES = ("data/raw/",)
SKIP_FILES = {"uv.lock", "research/lit_gap/pioneer_abstracts.json", "tests/test_language.py"}

TURKISH_LETTERS = set("çğıöşüÇĞİÖŞÜ")
WORD = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşü]+")
URL = re.compile(r"https?://\S+|\b[\w.-]+\.(?:tr|com|org|net|io|gov|edu|int|eu)(?:/\S*)?")

# Turkish wording that the İBB Open Data Licence requires verbatim (quoted in DATA_LICENSE.md).
REQUIRED_TURKISH = ("Atıf 4.0 Uluslararası (CC BY 4.0) kapsamında lisanslanan kamu sektörü bilgilerini içerir.",)

# Proper names (places, people, institutions) and labels that must match Turkish source text.
ALLOWED = {
    # places and campus names
    "Ayazağa", "Arı", "arı", "Gölet", "Sarıyer", "Kağıthane", "Beşiktaş", "Şişli", "Mecidiyeköy", "Okmeydanı",
    "Büyükdere", "Bahçeköy", "Kireçburnu", "İstinye", "İstinyePark", "İstanbul", "İSTANBUL", "Türkiye", "Kanlı",
    "Taşkışla", "Maçka", "Gümüşsuyu", "Gök", "Arıoğlu", "Ayşe",
    # institutions, systems and acronyms
    "İTÜ", "İTÜFEST", "İBB", "SİM", "UHKİA", "MEVBİS", "YÖK", "YÖKAK", "KİDR", "TÜİK", "İMİD", "ÖİDB", "AKİM",
    "SAMPAŞ", "Hürriyet",
    # people (authors, named places)
    "Abdülhakim", "Çapraz", "Coşgun", "Özdemir", "Öztaner", "Ünal", "Özen", "Österlund", "Şen", "Ö", "Böttcher",
    # holiday names kept next to their English names
    "Bayramı",
    # source-side labels matched against Turkish web pages (events calendar, venue keywords)
    "Kültür", "Yaşam", "Diğer", "Yıl", "Kütüphane", "Çevrimiçi",
}
# Common Turkish words written without Turkish letters (lower case, exact match).
ASCII_TURKISH = {
    "ve", "ile", "icin", "olarak", "degil", "bulunamadi", "nokta", "noktalar", "kapi", "golet", "ruzgar", "yagis",
    "sicaklik", "gunluk", "sentetik", "veri", "olcum", "varsayim", "yuzde", "gibi", "kadar", "sonra", "daha",
    "hafta", "ortalama", "toplam", "deger", "yogunluk", "nufus", "ogrenci", "yurt", "lojman", "bayram", "arife",
    "tatil", "donem", "sinav", "etkinlik", "mekan", "baslik", "turnike", "giris", "cikis", "bakiye", "kaydet",
    "iptal", "varsayilan", "yukle", "sifirla", "goster", "gizle", "katsayi", "kaynak", "arac", "yaya", "hava",
    "kirlilik", "mikroplastik", "kampus", "bina", "binalar", "ders", "haftaici", "haftasonu", "bahar", "kis",
}


def _tracked_text_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split("\n")
    return sorted(f for f in out if f and Path(f).suffix in TEXT_SUFFIXES and f not in SKIP_FILES
                  and not f.startswith(SKIP_PREFIXES) and (ROOT / f).is_file())


def _violations(text: str) -> set[str]:
    for phrase in REQUIRED_TURKISH:
        text = text.replace(phrase, " ")
    text = URL.sub(" ", text)
    bad = set()
    for w in WORD.findall(text):
        if (TURKISH_LETTERS & set(w) and w not in ALLOWED) or w in ASCII_TURKISH:
            bad.add(w)
    return bad


def test_scanner_catches_turkish():
    assert _violations("Rüzgar hızı artınca derişim düşer") == {"Rüzgar", "hızı", "artınca", "derişim", "düşer"}
    assert _violations("noktalar ve kapi") == {"noktalar", "ve", "kapi"}
    assert _violations("Arı Gate, Ayazağa campus, https://example.com/ruzgar-ve-yagis") == set()


def test_tracked_files_are_english():
    files = _tracked_text_files()
    assert len(files) > 30, files
    found = {}
    for f in files:
        bad = _violations((ROOT / f).read_text(encoding="utf-8", errors="replace"))
        if bad:
            found[f] = sorted(bad)
    assert not found, f"non-English words: {found}"
