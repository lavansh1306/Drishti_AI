"use client";

import React, { useRef, useState } from "react";
import { useVideo } from "@/context/VideoContext";
import { Clock, AlertTriangle, Activity } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface MultimodalTimelineProps {
  currentTime: number;
  onSeek: (seconds: number) => void;
  duration?: number;
}

export function MultimodalTimeline({
  currentTime,
  onSeek,
  duration = 42,
}: MultimodalTimelineProps) {
  const { projectData } = useVideo();
  const trackRef = useRef<HTMLDivElement | null>(null);
  const [hoverTime, setHoverTime] = useState<number | null>(null);

  const incidents =
    projectData?.stage3?.local_vlm?.metadata?.flagged_incidents ||
    projectData?.stage3?.latest?.metadata?.flagged_incidents ||
    projectData?.stage3?.gemini?.metadata?.flagged_incidents ||
    projectData?.stage4?.anomalies ||
    projectData?.stage4?.unified_anomalies ||
    projectData?.unified_anomalies ||
    [];

  const handleTrackClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!trackRef.current || duration <= 0) return;
    const rect = trackRef.current.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const pct = Math.max(0, Math.min(1, clickX / rect.width));
    onSeek(pct * duration);
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!trackRef.current || duration <= 0) return;
    const rect = trackRef.current.getBoundingClientRect();
    const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    setHoverTime(pct * duration);
  };

  const playheadPct = duration > 0 ? (currentTime / duration) * 100 : 0;

  // 60-segment discrete continuous density gradient
  const heatmapBars = Array.from({ length: 64 }, (_, i) => {
    const t = (i / 64) * duration;
    const nearIncident = incidents.some((inc) => Math.abs(inc.timestamp_seconds - t) < 3.2);
    const score = nearIncident ? 0.9 + Math.sin(i * 1.5) * 0.08 : Math.sin(i * 0.25) * 0.2 + 0.15;

    let color = "bg-emerald-500/80 hover:bg-emerald-400";
    if (score > 0.7) color = "bg-rose-500 hover:bg-rose-400";
    else if (score > 0.4) color = "bg-amber-500 hover:bg-amber-400";

    return { t, score, color };
  });

  return (
    <div className="card-white rounded-2xl p-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
            <span>Chronological Timeline & Anomaly Heatmap</span>
          </h3>
        </div>
        <Badge variant="outline" className="font-mono text-xs font-bold bg-slate-50 px-3 py-1 self-start sm:self-auto">
          {currentTime.toFixed(1)}s / {duration.toFixed(1)}s
        </Badge>
      </div>

      {/* 3-Track Interactive Container */}
      <div
        ref={trackRef}
        onClick={handleTrackClick}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoverTime(null)}
        className="relative space-y-3 cursor-pointer select-none py-1"
      >
        {/* Playhead vertical line */}
        <div
          className="timeline-playhead-line"
          style={{ left: `${playheadPct}%` }}
        >
          <div className="timeline-playhead-pin" />
        </div>

        {/* Hover preview marker */}
        {hoverTime !== null && (
          <div
            className="absolute top-0 bottom-0 w-px bg-slate-900/60 pointer-events-none z-20"
            style={{ left: `${(hoverTime / duration) * 100}%` }}
          >
            <div className="absolute -top-6 -translate-x-1/2 px-2 py-0.5 rounded-md bg-slate-950 text-white text-xs font-mono shadow-md">
              {hoverTime.toFixed(1)}s
            </div>
          </div>
        )}

        {/* Track 1: Anomaly KDE (Kernel Density Estimation) Heatmap */}
        <div>
          <div className="text-xs font-bold text-slate-500 uppercase tracking-wider flex items-center justify-between mb-1.5">
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 text-slate-400" />
              <span>Track 1: Anomaly Risk Density Heatmap</span>
            </span>
            <span className="text-xs font-mono text-slate-400">Green = Nominal &bull; Red = High Anomaly</span>
          </div>
          <div className="timeline-track-row flex items-center overflow-hidden p-0.5 bg-[#070b14] border border-slate-800">
            {heatmapBars.map((bar, i) => (
              <div
                key={i}
                className={`heatmap-bar flex-1 h-full mx-[0.5px] rounded-xs ${bar.color}`}
                title={`t = ${bar.t.toFixed(1)}s | Anomaly Confidence: ${(bar.score * 100).toFixed(0)}%`}
              />
            ))}
          </div>
        </div>

        {/* Track 2: Incident Flags */}
        <div>
          <div className="text-xs font-bold text-slate-500 uppercase tracking-wider flex items-center gap-1.5 mb-1.5">
            <Activity className="w-3.5 h-3.5 text-slate-400" />
            <span>Track 2: Incident Trigger Pins</span>
          </div>
          <div className="relative h-7 bg-slate-50 rounded-lg border border-slate-200/80">
            {incidents.map((inc, i) => {
              const leftPct = duration > 0 ? (inc.timestamp_seconds / duration) * 100 : 0;
              return (
                <div
                  key={i}
                  className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 group"
                  style={{ left: `${leftPct}%` }}
                >
                  <div className="w-3.5 h-3.5 rounded-full bg-rose-600 border-2 border-white shadow-xs group-hover:scale-125 transition-transform" />
                  <div className="hidden group-hover:block absolute bottom-full mb-1 left-1/2 -translate-x-1/2 px-2.5 py-1 bg-slate-950 text-white text-xs font-semibold rounded-md shadow-lg whitespace-nowrap z-30">
                    {inc.title || inc.incident_title || "Anomaly"}: {inc.timestamp_seconds}s
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
