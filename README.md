# ReelKosha V2

**Ask a question. Find the exact moment.**

Search across training videos, ask follow-up questions and open the exact passage supporting an answer. V2 adds a local retrieval and question-answering pipeline to the V1 uploader, player, transcript, screen reader and bookmarks.

## First run on Windows

Extract the entire ZIP to a writable folder. Install 64-bit Python 3.12 or 3.11. If you have videos in a V1 installation that you want to keep, read **Import V1 data** before opening the app for the first time.

| Launcher | What you get |
| --- | --- |
| **Start-ReelKosha.cmd** | Hybrid retrieval, timestamped source excerpts, uploads, local Whisper transcription and SQLite storage. |
| **Start-With-Ollama.cmd** | The same app with generated answers. Install and open Ollama first. The launcher requests the local Qwen 2.5 3B model when missing. |

The launchers create a Python virtual environment and install packages. First use needs internet access for dependencies and approximately 180 MB of search models. Local generation with Ollama requires an additional model download and more memory. No paid API key is required. The browser opens at [127.0.0.1:8741](http://127.0.0.1:8741) once the app is ready. Keep the terminal open. Stop with Ctrl+C.

The compiled frontend is already included. You can run the app without Node.js. If model setup fails, the launcher keeps keyword search available. To retry setup inside the extracted folder, run the following in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m reelkosha.models
```

## Try the three included lessons

1. Open **Ask** and select “What caused the KeyError in pandas, and how was it fixed?”
2. Select the evidence at **00:07** to see the lookup fail. At **00:14** the trailing space becomes visible. At **00:21** the instructor applies `str.strip()`.
3. Ask “Did it work?” to open the successful lookup at **00:28**.
4. Start a new chat and ask “Compare the KeyError fixes in both videos.” The dictionary lesson uses `dict.get()` at **00:22**.
5. In **Search**, try “Where is the extra whitespace removed?” The caption uses “trailing space”. This is an example of a meaning-based match.

Select a citation to play a passage, click the transcript to change position, or use the bookmark to save the current moment. Changing the video scope or leaving Ask starts a fresh conversation. The server retains the last relevant question and source per conversation for up to 30 minutes of inactivity, cleaned up on the next request. The interface keeps the most recent eight turns in memory.

**Standalone HTML preview.** Open the separate demo in Chrome or Edge after downloading it. Ask contains seven recorded results, including Qwen responses, a source excerpt fallback and an unanswered question. The timestamps, videos, transcript, bookmarks and keyword search work locally. The project ZIP provides live inference and uploads. Model weights are downloaded during setup and are separate from both files.

## Run from VS Code, macOS or Linux

Use the interpreter in your virtual environment for every Python command. For Windows PowerShell, create the environment using `py -3.12 -m venv .venv` and use `.\.venv\Scripts\python.exe` in place of `python` below.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-speech.txt
python -m reelkosha.models
python run.py
```

For a lighter installation with captions and screen reading, install `requirements.txt`. To enable speech later, install `requirements-speech.txt` and restart.

### Enable generation

Choose one local provider. The default `extractive` mode quotes the retrieved transcript, including citations.

**Ollama** works with the local server. With Ollama running, use the following commands on macOS or Linux.

```bash
ollama pull qwen2.5:3b
REELKOSHA_LLM=ollama python run.py
```

On Windows, open Ollama and run `Start-With-Ollama.cmd` from the project folder. If `ollama` is on your PATH and you already set up `.venv`, you can also start it from PowerShell.

```powershell
ollama pull qwen2.5:3b
$env:REELKOSHA_LLM = 'ollama'
.\.venv\Scripts\python.exe run.py
```

**GGUF** uses llama-cpp-python in the same process. This is the generation path used to record the demo. A C/C++ build toolchain may be needed to install the package. The pinned quantized Qwen 2.5 1.5B model is about 1.1 GB.

```bash
python -m pip install -r requirements-local-llm.txt
python -m reelkosha.models --llm
REELKOSHA_LLM=gguf python run.py
```

The generator receives the question, prior topic for a follow-up, and selected text excerpts. It never determines video timestamps. The server maps source numbers to stored cues. It rejects malformed citations, unsupported numbers or identifiers, and claims with insufficient word overlap. It can add a transcript excerpt for a missed step. These checks do not prove factual accuracy. If generation fails, the app displays source excerpts. If no supporting passages are found, the app says so.

## PostgreSQL and Docker Compose

The Compose configuration runs PostgreSQL with pgvector, Ollama and FastAPI with the compiled React interface. A one-time preparation service pulls the chat model. The initial build and model downloads can take several minutes. Use Docker Desktop with Linux containers or Docker Engine with the Compose plugin.

```bash
docker compose up --build
```

Open [127.0.0.1:8741](http://127.0.0.1:8741) after the app starts. Run `docker compose down` to stop. Named volumes keep media, model caches and the database. The default Compose deployment starts a separate collection. Local SQLite data is not copied automatically. Database credentials in the Compose file are for an isolated local development stack. Only the app is mapped to the host loopback address.

To run directly against an existing PostgreSQL server, use a **dedicated empty database** with the vector extension available. Set `REELKOSHA_DATABASE_URL` to the connection string in the shell before starting the app. The schema in `reelkosha/schema.sql` creates the extension and tables. If your account cannot enable extensions, have the database owner enable `vector` first. The app uses native PostgreSQL full-text search and exact cosine distance through pgvector. The SQLite version uses FTS5 and a local NumPy vector scan. Both paths run the same reranker.

## Import V1 data

The starter lessons are included in V2. This step is only needed for your own V1 uploads.

Stop both servers. In a new V2 folder, install dependencies and prepare search models as shown above. Run the import before the first launch, with no existing destination directory. The script reads a snapshot of the original database, copies media and retains cue IDs. Leave the V1 folder intact. V1 browser bookmarks depend on the same browser origin.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-speech.txt
.\.venv\Scripts\python.exe -m reelkosha.models
.\.venv\Scripts\python.exe tools\import_v1.py "C:\Projects\ReelKosha-V1\data"
```

For PostgreSQL, set the database URL before import and use that same value when launching. The importer expects a fresh database. To use another folder, set `REELKOSHA_DATA` before importing and keep it set at launch. Keep separate media directories for independent stores.

## Index your lectures

Use **Upload video** to add an H.264 MP4 with AAC audio or a compatible WebM. Limits are 1 GiB, two hours and 4K per upload. Videos are copied, with no transcoding. A single background worker processes jobs sequentially. Follow progress in **Library**. A failed upload can be removed and added again.

| Evidence | Setup and precision |
| --- | --- |
| SRT or WebVTT captions | Select a UTF-8 file up to 5 MiB. Search uses its supplied time boundaries. |
| Speech | faster-whisper runs on CPU. Its default English model downloads at first use. Names, code and timings can be inaccurate. |
| Screen text | Install Tesseract with English language data on PATH, then restart. Sampling every three seconds may miss small text or short events. Use it alone or alongside speech or captions. |

To exercise indexing with the packaged videos, upload `samples/pandas.mp4` with `samples/pandas.vtt` under a different title. Filter Ask to the new title, then repeat with automatic transcription.

## How retrieval works

1. PyAV decodes the recording. Each caption, speech segment or screen observation retains its source and start and end times.
2. A window combines each focal cue with nearby cues and overlapping screen or speech evidence. The original start time remains the playback target.
3. ONNX Runtime runs the Sentence Transformers all-MiniLM-L6-v2 encoder with masked mean pooling. It blends each normalized 384-dimensional cue embedding with the surrounding window embedding. Cached vectors are reused on restart.
4. The backend takes up to 40 lexical and 32 semantic candidates. It combines the lists using reciprocal rank fusion, then reranks up to 24 passages using the MS MARCO MiniLM cross-encoder, lexical overlap, similarity and cues for errors, fixes and reruns.
5. Ask selects a short evidence set, retrieves neighboring steps where relevant and can compare up to three recordings. Users can jump directly to the original video and inspect the source. Follow-ups use a short-lived topic and anchor, so long or ambiguous conversations can lose context.

This is a single-user local application with one app process per data directory. It has no user accounts, durable queue or distributed processing. Videos stay on the host by default. Local query text may appear in access logs. If you configure a remote Ollama URL, the service will receive the selected excerpts and question. Copied playback links require the same running server and data.

## Configuration

| Environment variable | Default and purpose |
| --- | --- |
| REELKOSHA_SEARCH | `auto` uses the pinned local models when cached. `hybrid` requires both models. `keyword` skips them. |
| REELKOSHA_LLM | `extractive`, `ollama` or `gguf` |
| REELKOSHA_OLLAMA_URL | `http://127.0.0.1:11434` |
| REELKOSHA_CHAT_MODEL | `qwen2.5:3b` for Ollama |
| REELKOSHA_GGUF | Optional local path to a compatible ChatML GGUF model |
| REELKOSHA_MODEL | Whisper model name or directory. Default is `tiny.en`. |
| REELKOSHA_DATABASE_URL | Unset uses SQLite. Set for PostgreSQL. |
| REELKOSHA_DATA | Local data folder. Defaults to `data` beside run.py. |
| REELKOSHA_PORT | Default is 8741. Set REELKOSHA_NO_BROWSER=1 to suppress browser launch. |

## API example

[API documentation](http://127.0.0.1:8741/docs) is available while the app runs. Include the header `X-ReelKosha: local` for POST and DELETE calls. Use `/api/search?q=KeyError&mode=hybrid` for ranked passages. Omitting the mode preserves the V1 lexical API.

```python
import httpx

with httpx.Client(base_url="http://127.0.0.1:8741",
                  headers={"X-ReelKosha": "local"}, timeout=120) as client:
    session = ""
    for question in ["How was the KeyError fixed?", "Did it work?"]:
        response = client.post("/api/ask", json={
            "question": question, "video": "pandas", "session": session
        })
        response.raise_for_status()
        answer = response.json()
        session = answer["session"]
        print(answer["mode"], answer["notice"])
        for claim in answer["claims"]:
            print(claim["text"])
            for n in claim["sources"]:
                source = answer["sources"][n - 1]
                print(source["title"], source["start"], source["text"])
```

## Checks and evaluation

Use Node.js 22 or newer for editing the frontend. Run the checks from the root folder with the virtual environment active.

```bash
python -m pip install -r requirements-dev.txt
npm ci --prefix frontend
npm run build --prefix frontend
python -m pytest -q
python tools/create_demo.py
node frontend/test-ui.mjs
node frontend/test-live.mjs
python tools/evaluate.py
```

The last command requires cached search models. Optional integration tests use `RK_TEST_OCR=1`, `RK_TEST_SPEECH=1`, `RK_TEST_LLM=1`, and `TEST_DATABASE_URL` pointing to a new empty test database. The PostgreSQL test writes test data. The LLM test needs the GGUF dependencies and cached Qwen model. The UI tests exercise React in JSDOM with simulated video controls. They check timestamps and API calls without rendering CSS or decoding media.

Measured first-result matches are shown below. A match requires the expected video, a start time within half a second and the expected stage label. Unanswerable questions count separately.

| Synthetic set | Keyword | Hybrid | Hybrid correctly returned no result |
| --- | ---: | ---: | ---: |
| Three development videos | 14/19 | 19/19 | 5/5 |
| Four additional caption sets | 6/9 | 7/9 | 3/3 |

The three video examples informed the ranking rules. These are small regression checks. The separate caption check missed two exact timestamps involving chronological validation and sales error metrics. Both selected the right lecture. See `evaluation/samples.json` for missed queries and reciprocal rank. Generated answer quality requires separate evaluation. Performance on long, real course recordings remains unmeasured.

The seven offline examples are stored in `samples/answers.json`. Recreate them with `python tools/export_examples.py` after setting up the local GGUF model. Then run `python tools/create_demo.py`. The recording generator requires separate development dependencies listed in `tools/make_samples.py`.
