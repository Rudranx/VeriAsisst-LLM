# VeriAssist

VeriAssist turns natural-language hardware requirements into a Verilog RTL starting point. It provides a lightweight browser interface, a Flask API that calls a Hugging Face text-generation model, and optional syntax validation with Icarus Verilog.

> Generated RTL is not verified hardware. Review it, lint it, simulate it, and run synthesis checks before using it in an FPGA or ASIC design.

## Highlights

- Generate Verilog from a plain-English design prompt
- Validate generated Verilog syntax with Icarus Verilog
- Keep Hugging Face credentials on the server, outside the frontend
- Enforce configurable prompt and code size limits
- Return clear errors for invalid input, upstream failures, and timeouts
- Restrict browser access through configurable CORS origins
- Test API behavior and evaluate model quality with repeatable prompt cases

## Architecture

```mermaid
flowchart LR
    U[Hardware designer] -->|Describe RTL requirement| FE[Static frontend: HTML, CSS, JavaScript]
    FE -->|POST /generate with prompt| API[Flask API]
    API -->|Bearer token and prompt| HF[Hugging Face Inference API]
    HF -->|Generated text| API
    API -->|JSON: response| FE
    FE -->|Display / copy RTL| U

    FE -->|POST /validate with code| API
    API -->|Temporary .v file| IV[Icarus Verilog: syntax check]
    IV -->|Diagnostics + exit code| API
    API -->|JSON: valid, diagnostics| FE
```

### Generate-request flow

```mermaid
sequenceDiagram
    actor User
    participant Browser as Frontend
    participant API as Flask API
    participant Model as Hugging Face model

    User->>Browser: Enter hardware prompt
    Browser->>API: POST /generate { prompt }
    API->>API: Validate JSON, prompt, limits, and configuration
    API->>Model: POST inference request with Bearer token
    Model-->>API: generated_text
    API->>API: Normalize supported response formats
    API-->>Browser: 200 { response }
    Browser-->>User: Show generated Verilog
```

### Backend responsibilities

| Component | Responsibility |
| --- | --- |
| `Frontend/index.html` | Collects prompts, calls the API, renders generated RTL, copies output, and requests validation. |
| `Backend/app.py` | Exposes HTTP endpoints, validates input, configures CORS, calls Hugging Face, and invokes Icarus Verilog. |
| Hugging Face Inference API | Runs the configured text-generation model. |
| Icarus Verilog | Performs a syntax compilation check only; it does not verify behavior or synthesizability. |
| `Backend/evaluation/` | Runs a small, repeatable set of generation-and-validation quality checks. |
| `Backend/tests/` | Covers request validation, model-response handling, timeouts, and unavailable compiler behavior. |

## Repository layout

```text
VeriAssist-main/
|-- Frontend/
|   `-- index.html             # Single-page browser client
|-- Backend/
|   |-- app.py                 # Flask application and API routes
|   |-- requirements.txt       # Python dependencies
|   |-- Dockerfile             # Production-oriented API container
|   |-- .env.example           # Configuration template (no real secrets)
|   |-- tests/test_app.py      # Backend unit tests
|   `-- evaluation/
|       |-- evaluate.py        # Prompt-quality evaluator
|       `-- cases.json         # Evaluation prompts and expected concepts
`-- VeriAssist.ipynb           # Project notebook
```

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Reports service availability and whether required model settings are present. |
| `POST` | `/generate` | Sends a valid hardware prompt to the configured Hugging Face model. |
| `POST` | `/validate` | Checks a Verilog string with Icarus Verilog. |

### `POST /generate`

Request:

```json
{ "prompt": "Write a parameterized synchronous up-counter with reset and enable." }
```

Success response:

```json
{ "response": "module counter; /* generated RTL */ endmodule" }
```

### `POST /validate`

Request:

```json
{ "code": "module counter; endmodule" }
```

Success response:

```json
{ "valid": true, "diagnostics": "" }
```

The validation endpoint accepts optional Markdown code fences and removes them before compiling. It creates a temporary `.v` file, runs `iverilog -g2012 -t null`, returns the compiler diagnostics, then removes the temporary file.

## Quick start

### Prerequisites

- Python 3.12 or compatible Python 3 release
- A Hugging Face access token and a deployed/fine-tuned text-generation model
- Icarus Verilog for syntax validation (optional for generation, required for `/validate`)
- A static web server for the frontend, such as VS Code Live Server

### 1. Configure the backend

```powershell
cd Backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Update `Backend/.env` with your Hugging Face token and model ID:

```dotenv
HF_TOKEN=hf_your_access_token
MODEL_NAME=your-username/your-verilog-model
```

### 2. Start the API

```powershell
cd Backend
python app.py
```

The development server listens on `http://127.0.0.1:5000`.

### 3. Run the frontend

Serve the `Frontend` directory with a static server and open `index.html`. The bundled client points to `http://127.0.0.1:5000` by default. If your API runs elsewhere, update `API_BASE_URL` near the bottom of `Frontend/index.html`.

## Configuration

Set configuration in `Backend/.env`; do not commit that file.

| Variable | Required | Purpose | Default |
| --- | --- | --- | --- |
| `HF_TOKEN` | Yes | Hugging Face access token used by the API. | Not set |
| `MODEL_NAME` | Yes | Hugging Face model ID. | Not set |
| `CORS_ORIGINS` | No | Comma-separated permitted frontend origins. | `http://localhost:5500,http://127.0.0.1:5500` |
| `REQUEST_TIMEOUT` | No | Hugging Face request timeout in seconds. | `60` |
| `MAX_PROMPT_LENGTH` | No | Largest accepted prompt length. | `4000` |
| `MAX_VERILOG_LENGTH` | No | Largest accepted RTL payload for validation. | `20000` |
| `IVERILOG_PATH` | No | Icarus Verilog command or executable path. | `iverilog` |
| `FLASK_DEBUG` | No | Enable Flask debug mode locally by setting to `1`. | `0` |

## Testing

Run the backend test suite:

```powershell
cd Backend
python -m unittest discover -s tests -v
```

## Evaluate model quality

With the API running and Icarus Verilog installed, execute the bundled benchmark:

```powershell
cd Backend\evaluation
python evaluate.py --api-url http://127.0.0.1:5000
```

Each case in `cases.json` checks that the generated response compiles and includes required hardware concepts. Add representative prompts as your model and prompt strategy evolve.

## Docker deployment

`Backend/Dockerfile` builds an API container with Gunicorn and Icarus Verilog included.

```powershell
cd Backend
docker build -t veriassist-api .
docker run --rm -p 5000:5000 --env-file .env veriassist-api
```

For production:

- Keep `HF_TOKEN` in the deployment platform's secret manager; never publish `.env`.
- Set `CORS_ORIGINS` to the exact HTTPS origin of the deployed frontend.
- Set `FLASK_DEBUG=0`.
- Update `API_BASE_URL` in the frontend to the public API URL.
- Use HTTPS and restrict access to the API as appropriate for your environment.

## Safety and limitations

- The model can produce incomplete, unsafe, or functionally incorrect RTL.
- Passing syntax validation does not establish functional correctness, timing closure, reset safety, CDC correctness, or target-device synthesizability.
- Validate against your coding standards and run simulation, linting, formal checks, and synthesis before use.
- The frontend never receives the Hugging Face token; it is used only by the backend.

## License

No license file is currently included. Add one before distributing or reusing the project outside its intended scope.
