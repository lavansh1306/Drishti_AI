"use client";

import React, { useRef, useState, useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Play,
  Pause,
  ArrowRight,
  Copy,
  Check,
  Download,
  Image as ImageIcon,
  AlertTriangle,
  Brain,
  Compass,
  FileText,
  ShieldAlert,
  Layers,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

interface MappedIncident {
  id: string;
  title: string;
  severity: "Critical" | "High" | "Medium" | "Low";
  timestamp: string;
  seconds: number;
  end_seconds?: number;
  status: string;
  confidence: number;
  frame: string;
  segment: string;
  screenshot_url?: string;
  description?: string;
  anomaly_type?: string;
}

function formatTime(seconds: number): string {
  if (isNaN(seconds) || seconds < 0) return "00:00";
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export default function AnomalyPage() {
  const router = useRouter();
  const {
    selectedVideoStem,
    selectedVideo,
    projectData,
    qualityData,
    activeProvider,
    isEnhancementApplied,
    refreshProject,
    setWorkflowStep,
    openModal,
  } = useVideo();

  useEffect(() => {
    setWorkflowStep(isEnhancementApplied ? 5 : 4);
  }, [setWorkflowStep, isEnhancementApplied]);

  // Mode: "triage" or "report"
  const [activeMode, setActiveMode] = useState<"triage" | "report">("triage");

  // Check URL params for direct navigation to report mode (e.g. from Scene Narrative)
  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      if (params.get("mode") === "report" || params.get("tab") === "report" || window.location.hash === "#report") {
        setActiveMode("report");
      }
    }
  }, []);

  // Video player state
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [frameNumber, setFrameNumber] = useState(0);

  // Filter tab for triage queue
  const [severityFilter, setSeverityFilter] = useState<string>("all");

  // Selected incident
  const [selectedIncidentIndex, setSelectedIncidentIndex] = useState(0);

  // Decision tracking state
  const [triageDecisions, setTriageDecisions] = useState<Record<string, string>>({});
  const [copiedReport, setCopiedReport] = useState(false);

  // Video duration from real video metadata or stage analysis
  const duration = useMemo(() => {
    return (
      selectedVideo?.duration_sec ||
      projectData?.stage1?.source_video?.duration_seconds ||
      projectData?.stage2?.video_properties?.duration_seconds ||
      48.0
    );
  }, [selectedVideo, projectData]);

  // Extract REAL incidents from stage4, stage3, or unified anomalies
  const incidents: MappedIncident[] = useMemo(() => {
    const rawEvents: any[] =
      projectData?.stage4?.anomaly_events ||
      projectData?.stage4?.anomalies ||
      projectData?.unified_anomalies ||
      projectData?.stage3?.[activeProvider]?.incidents ||
      projectData?.stage3?.[activeProvider]?.metadata?.flagged_incidents ||
      projectData?.stage3?.latest?.incidents ||
      projectData?.stage3?.latest?.metadata?.flagged_incidents ||
      [];

    const fps = selectedVideo?.fps || 25;

    return rawEvents.map((ev: any, index: number): MappedIncident => {
      const id = String(ev.anomaly_id || ev.id || `inc-${index + 1}`);
      const title =
        ev.title ||
        ev.incident_title ||
        ev.anomaly_type?.replace(/_/g, " ") ||
        `Anomaly event #${index + 1}`;

      const rawSev = String(ev.severity || "medium").toLowerCase();
      let severity: "Critical" | "High" | "Medium" | "Low" = "Medium";
      if (rawSev.includes("crit")) severity = "Critical";
      else if (rawSev.includes("high") || rawSev.includes("warn")) severity = "High";
      else if (rawSev.includes("low") || rawSev.includes("info")) severity = "Low";
      else severity = "Medium";

      const seconds = Number(
        ev.start_time_seconds ??
          ev.timestamp_seconds ??
          (ev.start_frame ? ev.start_frame / fps : 0)
      );

      const end_seconds = ev.end_time_seconds ? Number(ev.end_time_seconds) : undefined;
      const confidence = Number(ev.confidence ?? ev.peak_score ?? ev.anomaly_score ?? 0.85);
      const frameNum = ev.start_frame ?? Math.round(seconds * fps);
      const frameStr = String(frameNum).padStart(4, "0");

      const segIdx = Math.min(
        64,
        Math.max(1, Math.floor((seconds / Math.max(1, duration)) * 64) + 1)
      );

      let screenshot_url: string | undefined = undefined;
      if (ev.screenshot_url) screenshot_url = api.getMediaUrl(ev.screenshot_url);
      else if (ev.screenshot_file) screenshot_url = api.getMediaUrl(ev.screenshot_file);
      else if (ev.snapshot_path) screenshot_url = api.getMediaUrl(ev.snapshot_path);

      return {
        id,
        title,
        severity,
        timestamp: formatTime(seconds),
        seconds,
        end_seconds,
        status: "new",
        confidence: Math.round(confidence * 100) / 100,
        frame: frameStr,
        segment: `${segIdx} of 64`,
        screenshot_url,
        description: ev.description,
        anomaly_type: ev.anomaly_type,
      };
    });
  }, [projectData, activeProvider, selectedVideo, duration]);

  // Sync with persistent triage log from backend
  useEffect(() => {
    if (projectData?.triage_log) {
      const initialMap: Record<string, string> = {};
      Object.entries(projectData.triage_log).forEach(([key, record]: [string, any]) => {
        const action = record.action || record.status;
        let displayAction = "Open";
        if (action === "acknowledge" || action === "acknowledged") displayAction = "Acknowledged";
        else if (action === "escalate" || action === "dispatched") displayAction = "Escalated";
        else if (action === "feedback" || action === "true_positive") displayAction = "True positive";
        else if (action === "false_positive") displayAction = "False positive";

        initialMap[key] = displayAction;
        if (record.incident_title) initialMap[record.incident_title] = displayAction;
      });
      setTriageDecisions(initialMap);
    }
  }, [projectData?.triage_log]);

  // Filter incidents by severity tab
  const filteredIncidents = useMemo(() => {
    if (severityFilter === "all") return incidents;
    return incidents.filter((inc) => inc.severity.toLowerCase() === severityFilter.toLowerCase());
  }, [incidents, severityFilter]);

  // Active incident selection
  const activeIncident = filteredIncidents[selectedIncidentIndex] || incidents[0] || null;

  // Real video stream source URL
  const videoSrc = selectedVideoStem ? api.getVideoStreamUrl(selectedVideoStem) : "";

  const seekTo = (sec: number) => {
    if (videoRef.current) {
      videoRef.current.currentTime = sec;
      setCurrentTime(sec);
      const fps = selectedVideo?.fps || 25;
      setFrameNumber(Math.floor(sec * fps));
    }
  };

  const stepFrame = (forward = true) => {
    if (!videoRef.current) return;
    const fps = selectedVideo?.fps || 25;
    const delta = forward ? 1 / fps : -1 / fps;
    seekTo(Math.max(0, Math.min(duration, currentTime + delta)));
  };

  const handlePlayPause = () => {
    if (!videoRef.current) return;
    if (isPlaying) {
      videoRef.current.pause();
      setIsPlaying(false);
    } else {
      videoRef.current.play();
      setIsPlaying(true);
    }
  };

  const handleTriageAction = async (action: "acknowledge" | "escalate" | "feedback") => {
    if (!activeIncident) return;

    if (action === "escalate") {
      openModal("dispatch", {
        title: activeIncident.title,
        severity: activeIncident.severity,
        timestamp: activeIncident.timestamp,
        incident_id: activeIncident.id,
        video_stem: selectedVideoStem,
        onDispatch: async () => {
          setTriageDecisions((prev) => ({
            ...prev,
            [activeIncident.id]: "Escalated",
            [activeIncident.title]: "Escalated",
          }));
          try {
            if (selectedVideoStem) {
              await api.saveTriageDecision({
                video_stem: selectedVideoStem,
                incident_id: activeIncident.id,
                status: "dispatched",
                priority: activeIncident.severity === "Critical" ? "immediate" : "urgent",
                notes: `Escalated incident: ${activeIncident.title}`,
              });
              await refreshProject();
            }
          } catch (e) {
            console.error("Failed to save triage action:", e);
          }
        },
      });
    } else if (action === "feedback") {
      openModal("feedback", {
        title: activeIncident.title,
        severity: activeIncident.severity,
        timestamp: activeIncident.timestamp,
        incident_id: activeIncident.id,
        video_stem: selectedVideoStem,
        onFeedback: async (val: string) => {
          const displayVerdict = val === "true_positive" ? "True positive" : "False positive";
          setTriageDecisions((prev) => ({
            ...prev,
            [activeIncident.id]: displayVerdict,
            [activeIncident.title]: displayVerdict,
          }));
          try {
            if (selectedVideoStem) {
              await api.saveTriageDecision({
                video_stem: selectedVideoStem,
                incident_id: activeIncident.id,
                status: val === "true_positive" ? "acknowledged" : "false_positive",
                notes: `Active learning feedback: ${displayVerdict}`,
              });
              await refreshProject();
            }
          } catch (e) {
            console.error("Failed to save triage action:", e);
          }
        },
      });
    } else {
      // Acknowledge
      setTriageDecisions((prev) => ({
        ...prev,
        [activeIncident.id]: "Acknowledged",
        [activeIncident.title]: "Acknowledged",
      }));
      try {
        if (selectedVideoStem) {
          await api.saveTriageDecision({
            video_stem: selectedVideoStem,
            incident_id: activeIncident.id,
            status: "acknowledged",
            notes: `Acknowledged by operator`,
          });
          await refreshProject();
        }
      } catch (e) {
        console.error("Failed to save triage action:", e);
      }
    }
  };

  // Extract Stage 3 VLM data and report
  const stage3Data = useMemo(() => {
    const s3 = projectData?.stage3;
    if (!s3) return null;
    return s3[activeProvider] || s3.local_vlm || s3.gemini || s3.builtin || s3.latest || null;
  }, [projectData, activeProvider]);

  const vlmMeta = stage3Data?.metadata;
  const vlmReportMarkdown = useMemo(() => {
    return (
      stage3Data?.report_markdown ||
      stage3Data?.markdown_report ||
      vlmMeta?.executive_summary ||
      stage3Data?.summary ||
      ""
    );
  }, [stage3Data, vlmMeta]);

  const stage3ProviderLabel = useMemo(() => {
    if (vlmMeta?.processing_metrics?.vlm_provider) {
      return vlmMeta.processing_metrics.vlm_provider;
    }
    if (vlmMeta?.vlm_provider) {
      return vlmMeta.vlm_provider;
    }
    if (activeProvider === "gemini") {
      return "Gemini API (Multimodal Reasoning)";
    }
    return "SmolVLM-500M (Local Vision Model)";
  }, [vlmMeta, activeProvider]);

  // Compile full unified markdown report dynamically incorporating Anomaly Audit + VLM Vision Reasoning
  const reportMarkdown = useMemo(() => {
    const criticalCount = incidents.filter((i) => i.severity === "Critical").length;
    const highCount = incidents.filter((i) => i.severity === "High").length;
    const escalatedCount = Object.values(triageDecisions).filter((v) => v === "Escalated").length;
    const ackCount = Object.values(triageDecisions).filter((v) => v === "Acknowledged").length;
    const openCount = incidents.length - escalatedCount - ackCount;

    let timelineRows = "";
    incidents.forEach((inc) => {
      const decision = triageDecisions[inc.id] || triageDecisions[inc.title] || "Open";
      timelineRows += `| ${inc.timestamp} | ${inc.title} | ${inc.severity} | ${decision} |\n`;
    });

    const s4Report = projectData?.stage4?.report_markdown || projectData?.stage4?.markdown_report || "";

    let vlmSection = "";
    if (vlmReportMarkdown) {
      vlmSection = `\n\n## 4. Multimodal Vision-Language Reasoning & Behavioral Report\n${vlmReportMarkdown}`;
    }

    let s4Section = "";
    if (s4Report) {
      s4Section = `\n\n## Forensic Anomaly Engine Diagnostics\n${s4Report}`;
    }

    return `# Forensic Anomaly Audit Report
Source: ${selectedVideo?.file_name || `${selectedVideoStem}.mp4`} · Duration: ${duration.toFixed(0)}s · Generated: ${new Date().toISOString()}

## 1. Executive Summary
${incidents.length} incidents were detected in a ${duration.toFixed(0)} second clip. ${
      criticalCount > 0 ? `${criticalCount} critical, ` : ""
    }${highCount > 0 ? `${highCount} high priority. ` : ""}Triage status: ${escalatedCount} escalated, ${ackCount} acknowledged, ${openCount} open.

## 2. Incident Timeline
| Time | Incident | Severity | Decision |
|---|---|---|---|
${timelineRows || "| -- | No incidents flagged | -- | -- |\n"}
## 3. Incident Evidence Summary
Total Flagged Incidents: ${incidents.length}
Keyframe Screenshots Captured: ${incidents.filter((i) => Boolean(i.screenshot_url)).length}
${vlmSection}
${s4Section}

## 5. Processing Settings & Audit Telemetry
- Target Video: ${selectedVideo?.file_name || `${selectedVideoStem}.mp4`}
- Duration: ${duration.toFixed(1)}s
- Ingestion Preset: ${qualityData?.recommended_mode || "Standard (recommended)"}
- VLM Engine: ${stage3ProviderLabel}
- Pipeline Stages: Stage 1 (Ingest), Stage 2 (Audio-Visual Scene), Stage 3 (VLM Reasoning), Stage 4 (Anomaly Detection)
`;
  }, [
    projectData,
    selectedVideo,
    selectedVideoStem,
    duration,
    incidents,
    triageDecisions,
    qualityData,
    vlmReportMarkdown,
    stage3ProviderLabel,
  ]);

  const handleCopyReport = () => {
    navigator.clipboard.writeText(reportMarkdown);
    setCopiedReport(true);
    setTimeout(() => setCopiedReport(false), 2000);
  };

  const handleDownloadReport = () => {
    const blob = new Blob([reportMarkdown], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${selectedVideoStem || "video"}_audit_report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleFinishSession = () => {
    if (confirm("Finish session and start a new media intake?")) {
      router.push("/quality");
    }
  };

  return (
    <div className="space-y-6 pb-20">
      {/* ================= IF IN AUDIT REPORT VIEW (PAGE 8) ================= */}
      {activeMode === "report" ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column: CONTENTS (~20%) */}
          <div className="lg:col-span-3 space-y-4">
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-3">
              <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700 block">
                CONTENTS
              </span>
              <nav className="space-y-1 text-xs font-bold text-slate-700">
                <a
                  href="#summary"
                  className="block px-3 py-2 rounded-xl text-slate-700 hover:bg-slate-100 transition"
                >
                  1. Executive Summary
                </a>
                <a
                  href="#timeline"
                  className="block px-3 py-2 rounded-xl text-slate-700 hover:bg-slate-100 transition"
                >
                  2. Incident Timeline
                </a>
                <a
                  href="#evidence"
                  className="block px-3 py-2 rounded-xl text-slate-700 hover:bg-slate-100 transition"
                >
                  3. Evidence Keyframes
                </a>
                <a
                  href="#vlm-report"
                  className="block px-3 py-2 rounded-xl text-slate-700 hover:bg-slate-100 transition"
                >
                  4. Vision Reasoning
                </a>
                <a
                  href="#telemetry"
                  className="block px-3 py-2 rounded-xl text-slate-700 hover:bg-slate-100 transition"
                >
                  5. Settings &amp; Telemetry
                </a>
              </nav>

              <div className="pt-3 border-t border-slate-100">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setActiveMode("triage")}
                  className="w-full text-xs font-bold text-slate-600 hover:text-slate-900 border-slate-200"
                >
                  &larr; Back
                </Button>
              </div>
            </div>
          </div>

          {/* Center Column: Report Document (~65%) */}
          <div className="lg:col-span-6 bg-white rounded-2xl border border-slate-200 shadow-2xs p-6 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-extrabold text-slate-900 tracking-tight">
                  Forensic Anomaly Audit Report
                </h2>
                <p className="text-xs text-slate-500 font-mono mt-0.5">
                  Source: {selectedVideo?.file_name || `${selectedVideoStem}.mp4`} · duration {duration.toFixed(0)}s · {incidents.length} anomalies
                </p>
              </div>
            </div>

            {/* 1. Summary */}
            <div id="summary" className="space-y-2 pt-2 border-t border-slate-100">
              <h3 className="text-sm font-extrabold text-slate-900">1. Executive Summary</h3>
              <p className="text-xs text-slate-700 leading-relaxed font-sans">
                {incidents.length === 0 ? (
                  "No anomalies have been recorded yet. Run Stage 4 in the processing pipeline to generate detection events."
                ) : (
                  `${incidents.length} incidents were detected in a ${duration.toFixed(0)} second clip. ` +
                  `${incidents.filter((i) => i.severity === "Critical").length} critical, ` +
                  `${incidents.filter((i) => i.severity === "High").length} high priority incidents. ` +
                  `Decisions have been recorded to the operational triage log.`
                )}
              </p>
            </div>

            {/* 2. Incident timeline */}
            <div id="timeline" className="space-y-3 pt-2 border-t border-slate-100">
              <h3 className="text-sm font-extrabold text-slate-900">2. Incident Timeline</h3>
              {incidents.length === 0 ? (
                <div className="p-4 rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-500">
                  No incidents in timeline.
                </div>
              ) : (
                <div className="border border-slate-200 rounded-xl overflow-hidden">
                  <table className="w-full text-xs">
                    <thead className="bg-slate-50 text-slate-500 text-[10px] uppercase font-bold border-b border-slate-200">
                      <tr>
                        <th className="py-2.5 px-3 text-left">Time</th>
                        <th className="py-2.5 px-3 text-left">Incident</th>
                        <th className="py-2.5 px-3 text-left">Severity</th>
                        <th className="py-2.5 px-3 text-left">Decision</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-medium">
                      {incidents.map((inc) => (
                        <tr key={inc.id}>
                          <td className="py-2.5 px-3 font-mono font-bold text-slate-800">{inc.timestamp}</td>
                          <td className="py-2.5 px-3 text-slate-800">{inc.title}</td>
                          <td className="py-2.5 px-3">
                            <span
                              className={`font-bold text-[10px] uppercase ${
                                inc.severity === "Critical"
                                  ? "text-rose-600"
                                  : inc.severity === "High"
                                  ? "text-amber-600"
                                  : inc.severity === "Medium"
                                  ? "text-blue-600"
                                  : "text-slate-500"
                              }`}
                            >
                              {inc.severity}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-slate-700 font-semibold">
                            {triageDecisions[inc.id] || triageDecisions[inc.title] || "Open"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* 3. Evidence keyframes */}
            <div id="evidence" className="space-y-3 pt-2 border-t border-slate-100">
              <h3 className="text-sm font-extrabold text-slate-900">3. Evidence Keyframes</h3>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {incidents.slice(0, 4).map((inc, i) => (
                  <div
                    key={inc.id || i}
                    onClick={() =>
                      openModal("image", {
                        title: inc.title,
                        timestamp: inc.timestamp,
                        confidence: inc.confidence,
                        frame: inc.frame,
                        segment: inc.segment,
                        url: inc.screenshot_url,
                      })
                    }
                    className="space-y-1 text-center cursor-pointer group"
                  >
                    <div className="aspect-video bg-slate-900 rounded-lg border border-slate-300 overflow-hidden relative flex items-center justify-center group-hover:ring-2 group-hover:ring-blue-500 transition">
                      {inc.screenshot_url ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={inc.screenshot_url} alt={inc.title} className="w-full h-full object-cover" />
                      ) : (
                        <ImageIcon className="w-4 h-4 text-slate-500" />
                      )}
                    </div>
                    <span className="text-[10px] font-mono text-slate-600 font-bold block">{inc.timestamp}</span>
                  </div>
                ))}
                {incidents.length === 0 && (
                  <div className="col-span-4 p-4 text-center text-xs text-slate-400">
                    No evidence keyframes extracted.
                  </div>
                )}
              </div>
            </div>

            {/* 4. Multimodal Vision-Language Reasoning & Behavioral Report */}
            <div id="vlm-report" className="space-y-3 pt-4 border-t border-slate-100">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-extrabold text-slate-900">
                    4. Multimodal Vision-Language Reasoning
                  </h3>
                </div>

              </div>
              {vlmReportMarkdown ? (
                <div className="p-4 sm:p-5 rounded-xl border border-slate-200 bg-slate-50/70 max-h-[600px] overflow-y-auto">
                  <div className="prose prose-sm max-w-none text-xs text-slate-700 font-sans leading-relaxed">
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
                              alt={alt || "VLM Evidence"}
                              className="rounded-xl border border-slate-200 max-h-72 object-contain my-3 shadow-xs bg-black/5"
                              onError={(e) => {
                                (e.currentTarget as HTMLElement).style.display = "none";
                              }}
                              {...props}
                            />
                          );
                        },
                      }}
                    >
                      {vlmReportMarkdown}
                    </ReactMarkdown>
                  </div>
                </div>
              ) : (
                <div className="p-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/50 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                  <div className="space-y-0.5">
                    <p className="text-xs font-bold text-slate-800">
                      No Stage 3 VLM Reasoning Generated Yet
                    </p>
                    <p className="text-xs text-slate-500 leading-relaxed">
                      Execute Stage 3 (Vision-Language Model) in the pipeline to analyze chronological trajectories, behavior intent, and scene storylines.
                    </p>
                  </div>
                  <Button
                    size="sm"
                    onClick={() => openModal("pipeline")}
                    className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-3 py-1.5 rounded-lg shrink-0 shadow-xs"
                  >
                    <span>Launch Stage 3 VLM</span>
                    <ArrowRight className="w-3.5 h-3.5 ml-1" />
                  </Button>
                </div>
              )}
            </div>

            {/* 5. Settings & Telemetry */}
            <div id="telemetry" className="space-y-3 pt-4 border-t border-slate-100">
              <div className="flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-slate-600" />
                <h3 className="text-sm font-extrabold text-slate-900">
                  5. Processing Settings &amp; Telemetry
                </h3>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-1">
                  <span className="text-[10px] uppercase font-bold text-slate-400">Analysis Preset</span>
                  <p className="font-semibold text-slate-800">{qualityData?.recommended_mode || "Standard (recommended)"}</p>
                </div>
                <div className="p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-1">
                  <span className="text-[10px] uppercase font-bold text-slate-400">VLM Engine</span>
                  <p className="font-semibold text-slate-800">{stage3ProviderLabel}</p>
                </div>
                <div className="p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-1">
                  <span className="text-[10px] uppercase font-bold text-slate-400">Resolution &amp; Framerate</span>
                  <p className="font-mono font-semibold text-slate-800">
                    {projectData?.stage1?.source_video?.width ? `${projectData.stage1.source_video.width}x${projectData.stage1.source_video.height}` : "1920x1080"} @ {selectedVideo?.fps || 25} fps
                  </p>
                </div>
                <div className="p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-1">
                  <span className="text-[10px] uppercase font-bold text-slate-400">Active Pipeline Stages</span>
                  <p className="font-semibold text-slate-800">
                    Stage 1 (Ingest), Stage 2 (Audio-Visual Scene), Stage 3 (VLM Reasoning), Stage 4 (Anomaly Detection)
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: EXPORT & AUDIT METRICS (~25%) */}
          <div className="lg:col-span-3 space-y-4">
            {/* EXPORT Card */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-3">
              <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700 block">
                EXPORT AUDIT REPORT
              </span>

              <Button
                type="button"
                variant="outline"
                onClick={handleDownloadReport}
                className="w-full border-slate-300 text-xs font-bold py-2.5"
              >
                <Download className="w-4 h-4 mr-1.5" />
                Download Report
              </Button>
            </div>

            {/* AUDIT SUMMARY STATS */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-3 text-xs">
              <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700 block">
                AUDIT METRICS
              </span>
              <div className="space-y-2">
                <div className="flex items-center justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Total Flagged</span>
                  <span className="font-bold text-slate-800">{incidents.length}</span>
                </div>
                <div className="flex items-center justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Critical Priority</span>
                  <span className="font-bold text-rose-600">{incidents.filter((i) => i.severity === "Critical").length}</span>
                </div>
                <div className="flex items-center justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">High Priority</span>
                  <span className="font-bold text-amber-600">{incidents.filter((i) => i.severity === "High").length}</span>
                </div>
                <div className="flex items-center justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Triage Completed</span>
                  <span className="font-bold text-blue-600">
                    {Object.keys(triageDecisions).length} / {incidents.length}
                  </span>
                </div>
                <div className="flex items-center justify-between py-1">
                  <span className="text-slate-500">VLM Status</span>
                  <span className={`font-bold ${vlmReportMarkdown ? "text-emerald-600" : "text-slate-400"}`}>
                    {vlmReportMarkdown ? "Integrated" : "Not Executed"}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : (
        /* ================= TRIAGE QUEUE VIEW (PAGE 6) ================= */
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* ================= LEFT COLUMN: VIDEO & HEATMAP (~60%) ================= */}
          <div className="lg:col-span-7 space-y-6">
            {/* SURVEILLANCE VIDEO */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700">
                  SURVEILLANCE VIDEO
                </span>
                <span className="font-mono text-xs font-bold text-slate-500">
                  frame {String(frameNumber).padStart(4, "0")}
                </span>
              </div>

              {/* Player canvas */}
              <div className="relative aspect-video bg-slate-900 rounded-xl overflow-hidden border border-slate-800 flex items-center justify-center">
                <video
                  ref={videoRef}
                  src={videoSrc}
                  className="w-full h-full object-contain"
                  onTimeUpdate={() => {
                    if (videoRef.current) {
                      const cur = videoRef.current.currentTime;
                      setCurrentTime(cur);
                      const fps = selectedVideo?.fps || 25;
                      setFrameNumber(Math.floor(cur * fps));
                    }
                  }}
                  onEnded={() => setIsPlaying(false)}
                />

                <div className="absolute bottom-3 left-3 bg-slate-900/80 backdrop-blur-xs text-white text-[11px] font-mono px-2 py-0.5 rounded border border-slate-700">
                  {formatTime(currentTime)} / {formatTime(duration)}
                </div>
              </div>

              {/* Scrubber & step buttons */}
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => stepFrame(false)}
                    className="w-8 h-8 rounded-lg border border-slate-300 text-slate-700 font-bold hover:bg-slate-100 flex items-center justify-center text-xs cursor-pointer"
                    title="Step 1 frame back"
                  >
                    &lt;|
                  </button>
                  <button
                    type="button"
                    onClick={handlePlayPause}
                    className="w-8 h-8 rounded-lg border border-slate-300 text-slate-700 font-bold hover:bg-slate-100 flex items-center justify-center cursor-pointer"
                  >
                    {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5 fill-slate-700" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => stepFrame(true)}
                    className="w-8 h-8 rounded-lg border border-slate-300 text-slate-700 font-bold hover:bg-slate-100 flex items-center justify-center text-xs cursor-pointer"
                    title="Step 1 frame forward"
                  >
                    |&gt;
                  </button>

                  <input
                    type="range"
                    min="0"
                    max={duration || 1}
                    step="0.05"
                    value={currentTime}
                    onChange={(e) => seekTo(parseFloat(e.target.value))}
                    className="flex-1 accent-slate-800 cursor-pointer h-1.5 bg-slate-200 rounded-lg mx-2"
                  />

                  <span className="font-mono text-xs font-bold text-slate-600 shrink-0">
                    {formatTime(currentTime)} / {formatTime(duration)}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400 pl-1">
                  Seek with the bar, step one frame with the arrow buttons.
                </div>
              </div>
            </div>

            {/* ANOMALY HEATMAP · 64 SEGMENTS (Computed Dynamically from Real Events) */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700">
                  ANOMALY HEATMAP · 64 SEGMENTS
                </span>
                <span className="text-[11px] text-slate-500 font-medium">Click a bar to seek</span>
              </div>

              {/* 64 Segments Bar Graph */}
              <div className="h-16 flex items-end gap-1 px-1 py-1 bg-slate-50 border border-slate-200 rounded-xl cursor-pointer">
                {Array.from({ length: 64 }, (_, i) => {
                  const segDuration = duration / 64;
                  const sec = i * segDuration;
                  const segEnd = (i + 1) * segDuration;

                  // Find incidents overlapping this segment
                  const segIncidents = incidents.filter(
                    (inc) =>
                      (inc.seconds >= sec && inc.seconds <= segEnd) ||
                      (inc.end_seconds && inc.end_seconds >= sec && inc.seconds <= segEnd) ||
                      Math.abs(inc.seconds - (sec + segDuration / 2)) < segDuration / 2
                  );

                  const hasCritical = segIncidents.some((inc) => inc.severity === "Critical");
                  const hasHigh = segIncidents.some((inc) => inc.severity === "High");
                  const hasMed = segIncidents.some((inc) => inc.severity === "Medium");
                  const hasLow = segIncidents.some((inc) => inc.severity === "Low");

                  let heightClass = "h-2.5 bg-slate-200 hover:bg-slate-300";
                  if (hasCritical) heightClass = "h-14 bg-rose-600 hover:bg-rose-500";
                  else if (hasHigh) heightClass = "h-10 bg-amber-500 hover:bg-amber-400";
                  else if (hasMed) heightClass = "h-7 bg-blue-500 hover:bg-blue-400";
                  else if (hasLow) heightClass = "h-4 bg-sky-400 hover:bg-sky-300";

                  const isCurrentTimeInSeg = currentTime >= sec && currentTime < segEnd;

                  return (
                    <div
                      key={i}
                      onClick={() => seekTo(sec)}
                      className={`flex-1 rounded-xs transition ${heightClass} ${
                        isCurrentTimeInSeg ? "ring-2 ring-slate-900" : ""
                      }`}
                      title={`${formatTime(sec)} - ${
                        segIncidents.length > 0 ? segIncidents.map((x) => x.title).join(", ") : "Normal"
                      }`}
                    />
                  );
                })}
              </div>

              {/* Legend & Timestamps */}
              <div className="flex items-center justify-between text-[11px] text-slate-500 font-medium pt-1">
                <span className="font-mono">00:00</span>
                <div className="flex items-center gap-3">
                  <span className="flex items-center gap-1">
                    <span className="w-2 h-2 rounded-xs bg-rose-600" />
                    <span>Critical</span>
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="w-2 h-2 rounded-xs bg-amber-500" />
                    <span>High</span>
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="w-2 h-2 rounded-xs bg-blue-500" />
                    <span>Medium</span>
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="w-2 h-2 rounded-xs bg-slate-300" />
                    <span>Low</span>
                  </span>
                </div>
                <span className="font-mono">{formatTime(duration)}</span>
              </div>
            </div>
          </div>

          {/* ================= RIGHT COLUMN: Incidents Counts & ACTIONS (~40%) ================= */}
          <div className="lg:col-span-5 space-y-6">
            {/* Incidents Counts */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700">
                  Incidents Counts
                </span>
                <span className="text-xs font-bold text-slate-500">
                  {incidents.length} incidents
                </span>
              </div>

              {/* Filter Tabs: All, Critical, High, Medium, Low */}
              <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl text-xs font-bold border border-slate-200">
                {["all", "critical", "high", "medium", "low"].map((f) => (
                  <button
                    key={f}
                    type="button"
                    onClick={() => {
                      setSeverityFilter(f);
                      setSelectedIncidentIndex(0);
                    }}
                    className={`flex-1 py-1 rounded-lg capitalize transition cursor-pointer ${
                      severityFilter === f
                        ? "bg-slate-900 text-white shadow-2xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {f}
                  </button>
                ))}
              </div>

              {/* Incident Cards List */}
              <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                {filteredIncidents.length === 0 ? (
                  <div className="p-6 text-center text-xs text-slate-400 space-y-2 border border-dashed border-slate-200 rounded-xl">
                    <AlertTriangle className="w-6 h-6 mx-auto text-slate-300" />
                    <div>No {severityFilter !== "all" ? severityFilter : ""} incidents detected.</div>
                  </div>
                ) : (
                  filteredIncidents.map((inc, idx) => {
                    const isSelected = activeIncident?.id === inc.id;
                    const statusText = triageDecisions[inc.id] || triageDecisions[inc.title] || inc.status;

                    return (
                      <div
                        key={inc.id}
                        onClick={() => {
                          setSelectedIncidentIndex(idx);
                          seekTo(inc.seconds);
                        }}
                        className={`p-3.5 rounded-xl border text-xs cursor-pointer transition flex items-center justify-between ${
                          isSelected
                            ? "border-blue-600 bg-blue-50/40 shadow-xs ring-1 ring-blue-600"
                            : "border-slate-200 hover:border-slate-300 bg-white"
                        }`}
                      >
                        <div className="space-y-0.5 truncate pr-2">
                          <div className="font-extrabold text-slate-900 truncate">{inc.title}</div>
                          <div className="text-[11px] text-slate-500 font-mono">
                            {inc.timestamp} · {statusText}
                          </div>
                        </div>
                        <Badge
                          className={`text-[10px] font-bold uppercase rounded-md shrink-0 border-none ${
                            inc.severity === "Critical"
                              ? "bg-rose-700 text-white"
                              : inc.severity === "High"
                              ? "bg-amber-600 text-white"
                              : inc.severity === "Medium"
                              ? "bg-blue-600 text-white"
                              : "bg-slate-600 text-white"
                          }`}
                        >
                          {inc.severity}
                        </Badge>
                      </div>
                    );
                  })
                )}
              </div>
            </div>

            {/* Selected Incident Action HUD */}
            {activeIncident && (
              <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-xs text-slate-900 truncate pr-2">
                    {activeIncident.title}
                  </span>
                  <span className="font-mono text-xs font-bold text-slate-500 shrink-0">
                    {activeIncident.timestamp}
                  </span>
                </div>

                {/* Jump & Inspect Keyframe sub-row */}
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => seekTo(activeIncident.seconds)}
                    className="flex-1 py-1.5 px-3 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-bold text-slate-700 transition cursor-pointer"
                  >
                    Jump to {activeIncident.timestamp}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      openModal("image", {
                        title: activeIncident.title,
                        timestamp: activeIncident.timestamp,
                        confidence: activeIncident.confidence,
                        frame: activeIncident.frame,
                        segment: activeIncident.segment,
                        url: activeIncident.screenshot_url,
                      })
                    }
                    className="flex-1 py-1.5 px-3 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-bold text-slate-700 transition cursor-pointer"
                  >
                    Inspect keyframe
                  </button>
                </div>

                {/* 3 Core Decision Buttons */}
                {/* <div className="grid grid-cols-3 gap-2 pt-1">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => handleTriageAction("acknowledge")}
                    className="text-xs font-bold border-slate-300 hover:bg-slate-50"
                  >
                    Acknowledge
                  </Button>
                  <Button
                    type="button"
                    onClick={() => handleTriageAction("escalate")}
                    className="bg-rose-700 hover:bg-rose-800 text-white text-xs font-bold"
                  >
                    Escalate
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => handleTriageAction("feedback")}
                    className="text-xs font-bold border-slate-300 hover:bg-slate-50"
                  >
                    True / false
                  </Button>
                </div> */}

                <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-[11px] font-mono text-slate-500">
                  {(triageDecisions[activeIncident.id] || triageDecisions[activeIncident.title]) && (
                    <span className="text-emerald-700 font-semibold">
                      Status: {triageDecisions[activeIncident.id] || triageDecisions[activeIncident.title]}
                    </span>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ================= BOTTOM BAR ================= */}
      <div className="fixed bottom-0 inset-x-0 bg-white/95 backdrop-blur-md border-t border-slate-200 px-4 sm:px-6 py-3 flex items-center justify-between z-20 shadow-lg">
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            if (activeMode === "report") setActiveMode("triage");
            else router.push("/scene");
          }}
          className="text-xs font-bold border-slate-300"
        >
          {activeMode === "report" ? "< Back to Anomaly" : "< Scene"}
        </Button>

        <div className="flex items-center gap-2">
          {activeMode === "report" ? (
            <Button
              type="button"
              onClick={handleFinishSession}
              className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-4 py-2 rounded-xl shadow-xs"
            >
              Finish and start new session
            </Button>
          ) : (
            <Button
              type="button"
              onClick={() => setActiveMode("report")}
              className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-4 py-2 rounded-xl shadow-xs flex items-center gap-2"
            >
              <span>Open forensic audit report</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

