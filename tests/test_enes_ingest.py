import random
import unittest

import httpx

from backend.ingest.fetch_izmir import fetch_all, fetch_page
from backend.ingest.prepare import chunk_words, clean_ikn, select_records, to_chunks, to_doc


def record(ihale_id=6492, **changes):
    return {"IhaleId": ihale_id, "SilindiMi": False, "AktifMi": True,
            "IhaleTanimi": "MEKANİK TESİSAT  SARF MALZEME ALIMI ", "GuncellenmeTarihi": "2026-12-02T09:51:01.507",
            "Turu": "MAL ALIMLARI", "Usulu": "Açık", "IhaleKayitNumarasi": "2026 /1825919",
            "BirimAdi": "Tesisler Şube Müdürlüğü", "IhaleAcanBirimAdi": "Mal Alımları Şube Müdürlüğü",
            "IhaleAcanDaireBaskanligi": "SATINALMA DAİRESİ BAŞKANLIĞI", "IhaleTarihi": "2026-11-30T10:00:00", **changes}


class FetchTests(unittest.TestCase):
    @staticmethod
    def client(handler):
        return httpx.Client(transport=httpx.MockTransport(handler))

    def test_retries_after_rate_limit(self):
        replies = [httpx.Response(429), httpx.Response(200, json={"ihaleler": [record()], "toplamKayitSayisi": 1})]
        waits = []
        data = fetch_page(self.client(lambda _: replies.pop(0)), 1, sleep=waits.append)
        self.assertEqual((len(data["ihaleler"]), waits), (1, [3]))

    def test_persistent_failure_is_an_error(self):
        with self.assertRaises(RuntimeError):
            fetch_page(self.client(lambda _: httpx.Response(503)), 1, retries=2, sleep=lambda _: None)

    def test_all_pages_are_read_and_private_fields_dropped(self):
        def handler(request):
            page = int(request.url.params["sayfano"])
            return httpx.Response(200, json={"ihaleler": [record(page, KullaniciIp="10.0.0.1", KullaniciId=5)],
                                             "toplamKayitSayisi": 41})
        rows = fetch_all(self.client(handler), sleep=lambda _: None)
        self.assertEqual([r["IhaleId"] for r in rows], [1, 2, 3])
        self.assertFalse({"KullaniciIp", "KullaniciId"} & set(rows[0]))

    def test_empty_page_is_an_error(self):
        def handler(request):
            rows = [record()] if request.url.params["sayfano"] == "1" else []
            return httpx.Response(200, json={"ihaleler": rows, "toplamKayitSayisi": 40})
        with self.assertRaises(RuntimeError):
            fetch_all(self.client(handler), sleep=lambda _: None)


class PrepareTests(unittest.TestCase):
    def test_doc_matches_shared_format(self):
        doc = to_doc(record())
        self.assertEqual((doc["doc_id"], doc["title"], doc["ikn"], doc["tender_date"]),
                         ("6492", "MEKANİK TESİSAT SARF MALZEME ALIMI", "2026/1825919", "30.11.2026 10:00"))
        self.assertEqual(doc["url"], "https://eislem.izmir.bel.tr/tr/IhaleSonucDetay/6492")
        self.assertEqual(to_chunks(doc)[0]["chunk_id"], "6492_0")

    def test_selection_removes_unusable_records(self):
        rows = [record(0), record(1), record(1), record(2, SilindiMi=True), record(3, AktifMi=False), record(4, IhaleTanimi=" ")]
        kept, stats = select_records(rows)
        self.assertEqual([r["IhaleId"] for r in kept], [1])
        self.assertEqual(stats, {"sifir_kimlik": 1, "yinelenen": 1, "silinmis_veya_pasif": 2, "basliksiz": 1})

    def test_latest_copy_wins_regardless_of_order(self):
        rows = [record(9), record(9, IhaleTanimi="YENİ", GuncellenmeTarihi="2026-12-03T00:00:00"), record(10),
                record(10, IhaleAcanBirimAdi="mal Alımları Şube Müdürlüğü"), record(8)]
        expected = select_records(rows)[0]
        self.assertEqual([r["IhaleId"] for r in expected], [8, 9, 10])
        self.assertEqual(expected[1]["IhaleTanimi"], "YENİ")
        for seed in range(5):
            random.Random(seed).shuffle(rows)
            self.assertEqual(select_records(rows)[0], expected)

    def test_ikn_cleaning(self):
        self.assertEqual(clean_ikn("2024//1339543"), "2024/1339543")
        self.assertEqual(clean_ikn("DİKİLİ İLÇESİ YAPIM İŞİ"), "")
        self.assertEqual(clean_ikn(None), "")

    def test_long_text_is_chunked_with_overlap(self):
        words = [str(i) for i in range(500)]
        chunks = [c.split() for c in chunk_words(words)]
        self.assertEqual(chunks[0][-50:], chunks[1][:50])
        self.assertEqual(list(dict.fromkeys(w for c in chunks for w in c)), words)
        self.assertEqual(len(chunk_words(words[:200])), 1)


if __name__ == "__main__":
    unittest.main()
