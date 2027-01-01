# AskSheet

**Ask your data. Get answers.**

AskSheet turns your spreadsheets into answers. Upload an Excel or CSV file and ask questions in plain English, like *"Why did sales drop in March?"* or *"Who are my top 10 customers?"* AskSheet plans the analysis, writes and safely runs the code, and gives you charts with a short, clear explanation.

Bring your own API key from **Claude, OpenAI, DeepSeek, Grok or Groq**. Free and open source. Self-host it in minutes.

> Built on the engine of [Microsoft TaskWeaver](https://github.com/microsoft/TaskWeaver) (MIT licence). AskSheet is an independent project and is not made or endorsed by Microsoft. See [NOTICE](NOTICE).

## Status

**Version 0.2 (engine + backend API).** The engine supports 5 AI providers, and the backend API handles uploads, questions, charts and reports. The web app is coming next.

## Supported AI providers

| Provider | `llm.api_type` | API key variable | Example model* |
|---|---|---|---|
| OpenAI | `openai` | `OPENAI_API_KEY` | `gpt-4.1` |
| Claude (Anthropic) | `anthropic` | `ANTHROPIC_API_KEY` | `claude-sonnet-4-6` |
| DeepSeek | `deepseek` | `DEEPSEEK_API_KEY` | `deepseek-v4-flash` |
| Grok (xAI) | `grok` | `XAI_API_KEY` | `grok-4.7` |
| Groq | `groq` | `GROQ_API_KEY` | `llama-3.3-70b-versatile` |

\* Model names change often. Always check your provider's current model list. AskSheet never guesses a model: you must set `llm.model`.

## Quick start

Requires Python 3.10 or newer.

```bash
git clone https://github.com/EfajTahamidRifat/AskSheet.git
cd AskSheet
pip install -e .
```

Edit `project/asksheet_config.json`:

```json
{
  "llm.api_type": "deepseek",
  "llm.model": "deepseek-v4-flash",
  "execution_service.kernel_mode": "local"
}
```

Set your key as an environment variable (safer than putting it in the file):

```bash
export DEEPSEEK_API_KEY="your-key"
```

Ask a question from Python:

```python
from asksheet.app import AskSheetApp

app = AskSheetApp(app_dir="./project")
session = app.get_session()

round = session.send_message(
    "Load the file and show the 3 days with the highest values.",
    files=[{"name": "demo_data.csv", "path": "./project/sample_data/demo_data.csv"}],
)
print(round.post_list[-1].message)

app.stop()
```

### Where the code runs

- **`container` mode (default, safer):** AI-written code runs inside Docker. Needs Docker running.
- **`local` mode:** code runs on your own machine. Fine for testing with your own data only.

### Embeddings

Some optional features (experience memory, plugin selection) need embeddings. They are off by default. To use them, either install the free local option with `pip install -e ".[embeddings]"` (the default `sentence_transformers`), or set `"llm.embedding_api_type": "openai"` and an `OPENAI_API_KEY`. OpenAI embeddings work with any chat provider.

## Backend API

Start the server:

```bash
export ASKSHEET_PROVIDER=deepseek
export ASKSHEET_MODEL=deepseek-v4-flash
export DEEPSEEK_API_KEY="your-key"
asksheet-server            # http://127.0.0.1:8000, docs at /docs
```

| Method | Path | What it does |
|---|---|---|
| GET | `/api/health` | Server is up |
| GET | `/api/about` | Project and author info (for the loading screen) |
| GET | `/api/config` | Provider, model, limits and whether it is ready |
| POST | `/api/sessions` | Start a new analysis session |
| POST | `/api/sessions/{id}/files` | Upload CSV, TSV, Excel or JSON files |
| POST | `/api/sessions/{id}/ask` | Ask a question: `{"question": "..."}` |
| GET | `/api/sessions/{id}/artifacts/{name}` | Download a chart or result file |
| GET | `/api/sessions/{id}/report?format=html` | Download a report (`html` or `markdown`) |
| GET | `/api/sessions/{id}` | Files and past questions |
| DELETE | `/api/sessions/{id}` | Close the session and delete its files |

A question returns the answer, the code that ran, and links to any charts or files the code saved.

Server settings (environment variables):

| Variable | Meaning | Default |
|---|---|---|
| `ASKSHEET_PROVIDER` | `openai`, `anthropic`, `deepseek`, `grok` or `groq` | `deepseek` |
| `ASKSHEET_MODEL` | Model name (required) | none |
| `ASKSHEET_API_BASE` | Custom API address, for example a proxy | provider default |
| `ASKSHEET_KERNEL_MODE` | `container` (Docker, safer) or `local` | `container` |
| `ASKSHEET_APP_DIR` | Engine project folder | `./project` |
| `ASKSHEET_DATA_DIR` | Where uploads, charts and sessions are kept | `./asksheet-data` |
| `ASKSHEET_MAX_UPLOAD_MB` | Largest upload | `25` |
| `ASKSHEET_ALLOWED_ORIGINS` | Web addresses allowed to call the API | `http://localhost:3000` |
| `ASKSHEET_SESSION_TTL_MIN` | Close idle sessions after this many minutes | `60` |

Safety built in: only allowed file types and sizes, safe file names, one question at a time per session, and result files are only served from inside the session's own folder.

## Run the tests

```bash
pip install -e ".[dev]"
pytest
```

## Roadmap

- [x] Engine cleaned up and renamed
- [x] 5 AI providers: OpenAI, Claude, DeepSeek, Grok, Groq
- [x] Backend API: upload, ask, charts, report
- [ ] Web app: chat, charts, provider settings
- [ ] One-command Docker setup

## Author

Built by **Efaj Tahamid Rifat**.

- Email: efajtahamid@gmail.com
- Portfolio: [efajtahamid.monster](https://efajtahamid.monster)
- GitHub: [@EfajTahamidRifat](https://github.com/EfajTahamidRifat)

Need a custom AI data tool for your business? Get in touch.

## License

MIT. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
