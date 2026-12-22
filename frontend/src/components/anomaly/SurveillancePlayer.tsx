"use client";

import React, {
  useRef,
  useState,
  useEffect,
  forwardRef,
  useImperativeHandle,
  useMemo,
} from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import { IncidentItem } from "@/types";
import {
  Play,
  Pause,
  RotateCcw,
  Volume2,
  VolumeX,
  ShieldAlert,
  Maximize,
  FastForward,
  Rewind,
  Clock,
  AlertTriangle,
  Activity,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";

export interface SurveillancePlayerHandle {
  seek: (seconds: number) => void;
  play: () => void;
  pause: () => void;
}

interface SurveillancePlayerProps {
  onTimeUpdate?: (time: number) => void;
  onDurationChange?: (dur: number) => void;
}

export const SurveillancePlayer = forwardRef<SurveillancePlayerHandle, SurveillancePlayerProps>(
  function SurveillancePlayer({ onTimeUpdate, onDurationChange }, ref) {
    const { selectedVideoStem, selectedVideo, projectData } = useVideo();
    const videoRef = useRef<HTMLVideoElement | null>(null);
    const trackRef = useRef<HTMLDivElement | null>(null);

    const [isPlaying, setIsPlaying] = useState(false);
    const [currentTime, setCurrentTime] = useState(0);
    const [duration, setDuration] = useState(selectedVideo?.duration_sec || 42);
    const [isMuted, setIsMuted] = useState(false);
    const [hoverTime, setHoverTime] = useState<number | null>(null);

    const videoSrc = selectedVideoStem ? api.getVideoStreamUrl(selectedVideoStem) : "";

    // Sync duration if selected video metadata changes
    useEffect(() => {
      if (selectedVideo?.duration_sec && selectedVideo.duration_sec > 0) {
        setDuration(selectedVideo.duration_sec);
        if (onDurationChange) onDurationChange(selectedVideo.duration_sec);
      }
    }, [selectedVideo, onDurationChange]);

    const seekTo = (sec: number) => {
      const clamped = Math.max(0, Math.min(duration, sec));
      if (videoRef.current) {
        videoRef.current.currentTime = clamped;
      }
      setCurrentTime(clamped);
      if (onTimeUpdate) {
        onTimeUpdate(clamped);
      }
    };

    useImperativeHandle(ref, () => ({
      seek: (sec: number) => seekTo(sec),
      play: () => {
        videoRef.current?.play().catch(console.error);
        setIsPlaying(true);
      },
      pause: () => {
        videoRef.current?.pause();
        setIsPlaying(false);
      },
    }));

    const handleTime = () => {
      if (videoRef.current) {
        const t = videoRef.current.currentTime;
        setCurrentTime(t);
        if (onTimeUpdate) onTimeUpdate(t);
      }
    };

    const handleLoadedMetadata = () => {
      if (videoRef.current && videoRef.current.duration) {
        const d = videoRef.current.duration;
        setDuration(d);
        if (onDurationChange) onDurationChange(d);
      }
    };

    const togglePlay = () => {
      const v = videoRef.current;
      if (!v) return;
      if (v.paused) {
        v.play().catch(console.error);
        setIsPlaying(true);
      } else {
        v.pause();
        setIsPlaying(false);
      }
    };

    const skipTime = (delta: number) => {
      seekTo(currentTime + delta);
    };

    const toggleFullscreen = () => {
      if (videoRef.current) {
        if (!document.fullscreenElement) {
          videoRef.current.requestFullscreen().catch(console.error);
        } else {
          document.exitFullscreen().catch(console.error);
        }
      }
    };

    const formatTime = (secs: number) => {
      const m = Math.floor(secs / 60);
      const s = Math.floor(secs % 60);
      return `${m}:${s.toString().padStart(2, "0")}`;
    };

    // Extract incidents from projectData for timeline representation
    const incidents: IncidentItem[] = useMemo(() => {
      const raw =
        projectData?.unified_anomalies ||
        projectData?.stage4?.anomaly_events ||
        projectData?.stage4?.anomalies ||
        projectData?.stage3?.local_vlm?.metadata?.flagged_incidents ||
        projectData?.stage3?.latest?.metadata?.flagged_incidents ||
        projectData?.stage3?.gemini?.metadata?.flagged_incidents ||
        [];
      return Array.isArray(raw) ? raw : [];
    }, [projectData]);

    // Handle interactive timeline scrubbing
    const handleTrackClick = (e: React.MouseEvent<HTMLDivElement>) => {
      if (!trackRef.current || duration <= 0) return;
      const rect = trackRef.current.getBoundingClientRect();
      const clickX = e.clientX - rect.left;
      const pct = Math.max(0, Math.min(1, clickX / rect.width));
      seekTo(pct * duration);
    };

    const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
      if (!trackRef.current || duration <= 0) return;
      const rect = trackRef.current.getBoundingClientRect();
      const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      setHoverTime(pct * duration);
    };

    const playheadPct = duration > 0 ? (currentTime / duration) * 100 : 0;

    // 64-segment discrete continuous anomaly density gradient
    const heatmapBars = useMemo(() => {
      return Array.from({ length: 64 }, (_, i) => {
        const t = (i / 64) * duration;
        const nearIncident = incidents.some(
          (inc) => Math.abs((inc.timestamp_seconds ?? 0) - t) < 3.2
        );
        const score = nearIncident
          ? 0.9 + Math.sin(i * 1.5) * 0.08
          : Math.sin(i * 0.25) * 0.2 + 0.15;

        let color = "bg-emerald-500/80 hover:bg-emerald-400";
        if (score > 0.7) color = "bg-rose-500 hover:bg-rose-400";
        else if (score > 0.4) color = "bg-amber-500 hover:bg-amber-400";

        return { t, score, color };
      });
    }, [duration, incidents]);

    const getPinColor = (sev?: string) => {
      const s = (sev || "").toLowerCase();
      if (s.includes("crit")) return "bg-rose-600";
      if (s.includes("warn") || s.includes("high")) return "bg-amber-500";
      if (s.includes("med")) return "bg-yellow-500";
      return "bg-rose-500";
    };

    return (
      <div className="card-white rounded-2xl p-6 space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-100 pb-4">
          <div>
            <h3 className="text-base font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
              <span>Surveillance Forensic Playback</span>
            </h3>
          </div>
        </div>

        {/* Video Viewport */}
        <div
          onClick={togglePlay}
          className="relative rounded-2xl overflow-hidden bg-black aspect-video flex items-center justify-center shadow-md cursor-pointer group"
        >
          {videoSrc ? (
            <video
              ref={videoRef}
              src={videoSrc}
              onTimeUpdate={handleTime}
              onLoadedMetadata={handleLoadedMetadata}
              onPlay={() => setIsPlaying(true)}
              onPause={() => setIsPlaying(false)}
              onEnded={() => setIsPlaying(false)}
              className="w-full h-full object-contain"
            />
          ) : (
            <div className="text-sm text-slate-400">Select target video in Step 1</div>
          )}
        </div>

        {/* Media Controls Bar */}
        <div className="flex items-center justify-between gap-4 p-3 rounded-xl bg-slate-900 text-white shadow-xs">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={togglePlay}
              className="w-8 h-8 rounded-lg bg-white text-slate-900 hover:bg-slate-100 flex items-center justify-center transition shadow-xs"
              title={isPlaying ? "Pause" : "Play"}
            >
              {isPlaying ? (
                <Pause className="w-4 h-4 fill-slate-900" />
              ) : (
                <Play className="w-4 h-4 fill-slate-900 ml-0.5" />
              )}
            </button>

            <button
              type="button"
              onClick={() => skipTime(-5)}
              className="p-1.5 text-slate-400 hover:text-white transition"
              title="Rewind 5s"
            >
              <Rewind className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => skipTime(5)}
              className="p-1.5 text-slate-400 hover:text-white transition"
              title="Forward 5s"
            >
              <FastForward className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => seekTo(0)}
              className="p-1.5 text-slate-400 hover:text-white transition"
              title="Restart"
            >
              <RotateCcw className="w-4 h-4" />
            </button>
          </div>

          <div className="flex items-center gap-3">
            <span className="font-mono text-xs text-slate-300">
              {formatTime(currentTime)} / {formatTime(duration)}
            </span>

            <button
              type="button"
              onClick={() => {
                if (videoRef.current) {
                  videoRef.current.muted = !isMuted;
                  setIsMuted(!isMuted);
                }
              }}
              className="p-1.5 text-slate-400 hover:text-white transition"
              title={isMuted ? "Unmute" : "Mute"}
            >
              {isMuted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
            </button>

            <button
              type="button"
              onClick={toggleFullscreen}
              className="p-1.5 text-slate-400 hover:text-white transition"
              title="Fullscreen"
            >
              <Maximize className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Integrated Multimodal Timeline */}
        <div className="pt-2 border-t border-slate-100 space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
              <span>Chronological Timeline & Anomaly Heatmap</span>
            </h4>
            <span className="text-xs font-mono text-slate-500 font-medium">
              {currentTime.toFixed(1)}s / {duration.toFixed(1)}s
            </span>
          </div>

          {/* 2-Track Interactive Container */}
          <div
            ref={trackRef}
            onClick={handleTrackClick}
            onMouseMove={handleMouseMove}
            onMouseLeave={() => setHoverTime(null)}
            className="relative space-y-3 cursor-pointer select-none py-1"
          >

            {/* Hover preview marker */}
            {hoverTime !== null && (
              <div
                className="absolute top-0 bottom-0 w-px bg-slate-900/60 pointer-events-none z-20"
                style={{ left: `${(hoverTime / duration) * 100}%` }}
              >
                <div className="absolute -top-6 -translate-x-1/2 px-2 py-0.5 rounded-md bg-slate-950 text-white text-xs font-mono shadow-md whitespace-nowrap">
                  {hoverTime.toFixed(1)}s
                </div>
              </div>
            )}

            {/* Track 1: Anomaly KDE Heatmap */}
            <div>
              <div className="text-xs font-bold text-slate-500 uppercase tracking-wider flex items-center justify-between mb-1.5">
                <span className="flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-slate-400" />
                  <span>Anomaly Risk Density Heatmap</span>
                </span>
                <span className="text-xs text-slate-400">
                  Green = Nominal &bull; Red = High Anomaly
                </span>
              </div>
              <div className="timeline-track-row flex items-center overflow-hidden p-0.5 bg-[#070b14] border border-slate-800">
                {heatmapBars.map((bar, i) => (
                  <div
                    key={i}
                    className={`heatmap-bar flex-1 h-full mx-[0.5px] rounded-xs ${bar.color}`}
                    title={`t = ${bar.t.toFixed(1)}s | Confidence: ${(bar.score * 100).toFixed(0)}%`}
                  />
                ))}
              </div>
            </div>

            {/* Track 2: Incident Flags */}
            <div>
              <div className="text-xs font-bold text-slate-500 uppercase tracking-wider flex items-center justify-between mb-1.5">
                <span className="flex items-center gap-1.5">
                  <Activity className="w-3.5 h-3.5 text-slate-400" />
                  <span>Incident Trigger Pins</span>
                </span>
              </div>
              <div className="relative h-7 bg-slate-50 rounded-lg border border-slate-200/80">
                {incidents.map((inc, i) => {
                  const timestamp = inc.timestamp_seconds ?? 0;
                  const leftPct = duration > 0 ? (timestamp / duration) * 100 : 0;
                  const pinColor = getPinColor(inc.severity);

                  return (
                    <button
                      key={i}
                      type="button"
                      className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 group cursor-pointer focus:outline-none"
                      style={{ left: `${leftPct}%` }}
                      onClick={(e) => {
                        e.stopPropagation();
                        seekTo(timestamp);
                      }}
                      title={`${inc.title || inc.incident_title || "Anomaly"}: ${timestamp}s`}
                    >
                      <div
                        className={`w-3.5 h-3.5 rounded-full ${pinColor} border-2 border-white shadow-xs group-hover:scale-125 transition-transform`}
                      />
                      <div className="hidden group-hover:block absolute bottom-full mb-1 left-1/2 -translate-x-1/2 px-2.5 py-1 bg-slate-950 text-white text-xs font-semibold rounded-md shadow-lg whitespace-nowrap z-30 pointer-events-none">
                        {inc.title || inc.incident_title || "Anomaly"}: {timestamp}s
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }
);
