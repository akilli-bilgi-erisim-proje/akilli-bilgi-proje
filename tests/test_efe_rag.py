import json
import unittest

import httpx

from backend.rag.generator import NO_ANSWER, build_messages, cited_numbers, stream_answer

ROW = {"title": "KONTRBAS ALIMI", "institution": "İzmir Büyükşehir Belediyesi",
       "tender_date": "01.12.2026 14:30", "ikn": "2026/123", "passage": "Kontrbas ve çanta alımı."}


def fake_ollama(*messages, status=200):
    """Gerçek model yerine, verilen satırları döndüren sahte Ollama."""
    body = "\n".join(json.dumps(m) for m in messages)
    return httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(status, text=body)))


class GeneratorTests(unittest.TestCase):
    def test_sources_are_numbered_with_date_and_ikn(self):
        prompt = build_messages("Ne zaman?", [ROW, {**ROW, "title": "PİYANO ALIMI", "ikn": ""}])[1]["content"]
        for expected in ("[1] KONTRBAS ALIMI", "[2] PİYANO ALIMI", "01.12.2026 14:30", "2026/123", "belirtilmemiş"):
            self.assertIn(expected, prompt)

    def test_answer_is_streamed_in_pieces(self):
        client = fake_ollama({"message": {"content": "Kontrbas "}}, {"message": {"content": "[1]"}},
                             {"message": {"content": ""}, "done": True})
        self.assertEqual(list(stream_answer("Ne alınıyor?", [ROW], client)), ["Kontrbas ", "[1]"])

    def test_model_is_not_called_without_sources(self):
        self.assertEqual(list(stream_answer("Ne alınıyor?", [], fake_ollama(status=500))), [NO_ANSWER])

    def test_errors_are_raised(self):
        with self.assertRaises(httpx.HTTPStatusError):
            list(stream_answer("Ne alınıyor?", [ROW], fake_ollama(status=404)))
        with self.assertRaises(RuntimeError):
            list(stream_answer("Ne alınıyor?", [ROW], fake_ollama({"error": "model yüklenemedi"})))
        with self.assertRaises(ValueError):
            list(stream_answer(" ", [ROW]))

    def test_only_valid_citations_are_returned(self):
        self.assertEqual(cited_numbers("A [2], B [1, 3] ve C [2][9].", source_count=3), [2, 1, 3])


if __name__ == "__main__":
    unittest.main()
