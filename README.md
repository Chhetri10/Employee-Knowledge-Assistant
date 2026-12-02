<<<<<<< HEAD
# Employee Knowledge Assistant

Ask questions about fictional Northstar company policies and see whether the answer came from the knowledge base or the semantic cache. The app runs on the CPU, serves a TypeScript frontend through FastAPI, and writes its cache and statistics to SQLite. All packages and model weights are free. The initial downloads require internet access. After setup, inference and the frontend work offline.

## Run on this computer

Open this folder in VS Code. In its PowerShell terminal, run:

```powershell
.\start.cmd
```

Wait until Uvicorn reports that it is running, then open http://127.0.0.1:8000. Leave the terminal open while using the app. Press Ctrl+C to stop the server. If an earlier instance is still running, stop it before launching the updated version.

Windows Application Control blocked the PyTorch DLL on this computer with `WinError 4551`. The command above selects the NumPy CPU implementation of the same MiniLM checkpoint. Sentence Transformers remains the default elsewhere, and the app automatically switches to NumPy if it encounters that same Windows error.

## Set up on another computer

Use Python 3.14 on Windows. From the project folder:

```powershell
python -m venv .venv
$assistantPython = "./.venv/Scripts/python.exe"
& $assistantPython -m pip install -r requirements.txt
& $assistantPython -m app.download_model
.\start.cmd
```

If PyTorch installation fails with a Windows path-length error, create the environment at a shorter path and set `$assistantPython` to its interpreter. Use `& $assistantPython -m uvicorn app.main:app --host 127.0.0.1 --port 8000` to launch from a custom environment path. In VS Code, select the same interpreter with **Python: Select Interpreter**.

If Windows Application Control blocks SQLAlchemy's `_result_cy` extension, reinstall the same version as a pure-Python build. With `$assistantPython` set to the project's interpreter, run:

```powershell
$env:DISABLE_SQLALCHEMY_CEXT = "1"
& $assistantPython -m pip install --force-reinstall --no-deps --no-binary SQLAlchemy SQLAlchemy==2.1.9
```

The compiled frontend is included. To rebuild it after changing TypeScript, install Node.js and run `npm.cmd ci` followed by `npm.cmd run build`.

## Try the cache

Start with a fresh database and ask **How many paid vacation days do I get?**. Then ask **How many paid vacation days do I receive?**. Both should cite the Annual Leave Policy. The second wording should be a semantic cache hit. Ask **How many paid sick days do I get?** to see a different policy, or **What is the capital of France?** to see how the app handles questions outside the knowledge base.

## API

| Method and path | Purpose |
| --- | --- |
| `POST /api/ask` | Takes JSON such as `{"question":"How many paid vacation days do I get?"}`. Returns the answer, source, outcome, and available similarity scores. |
| `GET /api/policies` | Lists the fictional policies and their example questions. |
| `GET /api/stats` | Returns total questions, cache hits, knowledge base answers, unanswered questions, current-version cache entries, and cache hit rate. |
| `GET /openapi.json` | Returns the API schema. |

The cache hit rate is hits divided by all accepted questions, including unanswered ones. Statistics accumulate across restarts. The dashboard and API are served on loopback for single-machine use.

## How matching works

At startup, the local MiniLM model embeds the example questions in `app/policies.json`. Each request embeds the question once. NumPy compares normalized vectors using dot products, which equal cosine similarity. The API scores each policy by its strongest example and requires both a minimum score and a lead over the runner-up.

For a confidently matched policy, the assistant compares the question against its latest 500 cached vectors. It reuses the stored answer when the closest vector clears the cache threshold. Otherwise it returns the curated policy answer and caches it. Resolving the policy first prevents a cache match from crossing policy boundaries. Every request still runs the embedding model and the small policy scan, so a cache hit demonstrates semantic reuse without implying a speedup. Similarity scores are heuristic and thresholds can be adjusted in `app/main.py`.

Edit `app/policies.json` and restart the server to update the knowledge base. Policy edits change the cache version, so previous cached answers are skipped. SQLite stores answer vectors, cached policy answers, and outcome counts in `var/assistant.db`. Raw questions are not stored.

## Files

- `app/main.py` contains the API, SQLite models, and matching logic.
- `app/policies.json` is the fictional knowledge base.
- `app/download_model.py` downloads the pinned model for offline use.
- `app/numpy_minilm.py` runs the pinned checkpoint with NumPy when PyTorch is unavailable.
- `frontend/src/app.ts` handles the form and statistics.
- `frontend/static/` contains the browser assets served by FastAPI.

=======
# Employee-Knowledge-Assistant
>>>>>>> 103e0c7e628dfab99cdd115eb09eab1f9c079ad9
