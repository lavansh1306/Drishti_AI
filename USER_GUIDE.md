# DRISHTI AI — Complete User & Pipeline Guide

**DRISHTI AI** (*Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI*) is an end-to-end multimodal video analysis platform consisting of a **FastAPI AI backend** (port `8000`), a **Next.js 16 web dashboard** (port `3000`), and a **unified CLI** ([main.py](main.py)).

This guide walks you through everything from installation and deployment to running each stage of the pipeline, understanding every internal step, inspecting outputs, and capturing screenshots.

---

## Table of Contents

1. [System Architecture](#1-system-architecture)
2. [Prerequisites & Hardware Support](#2-prerequisites--hardware-support)
3. [Installation Guide](#3-installation-guide)
   - [Method A: Docker Compose (Recommended — Any OS)](#method-a-docker-compose-recommended--any-os)
   - [Method B: Local Native Installation](#method-b-local-native-installation)
   - [Model Weights & Offline Preparation](#model-weights--offline-preparation)
4. [Starting & Stopping the Application](#4-starting--stopping-the-application)
5. [Step-by-Step Web UI & Pipeline Walkthrough](#5-step-by-step-web-ui--pipeline-walkthrough)
   - [Step 1: File Upload, Quality Gate & Run Configuration (`/quality`)](#step-1-file-upload-quality-gate--run-configuration-quality)
   - [Step 2 (Conditional): Enhancement & Restoration (`/enhancement`)](#step-2-conditional-enhancement--restoration-enhancement)
   - [Step 3: Salient Keyframe Summarization (`/storyboard`)](#step-3-salient-keyframe-summarization-storyboard)
   - [Step 4: Visual & Audio Scene Description (`/scene`)](#step-4-visual--audio-scene-description-scene)
   - [Step 5: Multimodal Anomaly Detection & Triage (`/anomaly`)](#step-5-multimodal-anomaly-detection--triage-anomaly)
6. [Deep Dive: What Happens Inside Each Pipeline Stage](#6-deep-dive-what-happens-inside-each-pipeline-stage)
7. [Running the Pipeline via CLI](#7-running-the-pipeline-via-cli)
8. [Output Directory & Artifact Reference](#8-output-directory--artifact-reference)
9. [Running Empirical Evaluations (`evaluation.py`)](#9-running-empirical-evaluations-evaluationpy)
10. [Troubleshooting & Day-to-Day Operations](#10-troubleshooting--day-to-day-operations)

---

## 1. System Architecture

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                    Next.js 16 Frontend (Port 3000)                      │
│   /quality  ──▶  /enhancement  ──▶  /storyboard  ──▶  /scene  ──▶ /anomaly
│        (Rewrites /api/* internally to FastAPI Backend :8000)            │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ REST + SSE Log Stream
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                FastAPI Backend (dashboard.py, Port 8000)                │
│                Spawns & streams main.py pipeline jobs                   │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
        ┌────────────────────────────┼────────────────────────────┐
        ▼                            ▼                            ▼
┌───────────────┐          ┌──────────────────┐         ┌──────────────────┐
│    Stage 1    │ ───────▶ │     Stage 2      │ ──────▶ │     Stage 3      │
│ Preprocessing │          │ Scene Description│         │  VLM Reasoning   │
│  & QA Gate    │          │  YOLOv8 + Audio  │         │  & Tracking      │
└───────────────┘          └──────────────────┘         └────────┬─────────┘
                                                                 │
                                                                 ▼
                                                        ┌──────────────────┐
                                                        │     Stage 4      │
                                                        │ Anomaly Fusion & │
                                                        │     Triage       │
                                                        └──────────────────┘
```

---

## 2. Prerequisites & Hardware Support

| Requirement | Docker Setup (Method A) | Local Native Setup (Method B) |
| :--- | :--- | :--- |
| **Operating System** | Linux, macOS (Intel / Apple Silicon), Windows 10/11 | Linux, macOS, Windows |
| **Container Runtime** | Docker Engine + Docker Compose v2 (or Docker Desktop) | Not required |
| **Python** | Bundled inside container (`3.12`) | Python `>= 3.12` + `uv` (recommended) |
| **FFmpeg** | Bundled inside container (`ffmpeg` + `ffprobe`) | `ffmpeg` & `ffprobe` on system `PATH` (with `libx264` & `aac`) |
| **Node.js** | Bundled inside container (`Node 22`) | Node.js `>= 20.9.0` & `npm` |
| **GPU** | **Optional** — runs on CPU by default; NVIDIA GPU supported via `docker-compose.gpu.yml` | **Optional** — uses CUDA (NVIDIA), MPS (Apple Silicon), or CPU automatically |

---

## 3. Installation Guide

### Method A: Docker Compose (Recommended — Any OS)

1. **Clone or copy the project directory** and navigate into it:
   ```bash
   cd video-analysis
   ```

2. **(Optional) Configure environment variables:**
   Copy `.env.example` to `.env` if you plan to use the early-stage Gemini comparison mode or customize ports.
   ```bash
   cp .env.example .env
   ```
   Edit `.env` if needed:
   ```env
   GEMINI_API_KEY=your_key_here
   # BACKEND_PORT=8000
   # FRONTEND_PORT=3000
   ```
   > **Note:** If you only use the primary offline Local VLM (`SmolVLM-500M-Instruct`), you can skip creating `.env`.

3. **Build and launch the containers:**
   * **CPU Mode (works on Linux, macOS, and Windows):**
     ```bash
     docker compose -f docker-compose.yml up --build -d
     ```
   * **NVIDIA GPU Mode (Linux / WSL2 with NVIDIA Container Toolkit installed):**
     ```bash
     docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d
     ```

4. **Verify both services are healthy:**
   ```bash
   docker compose -f docker-compose.yml ps
   ```
   Both `drishti-backend` (port `8000`) and `drishti-frontend` (port `3000`) should report status `Up (healthy)`.

---

### Method B: Local Native Installation

1. **Install system prerequisites:**
   * **Ubuntu / Debian:**
     ```bash
     sudo apt-get update && sudo apt-get install -y ffmpeg python3.12 nodejs npm
     ```
   * **macOS (Homebrew):**
     ```bash
     brew install ffmpeg python@3.12 node uv
     ```
   * **Windows:** Install Python 3.12+, Node.js 20.9+, `uv`, and FFmpeg (added to `PATH`).

2. **Install Python dependencies:**
   ```bash
   uv sync
   ```
   *(Or with pip: `python -m venv .venv && source .venv/bin/activate && pip install -e .`)*

3. **Install Frontend dependencies:**
   ```bash
   cd frontend
   npm install
   cd ..
   ```

4. **(Optional) Configure `.env`:**
   ```bash
   cp .env.example .env
   ```

---

### Model Weights & Offline Preparation

* **Bundled in repository:** `yolov8n.pt` is already present in the project root and baked into the Docker backend image.
* **Downloaded on first run (cached in `./models` and `./.cache`):**
  * **Stage 3 Local VLM:** `HuggingFaceTB/SmolVLM-500M-Instruct` is downloaded once into `models/SmolVLM-500M-Instruct/` and loaded with `local_files_only=True` on subsequent runs.
  * **Stage 2 ASR:** `faster-whisper` (`base` model) is cached under `.cache/huggingface/`.
* **For air-gapped / offline deployment:** Run the pipeline once on an internet-connected machine (or copy `models/` and `.cache/` to the target system before starting Docker).

---

## 4. Starting & Stopping the Application

### Using Docker
* **Start:** `docker compose -f docker-compose.yml up -d`
* **Stop (preserves all outputs & cached weights):** `docker compose -f docker-compose.yml down`
* **Rebuild after editing source code:** `docker compose -f docker-compose.yml up --build -d`
* **View logs:** `docker compose -f docker-compose.yml logs -f`

### Using Local Native Setup
* **Linux / macOS (single script):**
  ```bash
  ./start.sh
  ```
* **Windows / Manual (two terminals):**
  ```bash
  # Terminal 1 — FastAPI Backend
  uv run python dashboard.py --host 0.0.0.0 --port 8000

  # Terminal 2 — Next.js Frontend
  cd frontend && npm run dev -- -p 3000
  ```

### Access URLs
* **Web Dashboard UI:** `http://localhost:3000`
* **Backend REST API:** `http://localhost:8000`
* **Interactive Swagger API Docs:** `http://localhost:8000/docs`

---

## 5. Step-by-Step Web UI & Pipeline Walkthrough

Opening `http://localhost:3000` automatically redirects to `/quality`. The top header bar displays the live workflow stepper (`File Upload` → `[Enhancement]` → `Summarization` → `Scene` → `Anomaly`) and a quick media selector dropdown.

---

### Step 1: File Upload, Quality Gate & Run Configuration (`/quality`)

1. **Select or Upload a Video:**
   * Choose an existing video from the media library cards (`test_data/` or `uploads/`), **or** drag-and-drop a video (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`) into the upload dropzone (`POST /api/upload`).
   * The backend immediately runs a fast quality assessment (`GET /api/quality-check/{video_stem}`).

2. **Inspect Video & Audio Quality Cards:**
   * View the **Visual QA Score** (8 checks: Sharpness, Contrast, Exposure/Brightness, Noise, Shadow Clipping, Highlight Clipping, Blockiness, Stability) and **Audio QA Score** (9 checks: Stream Presence, SNR, RMS Level, Clipping, DC Offset, 50/60 Hz Hum, Headroom, Bandwidth, Loudness).
   * Check the **Automated Preprocessing Recommendation** (e.g., if background music is detected, audio filtering is skipped automatically to avoid distortion; if noisy spoken dialogue is detected, notch + speech denoising is recommended).
   * Click **Detailed QA Results** to open the diagnostic modal (`QADetailsModal`) with all 17 inspection vectors and JSON export.

> **Step 1: File Upload & Quality Gate**
>
> ![Step 1 File Upload and Quality Gate](assets/screenshots/01_quality_upload_qa.png)
> *Capture instructions: Navigate to `http://localhost:3000/quality` with a video selected, showing the media library/upload dropzone, Visual QA and Audio QA score cards, and recommendation banner.*

> **Detailed QA Modal**
>
> ![Detailed QA Metrics Modal](assets/screenshots/02_qa_details_modal.png)
> *Capture instructions: Click "Detailed QA Results" on `/quality` to show the 8 visual checks and 9 audio checks breakdown.*

3. **Launch the Pipeline (`PipelineModal`):**
   * Click **Run Pipeline** to open `PipelineModal`.
   * Check the stages to execute (**Stage 1** through **Stage 4**).
   * Choose the **Vision Reasoning Engine**:
     * `Local VLM (SmolVLM-500M)` — Primary offline engine (no API key required).
     * `Google Gemini API` — *Early-stage comparison/benchmarking only* (requires `GEMINI_API_KEY`).
     * `Both` — Runs both models to compare outputs side-by-side.
   * Click **Start pipeline** and monitor real-time execution in the color-coded **SSE Log Terminal** (`/api/stream/{job_id}`).


---

### Step 2 (Conditional): Enhancement & Restoration (`/enhancement`)

*This step appears in the header stepper automatically whenever Stage 1 applies video or audio enhancement (`video_enhanced_path` or `audio_enhanced_path` was generated).*

1. **Interactive Visual A/B Comparison:**
   * Switch between **Curtain (Split Slider)** and **Side-by-Side** modes to compare the raw input video against the restored/enhanced output (`*_enhanced.mp4`).
2. **Audio Track Toggle:**
   * Toggle playback between **Raw Audio** and **Enhanced Audio** (`*_enhanced.wav`) with drift synchronization under 50 ms.

> **Step 2: Preprocessing Enhancement**
>
> ![Raw vs Enhanced Comparison](assets/screenshots/03_enhancement_compare.png)
> *Capture instructions: Open `/enhancement` on a video where preprocessing ran (e.g. after running with `--preprocess-mode both`), showing the Raw vs. Enhanced split/curtain comparison player and enhancement badges.*

---

### Step 3: Salient Keyframe Summarization (`/storyboard`)

1. Navigate to **Summarization** (`/storyboard`).
2. Inspect the telemetry strip (**Analyzed Frames**, **Salient Keyframes**, **Scene Cuts**, **Peak Motion**).
3. Browse extracted salient keyframes tagged by trigger (`Initial Frame`, `Peak Motion`, `Scene Cut`, `High Clarity`, `Person Detected`, `Vehicle Detected`, `High Density`).

> **Step 3: Keyframe Summarization**
>
> ![Keyframe Summarization Storyboard](assets/screenshots/04_storyboard_keyframes.png)
> *Capture instructions: Open `/storyboard` after Stage 1 completes, showing the telemetry cards and salient keyframe grid with tags and timestamps.*

---

### Step 4: Visual & Audio Scene Description (`/scene`)

The `/scene` page combines **Stage 2** perception and **Stage 3** VLM intelligence:

1. **Visual Detection & A/B Comparison (`VisualScenePanel`):**
   * Watch the YOLOv8 annotated video (`*_yolo_detections.mp4`), inspect per-class object counts (`person`, `car`, `truck`, etc.), and view the Stage 2 scene classification narrative.
2. **Audio Scene, Spectrogram & Speech Transcription:**
   * Inspect the interactive **WaveSurfer.js** waveform (Raw vs. Enhanced audio), the backend **STFT Frequency-Time Spectrogram** (`*_spectrogram.png`), acoustic scene classification, and timestamped **`faster-whisper` ASR dialogue segments** (click timestamps to seek).
3. **VLM Narrative Center (`NarrativeSection`):**
   * Switch between **Local VLM (`SmolVLM-500M`)** and **Gemini API** (if run in `both` comparison mode).
   * Browse tabs: **Sequence Timeline** (chronological click-to-seek observation cards synced with video playback), **Executive Summary**, **Contextual Reasoning** (4 dimensions), and **Full VLM Report**.

> **Step 4: Scene Description Video & YOLO Analytics**
>
> ![Scene Description YOLO Analytics](assets/screenshots/05_scene_yolo_video.png)
> *Capture instructions: Open `/scene`, showing the YOLOv8 annotated video player, object count metrics, and scene classification.*

> *Capture instructions: Scroll to the Audio Scene panel on `/scene`, showing WaveSurfer waveform, STFT spectrogram PNG, and Whisper ASR transcript.*


---

### Step 5: Multimodal Anomaly Detection & Triage (`/anomaly`)

1. **Anomaly Timeline & Incident Triage Queue (`IncidentTriageQueue`):**
   * Filter detected anomalies by severity (`All`, `Critical`, `Warning`, `Medium`, `Low / Info`).
   * Inspect each card's confidence, time window, keyframe screenshot, and **3-Tier XAI Trace** (Tier 1 Sensor Baseline → Tier 2 Scene Grounding → Tier 3 VLM Reasoning).
   * Click **Acknowledge** or **False Positive** to log operator review (`POST /api/incident/triage`).
2. **Dispatch Response (`DispatchModal`):**
   * Click **Dispatch** on an incident card to assign a response unit (`Security Operations Center (SOC)`, `Emergency Medical Services (EMS)`, `Law Enforcement / Patrol`, `Traffic & Incident Response`, or `Facility Security Officer`), set priority (`Routine`, `Urgent`, `Immediate`), and save notes.
3. **Forensic Audit Report (`ForensicReport`):**
   * Read the unified Markdown report (`anomaly_detection_report.md` + Stage 3 VLM narrative), copy to clipboard, or download as `.md`.

> **Step 5: Anomaly Detection**
>
> ![Anomaly Triage Queue](assets/screenshots/06_anomaly_triage.png)
> *Capture instructions: Open `/anomaly`, showing the severity filter, flagged anomaly cards with keyframe thumbnails, and XAI explainability details.*

---

## 6. Deep Dive: What Happens Inside Each Pipeline Stage

### Stage 1 — Adaptive Preprocessing & Quality Gate (`src/1_preprocessing/`)
1. **Media Probing (`utils.py`):** Uses `ffmpeg.probe` to extract resolution, FPS, codecs, duration, and audio stream presence.
2. **Quality Evaluation (`quality_evaluator.py`):** Computes 8 visual metrics (OpenCV Laplacian sharpness, contrast, luminance, noise delta, clipping, 8x8 DCT blockiness, stability) and 9 acoustic metrics (SNR, RMS, clipping, DC offset, 50/60 Hz hum, crest/headroom, spectral bandwidth, loudness). Determines `recommended_mode` (`both`, `video`, `audio`, or `skip`).
3. **Stream Separation (`audio_extractor.py`, `video_extractor.py`):** Extracts audio (`wav`/`mp3`/`aac`/`flac`), sampled image frames (`frame_%05d.jpg` at `--fps`), and normalized MP4 video.
4. **Video Enhancement (`video_pipeline.py`):** Applies Zero-DCE neural tone mapping (`ZeroDCENet` + CLAHE fallback), 8x8 macroblock deblocking, Farneback motion-compensated temporal denoising, Wiener motion deblurring, multi-frame phase-correlation VSR, and affine vibration stabilization.
5. **Audio Enhancement (`audio_pipeline.py`):** Applies DC-offset removal, 85 Hz high-pass filter, 50/60 Hz harmonic notch filters, complex-domain STFT ratio-mask denoising, WPE dereverberation, harmonic bandwidth extension (BWE), and EBU R128 loudness normalization (`-23 LUFS`).
6. **Salient Keyframes (`keyframe_extractor.py`):** Scores frames by Laplacian clarity, motion delta, HSV histogram cuts, and detections to curate storyboard keyframes.

### Stage 2 — Scene Description (`src/2_scene_description/`)
1. **Visual Perception (`yolo_analyzer.py`, `feature_extractor.py`):** Runs YOLOv8 (`yolov8n.pt`) across sampled frames, computes bounding box aspect ratios (`AR = h / w`, flagging `AR < 0.75` as prone/fallen candidates), evaluates person-vehicle proximity (`< 140 px` or overlap), generates scene context summaries, and transcodes an H.264 detection video (`*_yolo_detections.mp4`) plus text breakdown (`yolo_detection_results.txt`).
2. **Acoustic Scene & ASR (`audio_scene_analyzer.py`, `whisper_transcriber.py`):** Generates a 22.05 kHz downsampled STFT spectrogram PNG (`*_spectrogram.png`), classifies acoustic environments, flags RMS energy transients (`>= 2.5x` mean energy for `>= 150 ms`), and transcribes speech via `faster-whisper` (`int8` on CPU/CUDA with Silero VAD).

### Stage 3 — VLM Forensic Reasoning & Tracking (`src/3_vision_reasoning/`)
1. **Multi-Object Tracking (`tracker.py`):** Associates persistent track IDs (`person_1`, `car_2`, etc.), computing first/last seen timestamps, duration, pixel displacement, and directional movement summaries.
2. **VLM Inference (`vision_engine.py`):**
   * **Local (`local` / `smolvlm`):** Loads `HuggingFaceTB/SmolVLM-500M-Instruct` from `models/` (on CUDA `bf16`/`fp16`, Apple Silicon `mps`, or CPU `fp32`), analyzes sampled keyframes, and synthesizes executive summary, flagged incidents, and 4D contextual reasoning.
   * **Gemini (`gemini` — Early-Stage Comparison Only):** Uploads sampled keyframes + tracking telemetry to Google Gemini via `google-genai` for early-stage benchmark comparison.
3. **Evidence Extraction & Reporting (`pipeline.py`):** Saves severity-bannered keyframe screenshots (`incidents_local_vlm/` or `incidents_gemini/`), `stage3_metadata_<provider>.json`, and `vision_reasoning_report_<provider>.md`.

### Stage 4 — Multimodal Anomaly Detection & Triage (`src/4_anomaly_detection/`)
1. **Multimodal Fusion (`detector.py`):** Combines normalized motion variance, brightness deltas, acoustic RMS energy, and Stage 2/3 flags across a sliding temporal window, requiring `--min-consecutive-frames` (default `2`) above `--anomaly-threshold` (default `0.55`). Merges non-motion Stage 3 VLM incidents and attaches 3-tier XAI traces.
2. **Report Export (`pipeline.py`):** Persists `stage4_metadata.json` and `anomaly_detection_report.md`.

---

## 7. Running the Pipeline via CLI

### Local (`uv run python main.py ...`) vs. Docker (`docker compose -f docker-compose.yml exec backend python main.py ...`)

```bash
# 1. Run full pipeline (Stages 1–4) with Local SmolVLM (default)
uv run python main.py --stage all --input test_data/Theft1.mp4 --vlm-provider local

# 2. Run on a whole directory of videos with custom sensitivity and FPS
uv run python main.py --stage all --input test_data --fps 2.0 --anomaly-threshold 0.50 --overwrite

# 3. Run individual stages
uv run python main.py --stage 1 --input test_data/Theft1.mp4 --preprocess-mode both
uv run python main.py --stage 2 --input output/Theft1/stage1_metadata.json --yolo-conf 0.30
uv run python main.py --stage 3 --input output/Theft1/stage1_metadata.json --vlm-provider local
uv run python main.py --stage 4 --input output/Theft1/stage3_metadata.json

# 4. Early-stage VLM comparison (Gemini vs. Local SmolVLM)
uv run python main.py --stage 3 --input output/Theft1/stage1_metadata.json --vlm-provider both

# 5. Generate a synthetic test video with audio tone
uv run python main.py --generate-sample --stage 1
```

*(If running inside Docker when the stack is down, use `docker compose -f docker-compose.yml run --rm backend python main.py ...`.)*

---

## 8. Output Directory & Artifact Reference

Each processed video writes all artifacts into `output/<video_stem>/`:

```text
output/<video_stem>/
├── audio/
│   ├── <video_stem>.wav                  # Extracted raw audio
│   ├── <video_stem>_enhanced.wav         # Enhanced audio (if audio enhancement ran)
│   └── <video_stem>_spectrogram.png      # STFT frequency-time spectrogram
├── video/
│   ├── frames/                           # Sampled raw frames (frame_00001.jpg, ...)
│   ├── frames_enhanced/                  # Enhanced frames (if video enhancement ran)
│   ├── frames_yolo/                      # Annotated YOLO frames
│   ├── <video_stem>_normalized.mp4       # Normalized video stream
│   ├── <video_stem>_enhanced.mp4         # Enhanced video stream (if applied)
│   └── <video_stem>_yolo_detections.mp4  # H.264 YOLO detection video
├── incidents_local_vlm/                  # Keyframe incident screenshots (Local SmolVLM)
├── incidents_gemini/                     # Keyframe screenshots (Early-stage Gemini comparison)
├── stage1_metadata.json                  # QA metrics, extraction & enhancement telemetry
├── stage2_metadata.json                  # YOLO counts, scene analysis, audio & Whisper ASR
├── stage3_metadata.json                  # Active Stage 3 metadata (+ _local_vlm / _gemini)
├── stage4_metadata.json                  # Fused anomaly events & XAI traces
├── triage_state.json                     # Saved operator Acknowledge / Dispatch / FP decisions
├── yolo_detection_results.txt            # Frame-by-frame Stage 2 YOLO text report
├── vision_reasoning_report.md            # Stage 3 Markdown report (+ _local_vlm / _gemini)
└── anomaly_detection_report.md           # Stage 4 Markdown forensic anomaly audit report
```

---

## 9. Running Empirical Evaluations (`evaluation.py`)

`evaluation.py` computes Temporal IoU (`tIoU`), `mAP@tIoU`, Precision/Recall/F1, AUC-ROC, PR-AUC, FAR/hr, and VLM grounding accuracy across processed outputs in `output/`:

```bash
# Local
uv run python evaluation.py

# Inside Docker
docker compose -f docker-compose.yml exec backend python evaluation.py
```

Results are saved to `evaluation_results.json` and `evaluation_results.md`.

---

## 10. Troubleshooting & Day-to-Day Operations

* **Port `3000` or `8000` already in use:**
  * Stop existing processes/containers holding those ports (`sudo fuser -k 3000/tcp 8000/tcp` on Linux, or `Stop-Process` on Windows), **or** set `BACKEND_PORT=8001` and `FRONTEND_PORT=3001` in `.env`.
* **`docker compose` picks up another project's compose file:**
  * Always include `-f docker-compose.yml` (or run `unset COMPOSE_FILE` in your shell) if `COMPOSE_FILE` is globally exported.
* **Cached outputs not updating on re-run:**
  * By default, CLI stages reuse existing `stage*_metadata.json` files. Pass `--overwrite` (or enable overwrite in the UI) to regenerate outputs.
* **Slow local VLM / Stage 1 inference on CPU:**
  * Use `--fps 1.0` (or `0.5` for long videos), `--preprocess-mode auto` (skips enhancement when QA passes), or run with NVIDIA GPU (`docker-compose.gpu.yml`).
* **Linux file ownership on `./output` created by Docker:**
  * Run `sudo chown -R $USER:$USER output uploads .cache` if needed to edit/delete files as your host user.
