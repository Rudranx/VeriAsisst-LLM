# VeriAssist

VeriAssist is a small web application that sends natural-language hardware descriptions to a Hugging Face text-generation model and displays the generated Verilog RTL.

> Generated RTL is a starting point, not verified hardware. Review, lint, synthesize, and simulate it before using it in a design.

## Features

- Input validation and clear API errors
- Timeouts and safe handling of Hugging Face inference failures
- Environment-based configuration—no token is stored in source code
- Restricted, configurable CORS origins
- Health endpoint and automated backend tests
- Icarus Verilog syntax validation directly in the UI
- A repeatable prompt evaluation suite for tracking model quality

## Run locally

1. Create a Hugging Face access token and configure the model you deployed or fine-tuned.
2. In `Backend`, create a virtual environment and install dependencies:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

3. Edit `Backend/.env` and set `HF_TOKEN` and `MODEL_NAME`.
4. Start the API:

   ```powershell
   python app.py
   ```

5. Serve `Frontend` using a static web server (for example, VS Code Live Server) and open `index.html`. Its default API target is `http://127.0.0.1:5000`.

## Configuration

| Variable | Purpose |
| --- | --- |
| `HF_TOKEN` | Hugging Face access token (required) |
| `MODEL_NAME` | Hugging Face model ID (required) |
| `CORS_ORIGINS` | Comma-separated frontend origins allowed to call the API |
| `REQUEST_TIMEOUT` | Upstream request timeout in seconds (default: 60) |
| `MAX_PROMPT_LENGTH` | Maximum prompt size (default: 4000) |
| `FLASK_DEBUG` | Set to `1` only while developing locally |

## Test

```powershell
cd Backend
python -m unittest discover -s tests -v
```

## Validate generated RTL

The **Validate Verilog** button compiles the displayed output with [Icarus Verilog](https://steveicarus.github.io/iverilog/). Install it on the API host and ensure `iverilog` is on `PATH`; otherwise set `IVERILOG_PATH` in `.env`. Validation checks syntax only—it does not prove functional correctness, timing, or synthesizability on a target FPGA/ASIC.

## Evaluate model quality

With the API running and Icarus Verilog installed, run the small benchmark suite:

```powershell
cd Backend\evaluation
python evaluate.py --api-url http://127.0.0.1:5000
```

The evaluator records a pass only when a response compiles and includes the required concepts for each case. Add representative prompts to `cases.json` as the model improves, and report the score in the project README or release notes.

## Deployment notes

Set production environment variables in your hosting provider; never upload `.env` or a Hugging Face token. The included `Backend/Dockerfile` runs the API with Gunicorn and bundles Icarus Verilog. Deploy that service, set `HF_TOKEN`, `MODEL_NAME`, and the exact `CORS_ORIGINS` value in the host dashboard, then replace `API_BASE_URL` in `Frontend/index.html` with the public API URL before deploying the static frontend. Keep `FLASK_DEBUG=0` and use HTTPS.
