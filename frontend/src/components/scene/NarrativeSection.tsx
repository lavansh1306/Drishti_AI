"use client";

import React, { useState, useMemo } from "react";
import Link from "next/link";
import { useVideo } from "@/context/VideoContext";
import { VideoProjectData } from "@/types";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Brain,
  Sparkles,
  Clock,
  Play,
  FileText,
  Compass,
  ShieldAlert,
  ChevronRight,
  ExternalLink,
  Layers,
  CheckCircle2,
  AlertTriangle,
  Info,
  ArrowRight,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface TimelineEvent {
  time_sec: number;
  title?: string;
  type: "keyframe" | "incident" | "tracking";
  severity?: string;
  text: string;
  screenshot_url?: string;
}

interface NarrativeSectionProps {
  projectData: VideoProjectData | null;
  currentTime: number;
  seekTo: (sec: number) => void;
  hasDetection?: boolean;
}

export function NarrativeSection({
  projectData,
  currentTime,
  seekTo,
  hasDetection = false,
}: NarrativeSectionProps) {
  const { activeProvider, setActiveProvider, openModal } = useVideo();

  // Tab: timeline | storyline | reasoning
  const [activeTab, setActiveTab] = useState<"timeline" | "storyline" | "reasoning">("timeline");

  // Determine available Stage 3 VLM providers
  const stage3 = projectData?.stage3;
  const availableProviders = useMemo(() => {
    if (!stage3) return [];
    const list: string[] = [];
    if (stage3.local_vlm && (stage3.local_vlm.metadata || stage3.local_vlm.report_markdown)) list.push("local_vlm");
    if (stage3.gemini && (stage3.gemini.metadata || stage3.gemini.report_markdown)) list.push("gemini");
    if (stage3.builtin && (stage3.builtin.metadata || stage3.builtin.report_markdown)) list.push("builtin");
    if (list.length === 0 && stage3.latest && (stage3.latest.metadata || stage3.latest.report_markdown)) list.push("latest");
    return list;
  }, [stage3]);

  // Selected provider for the narrative section
  const [selectedProvider, setSelectedProvider] = useState<string>("local_vlm");

  const effectiveProvider = useMemo(() => {
    if (availableProviders.includes(selectedProvider)) return selectedProvider;
    if (availableProviders.includes(activeProvider)) return activeProvider;
    if (availableProviders.length > 0) return availableProviders[0];
    return "local_vlm";
  }, [availableProviders, selectedProvider, activeProvider]);

  // Extract active provider data
  const s3Data = useMemo(() => {
    if (!stage3) return null;
    return stage3[effectiveProvider] || stage3.latest || null;
  }, [stage3, effectiveProvider]);

  const vlmMeta = s3Data?.metadata;
  const executiveSummary = vlmMeta?.executive_summary || s3Data?.summary || "";
  const reportMarkdown = s3Data?.report_markdown || s3Data?.markdown_report || "";

  // Human friendly provider label
  const providerLabel = useMemo(() => {
    if (vlmMeta?.processing_metrics?.vlm_provider) {
      return vlmMeta.processing_metrics.vlm_provider;
    }
    if (vlmMeta?.vlm_provider) {
      return vlmMeta.vlm_provider;
    }
    if (effectiveProvider === "gemini") {
      return "Gemini API (Multimodal Reasoning)";
    }
    return "Local Vision Model (SmolVLM-500M)";
  }, [vlmMeta, effectiveProvider]);

  // Parse structured sections from executive_summary and metadata
  const parsedData = useMemo(() => {
    if (!executiveSummary && !vlmMeta) {
      return {
        timeline: [] as TimelineEvent[],
        overview: "",
        tracking: "",
        context: {} as Record<string, string>,
      };
    }

    // 1. Situational Overview
    const sitMatch = executiveSummary.match(/###\s*Situational Overview\s*\n([\s\S]*?)(?=(?:###|$))/i);
    let overview = sitMatch ? sitMatch[1].trim() : "";
    if (!overview && executiveSummary) {
      // If no explicit header, use leading text before any sub-headers
      overview = executiveSummary.split("###")[0].trim();
    }

    // 2. Tracking Summary
    const trackMatch = executiveSummary.match(/###\s*Tracking & Spatial Navigation Summary\s*\n([\s\S]*?)(?=(?:###|$))/i);
    const tracking = trackMatch ? trackMatch[1].trim() : "";

    // 3. Map flagged incidents by timestamp for easy correlation
    const incidentMap = new Map<number, any>();
    if (vlmMeta?.flagged_incidents && Array.isArray(vlmMeta.flagged_incidents)) {
      vlmMeta.flagged_incidents.forEach((inc: any) => {
        const t = parseFloat(inc.timestamp_seconds);
        if (!isNaN(t)) {
          incidentMap.set(t, inc);
        }
      });
    }

    // 4. Extract Timestamped Keyframe Descriptions from Executive Summary
    const keyframeRegex = /-\s*\*\*Timestamp\s*(\d+(?:\.\d+)?)s\*\*:\s*([\s\S]*?)(?=(?:-\s*\*\*Timestamp|\n###|$))/gi;
    const timelineEvents: TimelineEvent[] = [];
    let match: RegExpExecArray | null;

    while ((match = keyframeRegex.exec(executiveSummary)) !== null) {
      const timeSec = parseFloat(match[1]);
      const rawText = match[2].trim();
      const inc = incidentMap.get(timeSec);

      timelineEvents.push({
        time_sec: timeSec,
        title: inc?.incident_title,
        severity: inc?.severity,
        screenshot_url: inc?.screenshot_url,
        type: inc ? "incident" : "keyframe",
        text: rawText,
      });
    }

    // 5. If no regex keyframes found (e.g. Gemini with direct incident list), populate from flagged_incidents
    if (timelineEvents.length === 0 && vlmMeta?.flagged_incidents && vlmMeta.flagged_incidents.length > 0) {
      vlmMeta.flagged_incidents.forEach((inc: any) => {
        timelineEvents.push({
          time_sec: parseFloat(inc.timestamp_seconds) || 0,
          title: inc.incident_title || "Flagged Sequence Event",
          severity: inc.severity || "Medium",
          screenshot_url: inc.screenshot_url,
          type: "incident",
          text: inc.description || "",
        });
      });
    }

    // 6. If still empty, check chronological_timeline
    if (timelineEvents.length === 0 && vlmMeta?.chronological_timeline && Array.isArray(vlmMeta.chronological_timeline)) {
      vlmMeta.chronological_timeline.forEach((item: any) => {
        timelineEvents.push({
          time_sec: parseFloat(item.time_seconds) || 0,
          type: "tracking",
          text: item.event_description || "",
        });
      });
    }

    // Sort timeline chronologically
    timelineEvents.sort((a, b) => a.time_sec - b.time_sec);

    return {
      timeline: timelineEvents,
      overview,
      tracking,
      context: (vlmMeta?.contextual_reasoning || {}) as Record<string, string>,
    };
  }, [executiveSummary, vlmMeta]);

  // Stage 2 fallback description if VLM has not been run
  const stage2Narrative = useMemo(() => {
    const desc = projectData?.stage2?.scene_description_summary;
    if (desc?.synthesized_scene_narrative) return desc.synthesized_scene_narrative;
    if (desc?.dominant_visual_scene) {
      return `Visual scene characterized primarily as '${desc.dominant_visual_scene}'. Acoustic environment classified as '${desc?.dominant_acoustic_scene || "Ambient surveillance audio"}'.`;
    }
    return hasDetection
      ? "Spatial localization and tracking complete. Run Stage 3 (VLM reasoning) to extract sequence storylines."
      : "No visual scene detection executed yet. Run Stage 2 & 3 in the pipeline to analyze the video.";
  }, [projectData, hasDetection]);

  const hasVlmData = parsedData.timeline.length > 0 || Boolean(parsedData.overview) || Boolean(reportMarkdown);

  // Active keyframe detection based on currentTime
  const activeTimelineIndex = useMemo(() => {
    if (parsedData.timeline.length === 0) return -1;
    let activeIdx = -1;
    for (let i = 0; i < parsedData.timeline.length; i++) {
      if (currentTime >= parsedData.timeline[i].time_sec) {
        activeIdx = i;
      } else {
        break;
      }
    }
    return activeIdx;
  }, [currentTime, parsedData.timeline]);

  const formatSec = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m < 10 ? "0" + m : m}:${s < 10 ? "0" + s : s}`;
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white shadow-2xs overflow-hidden">
      {/* Header Bar */}
      <div className="p-4 sm:p-5 border-b border-slate-100 bg-slate-50/70 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-black uppercase tracking-wider text-slate-800">
                SCENE DESCRIPTION
              </span>
            </div>
          </div>
        </div>

        <Link
          href="/anomaly?mode=report"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold text-blue-700 bg-blue-50 border border-blue-200 hover:bg-blue-100 hover:border-blue-300 transition shadow-2xs"
          title="Open Forensic Anomaly Audit Report"
        >
          <FileText className="w-3.5 h-3.5 text-blue-600" />
          <span>Forensic Audit Report</span>
          <ArrowRight className="w-3.5 h-3.5 text-blue-600" />
        </Link>
      </div>

      {/* Sub-navigation Tabs */}
      {hasVlmData && (
        <div className="flex items-center gap-1 px-4 sm:px-5 pt-3 border-b border-slate-100 bg-white text-xs font-semibold overflow-x-auto">
          <button
            type="button"
            onClick={() => setActiveTab("timeline")}
            className={`pb-2.5 px-3 border-b-2 transition flex items-center gap-1.5 whitespace-nowrap cursor-pointer ${
              activeTab === "timeline"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Clock className="w-3.5 h-3.5" />
            <span>Sequence Timeline</span>
            {parsedData.timeline.length > 0 && (
              <span className={`text-[10px] px-1.5 py-0.2 rounded-full font-mono ${
                activeTab === "timeline" ? "bg-blue-100 text-blue-700 font-bold" : "bg-slate-100 text-slate-600"
              }`}>
                {parsedData.timeline.length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("storyline")}
            className={`pb-2.5 px-3 border-b-2 transition flex items-center gap-1.5 whitespace-nowrap cursor-pointer ${
              activeTab === "storyline"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Executive Storyline</span>
          </button>

          {Object.keys(parsedData.context).length > 0 && (
            <button
              type="button"
              onClick={() => setActiveTab("reasoning")}
              className={`pb-2.5 px-3 border-b-2 transition flex items-center gap-1.5 whitespace-nowrap cursor-pointer ${
                activeTab === "reasoning"
                  ? "border-blue-600 text-blue-600 font-bold"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              <Compass className="w-3.5 h-3.5" />
              <span>Contextual Reasoning</span>
            </button>
          )}
        </div>
      )}

      {/* Main Narrative Display Area */}
      <div className="p-4 sm:p-5">
        {!hasVlmData ? (
          /* Empty / Fallback State when VLM not yet executed */
          <div className="space-y-4">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <div className="flex items-center gap-2 text-slate-700 font-bold text-xs uppercase tracking-wider">
                <Info className="w-4 h-4 text-slate-500" />
                <span>Basic Scene Summary</span>
              </div>
              <p className="text-xs text-slate-700 leading-relaxed font-sans">
                {stage2Narrative}
              </p>
            </div>

            <div className="p-4 rounded-xl border border-blue-100 bg-blue-50/50 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-blue-600 shrink-0" />
                  <span className="text-xs font-bold text-blue-900">
                    VLM Detailed Chronological Narrative Available
                  </span>
                </div>
                <p className="text-xs text-blue-700 leading-relaxed">
                  Execute Stage 3 (Vision-Language Model) to analyze the entire video sequence, chronological keyframe actions, entity trajectories, and situational storylines.
                </p>
              </div>
              <Button
                size="sm"
                onClick={() => openModal("pipeline")}
                className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-3 py-1.5 rounded-lg shrink-0 shadow-xs"
              >
                <span>Launch Stage 3 VLM</span>
                <ChevronRight className="w-3.5 h-3.5 ml-1" />
              </Button>
            </div>
          </div>
        ) : activeTab === "timeline" ? (
          /* ================= TAB 1: CHRONOLOGICAL SEQUENCE TIMELINE ================= */
          <div className="space-y-4">

            <div className="space-y-3 max-h-[460px] overflow-y-auto pr-1">
              {parsedData.timeline.map((event, idx) => {
                const isActive = idx === activeTimelineIndex;
                const nextEvent = parsedData.timeline[idx + 1];
                const isCurrentFrame = isActive && (!nextEvent || currentTime < nextEvent.time_sec);

                return (
                  <div
                    key={idx}
                    className={`p-3.5 rounded-xl border transition relative ${
                      isCurrentFrame
                        ? "bg-blue-50/60 border-blue-300 shadow-2xs ring-1 ring-blue-400/40"
                        : "bg-slate-50/70 border-slate-200 hover:border-slate-300 hover:bg-slate-50"
                    }`}
                  >
                    {/* Event Header */}
                    <div className="flex items-center justify-between gap-2 mb-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        {/* Interactive Clickable Timestamp */}
                        <button
                          type="button"
                          onClick={() => seekTo(event.time_sec)}
                          title={`Seek to ${formatSec(event.time_sec)}`}
                          className={`flex items-center gap-1 px-2 py-0.5 rounded-md font-mono text-xs font-bold transition cursor-pointer shadow-2xs ${
                            isCurrentFrame
                              ? "bg-blue-600 text-white"
                              : "bg-white text-blue-700 border border-blue-200 hover:bg-blue-600 hover:text-white"
                          }`}
                        >
                          <Play className="w-2.5 h-2.5 fill-current" />
                          <span>{formatSec(event.time_sec)}</span>
                        </button>

                        {/* Title or incident banner */}
                        {event.title && (
                          <span className="text-xs font-bold text-slate-800">
                            {event.title}
                          </span>
                        )}

                        {event.severity && (
                          <Badge
                            variant={
                              event.severity.toLowerCase() === "high" || event.severity.toLowerCase() === "critical"
                                ? "destructive"
                                : "outline"
                            }
                            className={`text-[10px] font-bold px-1.5 py-0.2 rounded ${
                              event.severity.toLowerCase() === "high" || event.severity.toLowerCase() === "critical"
                                ? ""
                                : "bg-amber-50 text-amber-800 border-amber-300"
                            }`}
                          >
                            {event.severity}
                          </Badge>
                        )}
                      </div>

      
                    </div>

                    {/* Event Description Body */}
                    <div className="prose prose-xs max-w-none text-slate-700 font-sans text-xs leading-relaxed">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        components={{
                          p: ({ children }) => <p className="mb-1.5 last:mb-0 leading-relaxed text-slate-700">{children}</p>,
                          strong: ({ children }) => <strong className="font-bold text-slate-900">{children}</strong>,
                          ul: ({ children }) => <ul className="list-disc pl-4 space-y-0.5 my-1.5">{children}</ul>,
                          ol: ({ children }) => <ol className="list-decimal pl-4 space-y-0.5 my-1.5">{children}</ol>,
                          li: ({ children }) => <li className="text-slate-700">{children}</li>,
                        }}
                      >
                        {event.text}
                      </ReactMarkdown>
                    </div>

                    {/* Screenshot thumbnail if available */}
                    {event.screenshot_url && (
                      <div className="mt-2.5 pt-2 border-t border-slate-200/60">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={
                            event.screenshot_url.startsWith("/api/")
                              ? `${process.env.NEXT_PUBLIC_API_URL || ""}${event.screenshot_url}`
                              : event.screenshot_url
                          }
                          alt={event.title || "Keyframe snapshot"}
                          className="rounded-lg border border-slate-200 max-h-40 object-cover shadow-2xs hover:opacity-95 cursor-pointer transition"
                          onClick={() => seekTo(event.time_sec)}
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        ) : activeTab === "storyline" ? (
          /* ================= TAB 2: EXECUTIVE STORYLINE & TRACKING ================= */
          <div className="space-y-4">
            {/* Situational Overview Box */}
            {parsedData.overview && (
              <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2">
                <div className="flex items-center gap-2">
                  <FileText className="w-4 h-4 text-blue-600" />
                  <span className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                    Situational Overview & Narrative
                  </span>
                </div>
                <div className="prose prose-xs max-w-none text-slate-700 text-xs font-sans leading-relaxed">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {parsedData.overview}
                  </ReactMarkdown>
                </div>
              </div>
            )}

            {/* Tracking and Dynamics Summary */}
            {parsedData.tracking && (
              <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2">
                <div className="flex items-center gap-2">
                  <Compass className="w-4 h-4 text-emerald-600" />
                  <span className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                    Tracking & Spatial Navigation Summary
                  </span>
                </div>
                <div className="prose prose-xs max-w-none text-slate-700 text-xs font-sans leading-relaxed">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {parsedData.tracking}
                  </ReactMarkdown>
                </div>
              </div>
            )}

            {/* If neither was parsed directly, fallback to executiveSummary */}
            {!parsedData.overview && !parsedData.tracking && executiveSummary && (
              <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2">
                <div className="flex items-center gap-2">
                  <FileText className="w-4 h-4 text-blue-600" />
                  <span className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                    Executive Summary
                  </span>
                </div>
                <div className="prose prose-xs max-w-none text-slate-700 text-xs font-sans leading-relaxed">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {executiveSummary}
                  </ReactMarkdown>
                </div>
              </div>
            )}
            {/* Info banner regarding merged forensic audit report */}
            <div className="p-3.5 rounded-xl border border-blue-100 bg-blue-50/60 flex items-center justify-between gap-3 text-xs text-blue-900">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-blue-600 shrink-0" />
                <span>
                  The complete VLM Vision Reasoning report, evidence captures, and spatial reasoning are merged into the <strong>Forensic Anomaly Audit Report</strong>.
                </span>
              </div>
              <Link
                href="/anomaly?mode=report"
                className="inline-flex items-center gap-1 font-bold text-blue-700 hover:text-blue-900 whitespace-nowrap hover:underline shrink-0"
              >
                <span>View Full Report</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
        ) : (
          /* ================= TAB 3: CONTEXTUAL REASONING ================= */
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              {parsedData.context.scene_understanding && (
                <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                    <Layers className="w-4 h-4 text-indigo-600" />
                    <span>Physical Layout & Perspective</span>
                  </div>
                  <div className="prose prose-xs max-w-none text-slate-700 text-xs font-sans leading-relaxed">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {parsedData.context.scene_understanding}
                    </ReactMarkdown>
                  </div>
                </div>
              )}

              {parsedData.context.intent_and_behavior_reasoning && (
                <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                    <Compass className="w-4 h-4 text-emerald-600" />
                    <span>Behavioral Dynamics & Intent</span>
                  </div>
                  <div className="prose prose-xs max-w-none text-slate-700 text-xs font-sans leading-relaxed">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {parsedData.context.intent_and_behavior_reasoning}
                    </ReactMarkdown>
                  </div>
                </div>
              )}

              {parsedData.context.causal_dynamics && (
                <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                    <Play className="w-4 h-4 text-amber-600" />
                    <span>Catalyst Events & Escalation</span>
                  </div>
                  <div className="prose prose-xs max-w-none text-slate-700 text-xs font-sans leading-relaxed">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {parsedData.context.causal_dynamics}
                    </ReactMarkdown>
                  </div>
                </div>
              )}

              {parsedData.context.safety_and_risk_evaluation && (
                <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                    <ShieldAlert className="w-4 h-4 text-rose-600" />
                    <span>Threat & Risk Rating</span>
                  </div>
                  <div className="prose prose-xs max-w-none text-slate-700 text-xs font-sans leading-relaxed">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {parsedData.context.safety_and_risk_evaluation}
                    </ReactMarkdown>
                  </div>
                </div>
              )}
            </div>

            {/* Info banner regarding merged forensic audit report */}
            <div className="p-3.5 rounded-xl border border-blue-100 bg-blue-50/60 flex items-center justify-between gap-3 text-xs text-blue-900">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-blue-600 shrink-0" />
                <span>
                  The complete VLM Vision Reasoning report, evidence captures, and spatial reasoning are merged into the <strong>Forensic Anomaly Audit Report</strong>.
                </span>
              </div>
              <Link
                href="/anomaly?mode=report"
                className="inline-flex items-center gap-1 font-bold text-blue-700 hover:text-blue-900 whitespace-nowrap hover:underline shrink-0"
              >
                <span>View Full Report</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
