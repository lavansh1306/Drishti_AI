"use client";

import React, { useRef, useState, useEffect, useCallback } from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Users,
  Car,
  Layers,
  Sparkles,
  Copy,
  Check,
  Download,
  Crosshair,
  Cpu,
  Video,
  Film,
  Tag,
} from "lucide-react";
import { Button } from "@/components/ui/button";

export function VisualScenePanel() {
  const {
    projectData,
    selectedVideoStem,
    spatialOverlay,
    toggleSpatialOverlay,
  } = useVideo();

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [copied, setCopied] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [streamMode, setStreamMode] = useState<"yolo" | "raw">("yolo");

  const stage2 = projectData?.stage2;
  const sem = stage2?.semantic_scene_analysis;
  const desc = stage2?.scene_description_summary;
  const frameObjs = stage2?.frame_object_analysis || [];

  const rawVideoUrl = selectedVideoStem ? api.getVideoStreamUrl(selectedVideoStem) : "";
  const yoloVideoUrl = selectedVideoStem ? api.getYoloVideoStreamUrl(selectedVideoStem) : "";
  const activeVideoSrc = streamMode === "yolo" ? yoloVideoUrl : rawVideoUrl;

  const objBreakdown = sem?.detected_object_breakdown_max || {};
  const uniqueLabels = Object.keys(objBreakdown).length > 0
    ? Object.keys(objBreakdown)
    : stage2?.object_summary?.unique_labels || [];

  const objSummary = {
    person_count: sem?.max_person_count ?? desc?.max_person_count ?? stage2?.object_summary?.person_count ?? 0,
    vehicle_count: sem?.max_vehicle_count ?? desc?.max_vehicle_count ?? stage2?.object_summary?.vehicle_count ?? 0,
    unique_labels: uniqueLabels,
    total_detections: desc?.peak_object_count ?? sem?.peak_object_count ?? stage2?.object_summary?.total_detections ?? 0,
  };

  const stage3Info =
    projectData?.stage3?.local_vlm ||
    projectData?.stage3?.latest ||
    projectData?.stage3?.gemini;

  const rawReportMarkdown =
    stage3Info?.report_markdown ||
    stage3Info?.markdown_report ||
    stage3Info?.summary ||
    (selectedVideoStem && stage2
      ? `### Stage 2 Visual Scene Telemetry & Semantic Extraction\n\n` +
        `**Target Media**: \`${selectedVideoStem}\`\n\n` +
        `- **Dominant Visual Scene**: ${desc?.dominant_visual_scene || sem?.dominant_scene_type || "Surveillance Video Stream"}\n` +
        `- **Dominant Acoustic Scene**: ${desc?.dominant_acoustic_scene || "Ambient Environment"}\n` +
        `- **Peak Objects in Single Frame**: ${desc?.peak_object_count ?? sem?.peak_object_count ?? 0}\n` +
        `- **Frames Evaluated**: ${desc?.num_frames_evaluated ?? frameObjs.length}\n\n` +
        `#### Synthesized Scene Narrative\n${desc?.synthesized_scene_narrative || "Multi-object spatial localization and behavioral tracking executed."}\n\n` +
        `#### Detected Class Distribution\n` +
        (Object.keys(objBreakdown).length > 0
          ? Object.entries(objBreakdown)
              .map(([cls, cnt]) => `- **${cls}**: max ${cnt} peak occurrence(s)`)
              .join("\n")
          : "- *No class distribution breakdown available.*") +
        `\n\n*Execute the full pipeline to run 4D SmolVLM-500M vision-language reasoning.*`
      : selectedVideoStem
      ? `### Surveillance Vision Reasoning\n\n**Target Media**: \`${selectedVideoStem}\`\n\n*No Stage 2/3 vision analysis generated yet for this file. Execute the pipeline from Step 1.*`
      : `Select a surveillance video in Step 1 to inspect scene descriptions.`);

  const reportMarkdown = React.useMemo(() => {
    if (!rawReportMarkdown || typeof rawReportMarkdown !== "string") return "";
    return rawReportMarkdown.replace(/file:\/\/.*?\/output\//g, `${process.env.NEXT_PUBLIC_API_URL || ""}/api/media/output/`);
  }, [rawReportMarkdown]);

  // Get color for bounding box classification
  const getClassColor = useCallback((clsName: string): string => {
    const l = (clsName || "").toLowerCase();
    if (l.includes("person") || l.includes("pedestrian")) return "#10b981"; // emerald for persons
    if (l.includes("truck") || l.includes("car") || l.includes("vehicle") || l.includes("bus")) return "#3b82f6"; // blue for vehicles
    if (l.includes("motorcycle") || l.includes("bicycle")) return "#f59e0b"; // amber for two-wheelers
    if (l.includes("backpack") || l.includes("handbag") || l.includes("suitcase")) return "#06b6d4"; // cyan for carried items
    if (l.includes("hazard") || l.includes("fall") || l.includes("danger") || l.includes("knife")) return "#ef4444"; // red for alerts/weapons
    return "#8b5cf6"; // purple
  }, []);

  // Find active frame detections based on currentTime
  const getActiveDetections = useCallback(() => {
    if (!frameObjs || frameObjs.length === 0 || !frameObjs[0]) return [];
    let closest = frameObjs[0];
    const t = currentTime;
    const initialTs = closest.timestamp_seconds ?? (closest.frame_index ? closest.frame_index / 25.0 : 0);
    let minDiff = Math.abs(t - initialTs);

    for (let i = 1; i < frameObjs.length; i++) {
      const cur = frameObjs[i];
      if (!cur) continue;
      const foTs = cur.timestamp_seconds ?? (cur.frame_index ? cur.frame_index / 25.0 : 0);
      const diff = Math.abs(t - foTs);
      if (diff < minDiff) {
        minDiff = diff;
        closest = cur;
      }
    }

    if (minDiff <= 3.5 && closest) {
      const semAnalysis = closest.semantic_scene_analysis || closest;
      return (semAnalysis.detections || []) as Array<{
        class?: string;
        label?: string;
        confidence: number;
        bbox: [number, number, number, number];
      }>;
    }
    return [];
  }, [frameObjs, currentTime]);

  // Draw spatial detection overlay
  const drawOverlay = useCallback(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas) return;

    const containerW = video.clientWidth;
    const containerH = video.clientHeight;
    if (!containerW || !containerH) return;

    canvas.width = containerW;
    canvas.height = containerH;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // If streamMode is 'yolo' with burnt-in boxes, or boxes are toggled off in raw mode, do not overlay canvas boxes
    if (!spatialOverlay.showBBoxes || streamMode === "yolo") return;

    // Calculate actual letterboxed video rect inside the object-contain element
    let renderW = containerW;
    let renderH = containerH;
    let offsetX = 0;
    let offsetY = 0;

    if (video.videoWidth && video.videoHeight) {
      const videoAspect = video.videoWidth / video.videoHeight;
      const containerAspect = containerW / containerH;
      if (videoAspect > containerAspect) {
        renderH = containerW / videoAspect;
        offsetY = (containerH - renderH) / 2;
      } else {
        renderW = containerH * videoAspect;
        offsetX = (containerW - renderW) / 2;
      }
    }

    const detections = getActiveDetections();
    const vw = video.videoWidth || projectData?.stage1?.source_video?.width || 1280;
    const vh = video.videoHeight || projectData?.stage1?.source_video?.height || 720;

    detections.forEach((det) => {
      if (!det.bbox || det.bbox.length < 4) return;
      const [x1, y1, x2, y2] = det.bbox;
      const isNorm = x1 <= 1.0 && y1 <= 1.0 && x2 <= 1.0 && y2 <= 1.0;
      const nx = isNorm ? x1 : x1 / vw;
      const ny = isNorm ? y1 : y1 / vh;
      const nw = isNorm ? x2 - x1 : (x2 - x1) / vw;
      const nh = isNorm ? y2 - y1 : (y2 - y1) / vh;

      const x = offsetX + nx * renderW;
      const y = offsetY + ny * renderH;
      const w = nw * renderW;
      const h = nh * renderH;

      const className = det.class || det.label || "object";
      const color = getClassColor(className);
      const conf = det.confidence ?? 0.85;

      // Draw bounding box
      ctx.strokeStyle = color;
      ctx.lineWidth = 2.5;
      ctx.strokeRect(x, y, w, h);

      // Draw label pill
      if (spatialOverlay.showLabels) {
        ctx.fillStyle = color;
        const text = `${className.toUpperCase()} ${(conf * 100).toFixed(0)}%`;
        ctx.font = "bold 11px monospace";
        const textWidth = ctx.measureText(text).width;
        ctx.fillRect(x, Math.max(0, y - 18), textWidth + 8, 18);

        ctx.fillStyle = "#ffffff";
        ctx.fillText(text, x + 4, Math.max(12, y - 5));
      }

      // Draw motion tracking vector
      if (spatialOverlay.showVectors) {
        ctx.strokeStyle = "#f59e0b";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(x + w / 2, y + h / 2);
        ctx.lineTo(x + w / 2 + 18, y + h / 2 - 10);
        ctx.stroke();

        ctx.fillStyle = "#f59e0b";
        ctx.beginPath();
        ctx.arc(x + w / 2 + 18, y + h / 2 - 10, 3, 0, Math.PI * 2);
        ctx.fill();
      }
    });
  }, [spatialOverlay, streamMode, getActiveDetections, getClassColor, projectData]);

  useEffect(() => {
    drawOverlay();
    window.addEventListener("resize", drawOverlay);
    return () => window.removeEventListener("resize", drawOverlay);
  }, [currentTime, drawOverlay]);

  const handleCopyMarkdown = () => {
    navigator.clipboard.writeText(reportMarkdown);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownloadJSON = () => {
    if (!projectData) return;
    const blob = new Blob([JSON.stringify(projectData, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${selectedVideoStem || "analysis"}_metadata.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const activeDets = getActiveDetections();

  return (
    <div className="space-y-6">
      {/* Video Player & Spatial Overlay */}
      <div className="card-white rounded-2xl p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
          <div>
            <h3 className="text-sm font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
              <span>Spatial Object Detection</span>
            </h3>
          </div>

          <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
            {/* Stream Selector Toggle */}
            <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl text-xs font-semibold border border-slate-200">
              <button
                type="button"
                onClick={() => setStreamMode("yolo")}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
                  streamMode === "yolo"
                    ? "bg-slate-800 text-white shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
                title="View video with model detections natively encoded"
              >
                <Film className="w-3.5 h-3.5" />
                <span>YOLO Detection Video</span>
              </button>
              <button
                type="button"
                onClick={() => setStreamMode("raw")}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
                  streamMode === "raw"
                    ? "bg-slate-800 text-white shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
                title="View original surveillance stream with real-time canvas bounding box overlay"
              >
                <Video className="w-3.5 h-3.5" />
                <span>Raw + Canvas Overlay</span>
              </button>
            </div>

            {/* Spatial Layer Toggles (Active for Raw mode) */}
            {streamMode === "raw" && (
              <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl text-xs font-semibold border border-slate-200">
                <button
                  type="button"
                  onClick={() => toggleSpatialOverlay("showBBoxes")}
                  className={`px-2.5 py-1.5 rounded-lg text-xs font-bold transition ${
                    spatialOverlay.showBBoxes
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-500 hover:text-slate-900"
                  }`}
                >
                  Boxes
                </button>
                <button
                  type="button"
                  onClick={() => toggleSpatialOverlay("showLabels")}
                  className={`px-2.5 py-1.5 rounded-lg text-xs font-bold transition ${
                    spatialOverlay.showLabels
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-500 hover:text-slate-900"
                  }`}
                >
                  Labels
                </button>
                <button
                  type="button"
                  onClick={() => toggleSpatialOverlay("showVectors")}
                  className={`px-2.5 py-1.5 rounded-lg text-xs font-bold transition ${
                    spatialOverlay.showVectors
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-500 hover:text-slate-900"
                  }`}
                >
                  Vectors
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Video Player Box */}
        <div className="relative rounded-2xl overflow-hidden bg-black aspect-video flex items-center justify-center shadow-md">
          {activeVideoSrc ? (
            <>
              <video
                key={activeVideoSrc}
                ref={videoRef}
                src={activeVideoSrc}
                controls
                onTimeUpdate={() => {
                  if (videoRef.current) setCurrentTime(videoRef.current.currentTime);
                }}
                className="w-full h-full object-contain"
              />
              <canvas
                ref={canvasRef}
                className="spatial-overlay-canvas absolute inset-0 w-full h-full pointer-events-none"
              />
              {/* Overlay pill indicator */}
              <div className="absolute top-3 left-3 bg-black/75 backdrop-blur-md px-2.5 py-1 rounded-lg border border-white/10 text-[11px] font-mono text-white flex items-center gap-2 pointer-events-none">
                <span className={`w-2 h-2 rounded-full ${streamMode === "yolo" ? "bg-emerald-400 animate-pulse" : "bg-blue-400"}`} />
                <span>
                  {streamMode === "yolo" ? "YOLO BBoxes Rendered In Stream" : "Canvas Real-Time Overlay"}
                </span>
                <span className="text-white/40">|</span>
                <span>t = {currentTime.toFixed(1)}s</span>
                {activeDets.length > 0 && (
                  <span className="text-emerald-300 font-bold">
                    ({activeDets.length} objects visible)
                  </span>
                )}
              </div>
            </>
          ) : (
            <div className="text-xs text-slate-400">Select video in Step 1 to load stream</div>
          )}
        </div>

        {/* Object Statistics Bar */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Pedestrians</span>
              <Users className="w-3.5 h-3.5 text-emerald-600" />
            </div>
            <div className="text-xl font-black font-mono text-slate-900 mt-1">
              {objSummary.person_count}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Vehicles</span>
              <Car className="w-3.5 h-3.5 text-blue-600" />
            </div>
            <div className="text-xl font-black font-mono text-slate-900 mt-1">
              {objSummary.vehicle_count}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Classes</span>
              <Layers className="w-3.5 h-3.5 text-purple-600" />
            </div>
            <div className="text-xl font-black font-mono text-slate-900 mt-1">
              {objSummary.unique_labels.length}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Detections</span>
              <Crosshair className="w-3.5 h-3.5 text-amber-600" />
            </div>
            <div className="text-xl font-black font-mono text-slate-900 mt-1">
              {objSummary.total_detections}
            </div>
          </div>
        </div>

        {/* Unique Labels Chip Bar */}
        {Object.keys(objBreakdown).length > 0 && (
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/70 flex flex-wrap items-center gap-2">
            <span className="text-xs font-bold text-slate-500 flex items-center gap-1.5 mr-1">
              <Tag className="w-3.5 h-3.5" />
              <span>Class Breakdown:</span>
            </span>
            {Object.entries(objBreakdown).map(([label, count]) => (
              <span
                key={label}
                className="px-2.5 py-1 rounded-lg text-xs font-mono font-bold bg-white border border-slate-200 text-slate-800 shadow-2xs flex items-center gap-1.5"
              >
                <span
                  className="w-2 h-2 rounded-full"
                  style={{ backgroundColor: getClassColor(label) }}
                />
                <span>{label}</span>
                <span className="text-slate-400 font-normal">({count})</span>
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Vision-Language Model Narrative Report */}
      <div className="card-white rounded-2xl p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-slate-600" />
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                Vision-Language Reasoning & Scene Narrative
              </h3>
            </div>
          </div>

          <div className="flex items-center gap-2 self-start sm:self-auto">
            <Button
              variant="outline"
              size="icon"
              onClick={handleCopyMarkdown}
              className="rounded-xl h-8 w-8"
              title="Copy Markdown Report"
            >
              {copied ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
            </Button>

            <Button
              variant="outline"
              size="icon"
              onClick={handleDownloadJSON}
              className="rounded-xl h-8 w-8"
              title="Download Metadata JSON"
            >
              <Download className="w-4 h-4" />
            </Button>
          </div>
        </div>

        {/* Markdown Narrative Rendering */}
        <div className="prose prose-sm max-w-none text-xs text-slate-700 bg-slate-50/80 p-5 rounded-xl border border-slate-200 leading-relaxed font-sans overflow-x-auto shadow-inner">
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              img: ({ src, alt, ...props }) => {
                if (!src || typeof src !== "string" || src.trim() === "") return null;
                let finalSrc: string = src;
                if (finalSrc.startsWith("file://")) {
                  const parts = finalSrc.split("/output/");
                  if (parts.length > 1) {
                    finalSrc = `${process.env.NEXT_PUBLIC_API_URL || ""}/api/media/output/${parts[1]}`;
                  }
                } else if (finalSrc.startsWith("/api/")) {
                  finalSrc = `${process.env.NEXT_PUBLIC_API_URL || ""}${finalSrc}`;
                }
                return (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={finalSrc}
                    alt={alt || "Report visualization"}
                    className="rounded-xl border border-slate-200 max-h-80 object-contain my-3 shadow-xs bg-black/5"
                    onError={(e) => {
                      (e.currentTarget as HTMLElement).style.display = "none";
                    }}
                    {...props}
                  />
                );
              },
            }}
          >
            {reportMarkdown}
          </ReactMarkdown>
        </div>
      </div>
    </div>
  );
}
