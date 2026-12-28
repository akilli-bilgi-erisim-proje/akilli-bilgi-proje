import json
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.api.main import app

SOURCES = [{"rank": 1, "doc_id": "6177", "title": "KONTRBAS ALIMI"}, {"rank": 2, "doc_id": "6492", "title": "SU SAYACI ALIMI"}]


class FakeEngine:
    """Gerçek modeller yerine sabit iki ihale döndürür ve gelen isteği saklar."""

    def search(self, query, mode, k):
        if not query.strip():
            raise ValueError("query must be non-empty")
        self.request = (query, mode, k)
        return {"results": SOURCES[:k]}


class AskTests(unittest.TestCase):
    def setUp(self):
        app.state.engine = FakeEngine()
        self.client = TestClient(app)  # "with" kullanılmadığı için gerçek modeller yüklenmez

    def ask(self, answer, **params):
        with patch("backend.api.main.stream_answer", answer):
            response = self.client.get("/api/ask", params=params)
        return response, [json.loads(line) for line in response.text.splitlines()]

    def test_sources_come_first_then_text_then_cited_numbers(self):
        response, lines = self.ask(lambda question, sources: iter(["Sayaç ", "alınıyor [2]."]), q="Ne alınıyor?")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(lines, [{"sources": SOURCES}, {"text": "Sayaç "}, {"text": "alınıyor [2]."}, {"cited": [2]}])
        self.assertEqual(app.state.engine.request, ("Ne alınıyor?", "hybrid_rerank", 5))

    def test_model_failure_becomes_a_readable_error_line(self):
        def broken(question, sources):
            yield "Sayaç "
            raise httpx.ConnectError("bağlantı yok")

        with self.assertLogs("backend.api.main", "ERROR"):
            _, lines = self.ask(broken, q="Ne alınıyor?")
        self.assertEqual(lines[1], {"text": "Sayaç "})
        self.assertIn("Ollama", lines[-1]["error"])
        self.assertEqual(len(lines), 3)

    def test_bad_requests_are_rejected_before_the_model_runs(self):
        for params, status in (({"q": " "}, 400), ({}, 422), ({"q": "sayaç", "k": 6}, 422)):
            with self.subTest(params=params), patch("backend.api.main.stream_answer") as model:
                self.assertEqual(self.client.get("/api/ask", params=params).status_code, status)
                model.assert_not_called()


if __name__ == "__main__":
    unittest.main()
