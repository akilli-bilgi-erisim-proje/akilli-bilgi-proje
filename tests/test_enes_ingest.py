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

    @staticmethod
    def pages(*sizes, total=99):
        """Her sayfada istenen sayıda ihale ve servisin yinelediği 0 kimlikli kayıt; sonrası yalnızca 0 kaydı."""
        def handler(request):
            page = int(request.url.params["sayfano"])
            size = sizes[page - 1] if page <= len(sizes) else 0
            rows = [record(page * 100 + i, KullaniciIp="10.0.0.1", KullaniciId=5) for i in range(size)]
            return httpx.Response(200, json={"ihaleler": rows + [record(0)], "toplamKayitSayisi": total})
        return FetchTests.client(handler)

    def test_reads_until_data_ends_not_until_reported_total(self):
        rows, total = fetch_all(self.pages(20, 20, 5, total=21), sleep=lambda _: None)
        self.assertEqual((sum(r["IhaleId"] != 0 for r in rows), total), (45, 21))
        self.assertFalse({"KullaniciIp", "KullaniciId"} & set(rows[0]))

    def test_last_page_may_be_full(self):
        rows, _ = fetch_all(self.pages(20, 20), sleep=lambda _: None)
        self.assertEqual(sum(r["IhaleId"] != 0 for r in rows), 40)

    def test_short_middle_page_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "sayfa 2 eksik"):
            fetch_all(self.pages(20, 19, 20), sleep=lambda _: None)

    def test_empty_page_before_more_data_is_an_error(self):
        for sizes in ((20, 0, 20), (20, 0, 0, 0, 20), (0, 20)):
            with self.subTest(sizes=sizes), self.assertRaisesRegex(RuntimeError, "eksik geldi: 0/20"):
                fetch_all(self.pages(*sizes), sleep=lambda _: None)

    def test_no_data_is_an_error(self):
        with self.assertRaises(RuntimeError):
            fetch_all(self.pages(), sleep=lambda _: None)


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

    def test_newest_inactive_copy_removes_the_tender(self):
        old, new = record(7), record(7, AktifMi=False, GuncellenmeTarihi="2026-12-05T00:00:00")
        for rows in ([old, new], [new, old]):
            kept, stats = select_records(rows)
            self.assertEqual((kept, stats["silinmis_veya_pasif"]), ([], 1))
        reactivated = [record(7, SilindiMi=True), record(7, GuncellenmeTarihi="2026-12-05T00:00:00")]
        self.assertEqual(len(select_records(reactivated)[0]), 1)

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
