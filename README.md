# ReelKosha V3

Find a diagram, graph or code change inside a recording. See the exact screenshot the search selected, compare adjacent scenes, then play the video at that timestamp.

## Start on Windows

1. Right-click the ZIP, choose **Extract All** and open the inner **ReelKosha** folder that contains `run.py`. If you want to copy earlier uploads, follow **Import V1 or V2 data** below before starting.
2. Install 64-bit Python 3.12 or 3.11, including the Python launcher. In a new PowerShell window check `py -3.12 --version`. Replace 3.12 with 3.11 if needed.
3. Double-click **Start-ReelKosha.cmd**. Alternatively, in VS Code use **File → Open Folder**, choose the inner folder, then **Terminal → New Terminal** and run one command.

```powershell
.\Start-ReelKosha.cmd
```

4. Leave the window open while dependencies and models download. Your browser opens at [127.0.0.1:8741](http://127.0.0.1:8741). Press Ctrl+C in the terminal to stop the server. Use the same command to run it again.

The React build is included. The default launcher uses SQLite, local CPU inference and no API keys. It works without Ollama, Node.js or Docker. The first run needs network access for pip, CLIP (about 155 MB) and text search (about 180 MB). Whisper downloads separately on first transcription. Model weights are stored outside the project, in the user's model cache.

### Pick one launcher

| Windows launcher | What it enables |
|---|---|
| **Start-ReelKosha.cmd** | Scene detection, CLIP visual search, comparisons, transcript search, uploads and source excerpts. Start here. |
| **Start-With-Ollama.cmd** | Adds generated answers to text questions using `qwen2.5:3b`. |
| **Start-With-Vision.cmd** | Uses `qwen2.5vl:3b` for text and visual questions. Sends a selected screenshot or a comparison pair, question, OCR and nearby captions to the local model when requested. |

The last two options require a running [Ollama installation](https://ollama.com/download/windows). They check the program, local server and selected model separately, download a missing model and fall back to the main app if setup fails. Image-based model answers are experimental. Local inference can be slow on CPU. The launchers use the loopback server on port 11434. For an existing remote server, use manual setup and check the privacy notes below.

## A two-minute walkthrough

1. In **Scenes** select **Confusion matrix**. The player should land on **00:06** in the silent model diagnostics video. This sample has no audio, captions or OCR in its visual index.
2. Choose **Inspect frame** to read the static image. Select **Compare** to put it beside the previous scene. Each image has a button to jump back to the recording.
3. Search **str.strip()** and select the pandas lesson at **00:21**. Compare it to **00:14** to inspect the changed code and the OCR line differences. The bookmark stores this frame in **Saved**.
4. With the vision launcher, open **Inspect frame** on the bar chart and ask “Which model has the tallest bar?” Compare the answer with the Boost bar. The model can misread small text, numbers and code. A screenshot cannot independently prove the program ran correctly.
5. In **Ask**, choose **Auto**, **Visual scenes** or **Transcript and OCR**. Auto routes common visual questions to the scene index. A visual question is independent of earlier turns. To ask about one exact image, use **Inspect frame**. Without a vision model, visual questions return clickable matches.
6. To test your own clip, click **Upload video**, choose **Visual scenes only** for a silent clip, and select **Upload and index**. After the status in **Library** becomes ready, open **Scenes** and select the video filter. For narrated lessons select speech or captions. All modes include visual chapters. You can test with `samples/charts.mp4` or `samples/pandas.mp4` plus `samples/pandas.vtt`.

The separate **ReelKosha-V3-Demo.html** opens locally in Chrome or Edge. It contains four embedded videos, 20 indexed scenes, recorded Ask examples, offline label and text search, comparison and bookmarking. Live image embeddings, custom questions and uploads require the full project.

## Troubleshooting

- If PowerShell cannot find the launcher, use `dir` and verify that the folder contains the three CMD files. Open the extracted project instead of the ZIP.
- If Ollama is missing, install the Windows application and completely reopen VS Code. If it is installed but unreachable, open it from the Start menu. Run `ollama list` to check the connection. For a failed vision download, check available disk space and run `ollama pull qwen2.5vl:3b`.
- If the browser does not open, visit [the local app](http://127.0.0.1:8741). A port conflict usually means the previous instance is still running. Stop that terminal with Ctrl+C.
- If CLIP or text models fail to download, browsing and local text matches remain available. Re-run the commands below from the project folder after the first setup, then restart. The next start prepares missing image embeddings for earlier uploads.

```powershell
.\.venv\Scripts\python.exe -m reelkosha.clip
.\.venv\Scripts\python.exe -m reelkosha.models
```

## How visual search works

- **Scene detection.** PyAV decodes the recording. At roughly half-second intervals, the detector compares a 192 × 108 RGB image with the previous retained scene. It checks both the fraction of changed pixels and concentrations of changes in small regions. It skips near-duplicates, keeps at least a second between scenes and increases the interval for longer videos. It retains up to 480 JPEG keyframes per video. Quick edits, fades and small changes can be missed.
- **Visual retrieval.** A pinned, quantized [CLIP ViT-B/32 ONNX export](https://huggingface.co/Xenova/clip-vit-base-patch32) embeds the centre crop and the complete frame. The combined 512-dimensional vector is compared with the search phrase and a small vocabulary of visual categories. Label matching, time-aligned speech, captions, screen text and image similarity contribute to the ranking. Labels are estimates. Unrelated queries can retrieve weak image matches.
- **Chapters and code.** Each visual chapter starts at a sampled frame. Its heading comes from a nearby caption, screen text or inferred image label. With Tesseract enabled, adjacent OCR lines are compared as additions and removals. These OCR differences approximate edits. ReelKosha does not parse or execute the code. Pixel percentages count changes in the downsampled images.
- **Evidence.** The app stores the JPEG and the sampled timestamp together. A transcript citation points to the spoken passage and can show an earlier thumbnail from the same scene. Visual citations point to the sampled frame itself. A vision request uses the highest-ranked frame or a selected before/after pair. The server fixes the frame IDs outside the model. Verify generated interpretations against the images.
- **Storage.** Frames, OCR, and CLIP vectors are stored in the same database as video metadata. A foreign key removes them with the video. Both local and PostgreSQL modes rank image vectors in the app. Text embeddings use pgvector for PostgreSQL. Large collections need a more scalable vector index.

## Try the three Python lessons

1. Open **Ask** and select “What caused the KeyError in pandas, and how was it fixed?”
2. Select the evidence at **00:07** to see the lookup fail. At **00:14** the trailing space becomes visible. At **00:21** the instructor applies `str.strip()`.
3. Ask “Did it work?” to open the successful lookup at **00:28**.
4. Start a new chat and ask “Compare the KeyError fixes in both videos.” The dictionary lesson uses `dict.get()` at **00:22**.
5. In **Search**, try “Where is the extra whitespace removed?” The caption uses “trailing space”. This is an example of a meaning-based match.

Select a citation to play a passage, click the transcript to change position, or use the bookmark to save the current moment. Changing the video scope or leaving Ask starts a fresh conversation. The server retains the last relevant question and source per conversation for up to 30 minutes of inactivity, cleaned up on the next request. The interface keeps the most recent eight turns in memory.

## Run from VS Code, macOS or Linux

Use the interpreter in your virtual environment for every Python command. For Windows PowerShell, create the environment using `py -3.12 -m venv .venv` and use `.\.venv\Scripts\python.exe` in place of `python` below.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-speech.txt
python -m reelkosha.models
python -m reelkosha.clip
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

To enable image inspection and chat together on macOS or Linux, run the following with Ollama open.

```bash
ollama pull qwen2.5vl:3b
REELKOSHA_LLM=ollama REELKOSHA_CHAT_MODEL=qwen2.5vl:3b REELKOSHA_VISION_MODEL=qwen2.5vl:3b python run.py
```

**GGUF** uses llama-cpp-python in the same process. This is the generation path used to record the demo. A C/C++ build toolchain may be needed to install the package. The pinned quantized Qwen 2.5 1.5B model is about 1.1 GB.

```bash
python -m pip install -r requirements-local-llm.txt
python -m reelkosha.models --llm
REELKOSHA_LLM=gguf python run.py
```

The text generator receives the question, prior topic for a follow-up, and selected text excerpts. It never determines video timestamps. The server maps source numbers to stored cues. It rejects malformed citations, unsupported numbers or identifiers, and claims with insufficient word overlap. It can add a transcript excerpt for a missed step. These checks do not prove factual accuracy. If generation fails, the app displays source excerpts. If no supporting passages are found, the app says so.

## PostgreSQL and Docker Compose

The supplied Compose file enables CLIP and text generation. For vision generation, change the prepare service model and the chat model to `qwen2.5vl:3b` and set `REELKOSHA_VISION_MODEL` to that same tag in the app environment. The Compose configuration runs PostgreSQL with pgvector, Ollama and FastAPI with the compiled React interface. A one-time preparation service pulls the chat model. The initial build and model downloads can take several minutes. Use Docker Desktop with Linux containers or Docker Engine with the Compose plugin.

```bash
docker compose up --build
```

Open [127.0.0.1:8741](http://127.0.0.1:8741) after the app starts. Run `docker compose down` to stop. Named volumes keep media, model caches and the database. The default Compose deployment starts a separate collection. Local SQLite data is not copied automatically. Database credentials in the Compose file are for an isolated local development stack. Only the app is mapped to the host loopback address.

To run directly against an existing PostgreSQL server, use a **dedicated empty database** with the vector extension available. Set `REELKOSHA_DATABASE_URL` to the connection string in the shell before starting the app. The schema in `reelkosha/schema.sql` creates the extension and tables. If your account cannot enable extensions, have the database owner enable `vector` first. The app uses native PostgreSQL full-text search and exact cosine distance through pgvector. The SQLite version uses FTS5 and a local NumPy vector scan. Both paths run the same reranker.

## Import V1 or V2 data

V3 includes all the starter videos. This optional step copies your earlier SQLite uploads to a fresh V3 data folder.

Stop both servers. In a new V3 folder, install dependencies and prepare search models as shown above. Run the import before the first launch, with no existing destination directory. The script reads a snapshot of the original database, copies media and retains cue IDs. Leave the original folder intact. On first launch, frames are prepared in the background. Browser bookmarks depend on the same browser origin.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-speech.txt
.\.venv\Scripts\python.exe -m reelkosha.models
.\.venv\Scripts\python.exe -m reelkosha.clip
.\.venv\Scripts\python.exe tools\import_v1.py "C:\Projects\ReelKosha-V2\ReelKosha\data"
```

For PostgreSQL, set the database URL before import and use that same value when launching. The importer expects a fresh database. To use another folder, set `REELKOSHA_DATA` before importing and keep it set at launch. Keep separate media directories for independent stores.

## Index your lectures

Use **Upload video** to add an H.264 MP4 with AAC audio or a compatible WebM. Limits are 1 GiB, two hours and 4K per upload. Videos are copied, with no transcoding. A single background worker processes jobs sequentially. Follow progress in **Library**. A failed upload can be removed and added again.

| Evidence | Setup and precision |
| --- | --- |
| Visual scenes | Available for silent or narrated uploads. CLIP enables natural language image search. |
| SRT or WebVTT captions | Select a UTF-8 file up to 5 MiB. Search uses its supplied time boundaries. |
| Speech | faster-whisper runs on CPU. Its default English model downloads at first use. Names, code and timings can be inaccurate. |
| Screen text | Install Tesseract with English language data on PATH, then restart. The app reads sampled keyframes and scans every three seconds. Sampling may miss small text or short events. Use it alone or alongside speech or captions. |

To exercise indexing with the packaged videos, upload `samples/pandas.mp4` with `samples/pandas.vtt` under a different title. Filter Ask to the new title, then repeat with automatic transcription.

## How transcript retrieval works

1. PyAV decodes the recording. Each caption, speech segment or screen observation retains its source and start and end times.
2. A window combines each focal cue with nearby cues and overlapping screen or speech evidence. The original start time remains the playback target.
3. ONNX Runtime runs the Sentence Transformers all-MiniLM-L6-v2 encoder with masked mean pooling. It blends each normalized 384-dimensional cue embedding with the surrounding window embedding. Cached vectors are reused on restart.
4. The backend takes up to 40 lexical and 32 semantic candidates. It combines the lists using reciprocal rank fusion, then reranks up to 24 passages using the MS MARCO MiniLM cross-encoder, lexical overlap, similarity and cues for errors, fixes and reruns.
5. Ask selects a short evidence set, retrieves neighboring steps where relevant and can compare up to three recordings. Users can jump directly to the original video and inspect the source. Follow-ups use a short-lived topic and anchor, so long or ambiguous conversations can lose context.

This is a single-user local application with one app process per data directory. It has no user accounts, durable queue or distributed processing. Videos stay on the host by default. Local query text may appear in access logs. If you configure a remote Ollama URL, the service will receive the selected excerpts, question and, for visual requests, screenshots. Configure only a trusted endpoint. Copied playback links require the same running server and data.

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

| Endpoint | Purpose |
|---|---|
| `GET /api/scenes?q=bar%20chart&video=charts` | Ranked scenes, or chronological chapters within a video if q is empty. Supply offset and limit for pagination. |
| `GET /api/videos/charts/frames/2` | The third keyframe, in JPEG format. Frame ordinals start at zero. |
| `POST /api/inspect` | Send JSON such as `{"video":"pandas","frame":3,"compare":true,"question":"What changed?"}`. Without a vision provider the server returns evidence alone. |
| `POST /api/ask` | Add `"visual":true` to search frames, false for text, or omit the field for automatic routing. |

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
python tools/evaluate_scenes.py
```

The two evaluation commands require their cached models. The optional `python tools/browser_smoke.py` test needs Playwright with an H.264-capable Chromium browser. Set `REELKOSHA_TEST_CHROME` to its executable path if needed. It launches an isolated server, checks playback and comparisons, uploads the silent video and removes that temporary upload.

The visual evaluation decodes the synthetic silent lesson without OCR or captions. It detected five starts at 0, 6, 12, 18 and 24 seconds. On ten development queries, raw image similarity found five correct first results. The combined visual ranking found nine. “Columns of different heights” selected the scatter plot at 18 seconds instead of the bars at 12 seconds. See `evaluation/scenes.json` for every result. This tiny development clip does not measure general accuracy on real lectures.

The optional vision adapter has request-format, image ordering and failure tests with simulated replies. End-to-end generation with a running vision model and the Windows launchers still need testing on their target systems.

Optional integration tests use `RK_TEST_OCR=1`, `RK_TEST_SPEECH=1`, `RK_TEST_LLM=1`, and `TEST_DATABASE_URL` pointing to a new empty test database. The PostgreSQL test writes test data. The LLM test needs the GGUF dependencies and cached Qwen model. The UI tests exercise React in JSDOM with simulated video controls. They check timestamps and API calls without rendering CSS or decoding media.

Measured first-result matches are shown below. A match requires the expected video, a start time within half a second and the expected stage label. Unanswerable questions count separately.

| Synthetic set | Keyword | Hybrid | Hybrid correctly returned no result |
| --- | ---: | ---: | ---: |
| Three development videos | 14/19 | 19/19 | 5/5 |
| Four additional caption sets | 6/9 | 7/9 | 3/3 |

The three video examples informed the ranking rules. These are small regression checks. The separate caption check missed two exact timestamps involving chronological validation and sales error metrics. Both selected the right lecture. See `evaluation/samples.json` for missed queries and reciprocal rank. Generated answer quality requires separate evaluation. Performance on long, real course recordings remains unmeasured.

The seven original offline examples are stored in `samples/answers.json`. Recreate them with `python tools/export_examples.py` after setting up the local GGUF model. Then run `python tools/create_demo.py`. The three frame-only questions live in `samples/visual-answers.json`. Regenerate them with `python tools/visual_examples.py` with CLIP available and vision generation disabled. Regenerate the silent video using `tools/make_charts.py` with Matplotlib and FFmpeg and rebuild sample frames with `tools/index_samples.py` using CLIP and Tesseract. The recording generator requires separate development dependencies listed in `tools/make_samples.py`.
