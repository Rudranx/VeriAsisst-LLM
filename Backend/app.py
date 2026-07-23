import os
import shutil
import subprocess
import tempfile
from typing import Any

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_cors import CORS

load_dotenv()

HF_API_URL = "https://api-inference.huggingface.co/models/{model_name}"
DEFAULT_MAX_PROMPT_LENGTH = 4_000


def create_app(config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the VeriAssist API."""
    app = Flask(__name__)
    app.config.from_mapping(
        HF_TOKEN=os.getenv("HF_TOKEN"),
        MODEL_NAME=os.getenv("MODEL_NAME"),
        REQUEST_TIMEOUT=int(os.getenv("REQUEST_TIMEOUT", "60")),
        MAX_PROMPT_LENGTH=int(os.getenv("MAX_PROMPT_LENGTH", DEFAULT_MAX_PROMPT_LENGTH)),
        MAX_VERILOG_LENGTH=int(os.getenv("MAX_VERILOG_LENGTH", "20000")),
        IVERILOG_PATH=os.getenv("IVERILOG_PATH", "iverilog"),
        CORS_ORIGINS=os.getenv("CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500"),
    )
    if config:
        app.config.update(config)

    origins = [origin.strip() for origin in app.config["CORS_ORIGINS"].split(",") if origin.strip()]
    CORS(app, resources={r"/*": {"origins": origins}})

    @app.get("/health")
    def health():
        configured = bool(app.config["HF_TOKEN"] and app.config["MODEL_NAME"])
        return jsonify({"status": "ok", "model_configured": configured})

    @app.post("/generate")
    def generate():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="Request body must be valid JSON."), 400

        prompt = payload.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            return jsonify(error="'prompt' must be a non-empty string."), 400
        if len(prompt) > app.config["MAX_PROMPT_LENGTH"]:
            return jsonify(error=f"'prompt' must be at most {app.config['MAX_PROMPT_LENGTH']} characters."), 400
        if not app.config["HF_TOKEN"] or not app.config["MODEL_NAME"]:
            return jsonify(error="The server is missing HF_TOKEN or MODEL_NAME configuration."), 503

        try:
            upstream = requests.post(
                HF_API_URL.format(model_name=app.config["MODEL_NAME"]),
                headers={"Authorization": f"Bearer {app.config['HF_TOKEN']}"},
                json={"inputs": prompt},
                timeout=app.config["REQUEST_TIMEOUT"],
            )
        except requests.Timeout:
            return jsonify(error="The model service timed out. Please try again."), 504
        except requests.RequestException:
            app.logger.exception("Unable to reach Hugging Face inference API")
            return jsonify(error="The model service is unavailable. Please try again later."), 502

        try:
            result = upstream.json()
        except ValueError:
            app.logger.error("Model service returned non-JSON response with status %s", upstream.status_code)
            return jsonify(error="The model service returned an invalid response."), 502

        if not upstream.ok:
            message = result.get("error") if isinstance(result, dict) else None
            app.logger.warning("Model service returned %s: %s", upstream.status_code, message)
            return jsonify(error=message or "The model service could not process this request."), 502

        generated_text = extract_generated_text(result)
        if generated_text is None:
            app.logger.error("Unexpected model response: %r", result)
            return jsonify(error="The model service returned an unexpected response."), 502

        return jsonify(response=generated_text)

    @app.post("/validate")
    def validate():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="Request body must be valid JSON."), 400
        code = payload.get("code")
        if not isinstance(code, str) or not code.strip():
            return jsonify(error="'code' must be a non-empty Verilog string."), 400
        if len(code) > app.config["MAX_VERILOG_LENGTH"]:
            return jsonify(error=f"'code' must be at most {app.config['MAX_VERILOG_LENGTH']} characters."), 400

        compiler = shutil.which(app.config["IVERILOG_PATH"])
        if not compiler:
            return jsonify(
                error="Icarus Verilog is not installed on this server.",
                install_hint="Install Icarus Verilog and set IVERILOG_PATH if it is not on PATH.",
            ), 503

        file_path = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", suffix=".v", encoding="utf-8", delete=False) as source:
                source.write(extract_verilog(code))
                file_path = source.name
            result = subprocess.run(
                [compiler, "-g2012", "-t", "null", file_path],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return jsonify(error="Verilog validation timed out."), 504
        finally:
            if file_path:
                try:
                    os.unlink(file_path)
                except OSError:
                    app.logger.warning("Could not remove temporary validation file")

        diagnostics = "\n".join(item for item in [result.stdout.strip(), result.stderr.strip()] if item)
        return jsonify(valid=result.returncode == 0, diagnostics=diagnostics), 200

    return app


def extract_generated_text(result: Any) -> str | None:
    """Normalize common Hugging Face text-generation response formats."""
    if isinstance(result, list) and result and isinstance(result[0], dict):
        text = result[0].get("generated_text")
        return text if isinstance(text, str) else None
    if isinstance(result, dict):
        text = result.get("generated_text")
        return text if isinstance(text, str) else None
    return None


def extract_verilog(text: str) -> str:
    """Strip an optional Markdown code fence before passing code to a compiler."""
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        lines = stripped.splitlines()
        return "\n".join(lines[1:-1]).strip()
    return stripped


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG") == "1")
