# DRISHTI AI: Next.js Frontend Studio

**DRISHTI AI** (Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI)

A modular, production-ready Next.js application (App Router, TypeScript, Tailwind CSS, Lucide Icons) migrated from the legacy vanilla HTML/JS frontend for the multimodal video intelligence pipeline.

---

## Architecture Overview

```
frontend/
├── src/
│   ├── app/                                # Next.js App Router Pages
│   │   ├── layout.tsx                      # Root shell layout with Sidebar & Header
│   │   ├── page.tsx                        # Unified 3-step pipeline dashboard
│   │   ├── quality/page.tsx                # Dedicated Quality Assessment & Preprocessing page
│   │   ├── scene/page.tsx                  # Dedicated Scene Description (Visual & Audio) page
│   │   ├── anomaly/page.tsx                # Dedicated Anomaly Detection & Triage page
│   │   ├── compare/page.tsx                # Dedicated Raw vs Enhanced A/B comparison page
│   │   └── globals.css                     # Custom styles, waveforms, A/B curtains & animations
│   │
│   ├── components/                         # Modular Reusable Components
│   │   ├── layout/
│   │   │   ├── Sidebar.tsx                 # Navigation, target video selector, step indicators
│   │   │   └── Header.tsx                  # Status bar, breadcrumb, pipeline trigger
│   │   ├── quality/
│   │   │   ├── VideoSourceTabs.tsx         # Video library grid & drag-and-drop file uploader
│   │   │   ├── QualityAssessmentSection.tsx# Sharpness, SNR, defect badges & decision banner
│   │   │   ├── PreprocessingStation.tsx    # Pipeline presets, output paths & applied filters
│   │   │   ├── AudacityWaveform.tsx        # Canvas acoustic peak & RMS waveform visualizer
│   │   │   ├── AudioSpectrogram.tsx        # STFT spectrogram display & inspection
│   │   │   └── KeyframeGallery.tsx         # Sampled keyframes gallery with modal zoom
│   │   ├── scene/
│   │   │   ├── SceneTabs.tsx               # Tab switcher for Visual vs Auditory context
│   │   │   ├── VisualScenePanel.tsx        # YOLOv8 bounding boxes, class labels & SmolVLM narrative
│   │   │   └── AudioScenePanel.tsx         # Whisper ASR transcription & acoustic sound events
│   │   ├── anomaly/
│   │   │   ├── MultimodalTimeline.tsx      # 3-track interactive timeline & anomaly KDE heatmap
│   │   │   ├── SurveillancePlayer.tsx      # Calibrated synchronized surveillance player
│   │   │   ├── IncidentTriageQueue.tsx     # Ranked incident cards, severity filter & actions
│   │   │   └── ForensicReport.tsx          # Markdown forensic report renderer
│   │   ├── comparison/
│   │   │   └── RawEnhancedComparison.tsx   # Split curtain slider & side-by-side player
│   │   └── modals/
│   │       ├── PipelineModal.tsx           # Multi-stage execution modal with SSE stream logs
│   │       ├── ImageModal.tsx              # High-resolution lightbox zoom modal
│   │       ├── DispatchModal.tsx           # Emergency patrol escalation modal
│   │       ├── FeedbackModal.tsx           # Active learning verification modal
│   │       └── ModalContainer.tsx          # Unified modal registry
│   │
│   ├── context/
│   │   └── VideoContext.tsx                # Global reactive state store & workflow coordinator
│   ├── lib/
│   │   └── api.ts                          # Strongly typed API client for FastAPI endpoints
│   └── types/
│       └── index.ts                        # TypeScript interfaces for stages, QA & anomalies
│
├── next.config.ts                          # Next.js config with API proxy rewrites to FastAPI (port 8000)
└── package.json
```

---

## Getting Started

### 1. Start the FastAPI Backend
In the project root directory:
```bash
python dashboard.py --port 8000
```

### 2. Start the Next.js Frontend
In the `frontend` directory:
```bash
cd frontend
npm run dev
```
Open [http://localhost:3000](http://localhost:3000) in your browser. All API requests (`/api/...`) are automatically proxied to the backend at `http://127.0.0.1:8000`.

### 3. Build for Production
```bash
npm run build
npm start
```
