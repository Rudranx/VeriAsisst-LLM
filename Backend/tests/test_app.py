import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app import create_app, extract_generated_text  # noqa: E402


class GenerateEndpointTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "HF_TOKEN": "test-token",
                "MODEL_NAME": "test/model",
                "CORS_ORIGINS": "http://localhost:5500",
            }
        )
        self.client = self.app.test_client()

    def test_rejects_missing_prompt(self):
        response = self.client.post("/generate", json={})
        self.assertEqual(response.status_code, 400)
        self.assertIn("non-empty", response.json["error"])

    @patch("app.requests.post")
    def test_returns_generated_text(self, post):
        upstream = Mock(ok=True)
        upstream.json.return_value = [{"generated_text": "module counter; endmodule"}]
        post.return_value = upstream

        response = self.client.post("/generate", json={"prompt": "Create a counter"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"response": "module counter; endmodule"})
        self.assertEqual(post.call_args.kwargs["timeout"], 60)

    @patch("app.requests.post", side_effect=__import__("requests").Timeout)
    def test_returns_gateway_timeout_when_model_times_out(self, _post):
        response = self.client.post("/generate", json={"prompt": "Create a counter"})
        self.assertEqual(response.status_code, 504)

    @patch("app.requests.post")
    def test_handles_model_error(self, post):
        upstream = Mock(ok=False, status_code=503)
        upstream.json.return_value = {"error": "Model is loading"}
        post.return_value = upstream

        response = self.client.post("/generate", json={"prompt": "Create a counter"})
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json["error"], "Model is loading")

    @patch("app.shutil.which", return_value=None)
    def test_validation_reports_missing_compiler(self, _which):
        response = self.client.post("/validate", json={"code": "module x; endmodule"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("Icarus Verilog", response.json["error"])

    def test_validation_rejects_missing_code(self):
        response = self.client.post("/validate", json={})
        self.assertEqual(response.status_code, 400)


class ResponseParserTests(unittest.TestCase):
    def test_extracts_supported_response_forms(self):
        self.assertEqual(extract_generated_text([{"generated_text": "output"}]), "output")
        self.assertEqual(extract_generated_text({"generated_text": "output"}), "output")
        self.assertIsNone(extract_generated_text({"error": "nope"}))


if __name__ == "__main__":
    unittest.main()
