"use client";

import React, { useRef, useEffect, useState, useCallback } from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import {
  Play,
  Pause,
  RotateCcw,
  Volume2,
  VolumeX,
  FastForward,
  Rewind,
  ZoomIn,
  ZoomOut,
  Activity,
  Sliders,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import WaveSurfer from "wavesurfer.js";
import TimelinePlugin from "wavesurfer.js/dist/plugins/timeline.esm.js";
import HoverPlugin from "wavesurfer.js/dist/plugins/hover.esm.js";

interface AudacityWaveformProps {
  embedded?: boolean;
}

export function AudacityWaveform({ embedded = false }: AudacityWaveformProps = {}) {
  const { selectedVideoStem, selectedVideo, projectData, qualityData } = useVideo();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const timelineRef = useRef<HTMLDivElement | null>(null);
  const wavesurferRef = useRef<WaveSurfer | null>(null);

  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [isMuted, setIsMuted] = useState(false);
  const [volume, setVolume] = useState(0.8);
  const [zoomLevel, setZoomLevel] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [colorScheme, setColorScheme] = useState<"cyan" | "neon" | "audacity">("cyan");

  const audioSrc = selectedVideoStem ? api.getAudioStreamUrl(selectedVideoStem) : "";

  // Color schemes for waveform
  const themeColors = {
    cyan: {
      waveColor: "#0284c7",
      progressColor: "#38bdf8",
      cursorColor: "#ef4444",
    },
    neon: {
      waveColor: "#059669",
      progressColor: "#34d399",
      cursorColor: "#f59e0b",
    },
    audacity: {
      waveColor: "#2563eb",
      progressColor: "#60a5fa",
      cursorColor: "#dc2626",
    },
  };

  // Initialize WaveSurfer
  useEffect(() => {
    if (!containerRef.current || !audioSrc) return;

    setIsLoading(true);
    setLoadError(null);
    setCurrentTime(0);
    setIsPlaying(false);

    // Destroy existing instance before creating a new one
    if (wavesurferRef.current) {
      try {
        wavesurferRef.current.destroy();
      } catch (err) {
        console.error("Error destroying previous wavesurfer:", err);
      }
      wavesurferRef.current = null;
    }

    const activeTheme = themeColors[colorScheme];

    try {
      const ws = WaveSurfer.create({
        container: containerRef.current,
        waveColor: activeTheme.waveColor,
        progressColor: activeTheme.progressColor,
        cursorColor: activeTheme.cursorColor,
        cursorWidth: 2,
        barWidth: 2,
        barGap: 1,
        barRadius: 2,
        height: 120,
        normalize: true,
        plugins: [
          TimelinePlugin.create({
            container: timelineRef.current || undefined,
            height: 18,
            style: {
              color: "#94a3b8",
              fontSize: "10px",
              fontFamily: "monospace",
            },
          }),
          HoverPlugin.create({
            lineColor: "rgba(255, 255, 255, 0.4)",
            lineWidth: 1,
            labelBackground: "#090d16",
            labelColor: "#f8fafc",
            labelSize: 10,
          }),
        ],
      });

      ws.on("ready", () => {
        setIsLoading(false);
        const dur = ws.getDuration();
        setDuration(dur);
        ws.setVolume(volume);
      });

      ws.on("play", () => setIsPlaying(true));
      ws.on("pause", () => setIsPlaying(false));
      ws.on("finish", () => setIsPlaying(false));

      ws.on("timeupdate", (time) => {
        setCurrentTime(time);
      });

      ws.on("error", (err) => {
        console.warn("WaveSurfer audio stream error:", err);
        setIsLoading(false);
        setLoadError("Audio track unavailable or stream failed");
      });

      ws.load(audioSrc);
      wavesurferRef.current = ws;
    } catch (err) {
      console.error("Failed to initialize WaveSurfer:", err);
      setIsLoading(false);
      setLoadError("Could not initialize audio visualizer");
    }

    return () => {
      if (wavesurferRef.current) {
        try {
          wavesurferRef.current.destroy();
        } catch (e) {
          console.error(e);
        }
        wavesurferRef.current = null;
      }
    };
  }, [audioSrc, colorScheme]);

  const togglePlay = useCallback(() => {
    if (wavesurferRef.current) {
      wavesurferRef.current.playPause();
    }
  }, []);

  const skipTime = useCallback((delta: number) => {
    if (wavesurferRef.current) {
      const cur = wavesurferRef.current.getCurrentTime();
      const dur = wavesurferRef.current.getDuration() || 1;
      const target = Math.max(0, Math.min(dur, cur + delta));
      wavesurferRef.current.seekTo(target / dur);
    }
  }, []);

  const restartAudio = useCallback(() => {
    if (wavesurferRef.current) {
      wavesurferRef.current.seekTo(0);
      setCurrentTime(0);
    }
  }, []);

  const toggleMute = useCallback(() => {
    if (wavesurferRef.current) {
      const newMuted = !isMuted;
      wavesurferRef.current.setMuted(newMuted);
      setIsMuted(newMuted);
    }
  }, [isMuted]);

  const handleVolumeChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const val = parseFloat(e.target.value);
    setVolume(val);
    if (wavesurferRef.current) {
      wavesurferRef.current.setVolume(val);
      if (val > 0 && isMuted) {
        wavesurferRef.current.setMuted(false);
        setIsMuted(false);
      }
    }
  }, [isMuted]);

  const handleZoom = useCallback((direction: "in" | "out") => {
    const delta = direction === "in" ? 20 : -20;
    setZoomLevel((prev) => {
      const next = Math.max(0, Math.min(100, prev + delta));
      if (wavesurferRef.current) {
        wavesurferRef.current.zoom(next);
      }
      return next;
    });
  }, []);

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    const ms = Math.floor((secs % 1) * 10);
    return `${m}:${s.toString().padStart(2, "0")}.${ms}`;
  };

  // Extract audio metadata properties if available
  const sampleRate =
    selectedVideo?.sample_rate ||
    (projectData?.stage1 as any)?.source_video?.sample_rate ||
    (projectData?.stage2 as any)?.audio_properties?.sample_rate ||
    44100;
  const channels =
    selectedVideo?.channels ||
    (projectData?.stage1 as any)?.source_video?.channels ||
    (projectData?.stage2 as any)?.audio_properties?.channels ||
    2;
  const audioCodec = selectedVideo?.audio_codec || "aac";

  return (
    <div className={embedded ? "space-y-3 w-full" : "card-white rounded-2xl p-6 space-y-4"}>
      {/* Header & Audio Telemetry Badges */}
      <div className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${embedded ? "pb-1" : "border-b border-slate-200 pb-4"}`}>
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
            <Volume2 className="w-4 h-4 text-slate-600" />
            <span>Acoustic Waveform</span>
          </h3>
        </div>

        {/* <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline" className="font-mono text-xs bg-slate-50 text-slate-700">
            {audioCodec.toUpperCase()} &bull; {(sampleRate / 1000).toFixed(1)} kHz
          </Badge>
          <Badge variant="outline" className="font-mono text-xs bg-slate-50 text-slate-700">
            {channels === 2 ? "Stereo (2ch)" : "Mono (1ch)"}
          </Badge>
        </div> */}
      </div>

      {/* Waveform Surface Container */}
      <div className="relative rounded-xl overflow-hidden border border-slate-800 bg-[#090d16] shadow-inner">
        {/* Loading overlay */}
        {isLoading && (
          <div className="absolute inset-0 z-20 bg-slate-950/80 backdrop-blur-xs flex items-center justify-center gap-2 text-xs font-medium text-slate-300">
            <Activity className="w-4 h-4 animate-spin text-sky-400" />
            <span>Decoding audio waveform buffers...</span>
          </div>
        )}

        {/* Error state */}
        {loadError && !isLoading && (
          <div className="h-32 flex flex-col items-center justify-center text-xs text-slate-400 font-medium space-y-1">
            <span>{loadError}</span>
            <span className="text-[11px] text-slate-500">Run Stage 1 to extract normalized audio</span>
          </div>
        )}

        {/* Empty state when no audio */}
        {!audioSrc && (
          <div className="h-32 flex items-center justify-center text-xs text-slate-400">
            Select a video file or upload file to load acoustic waveform
          </div>
        )}

        {/* Waveform Canvas Host Element */}
        <div
          ref={containerRef}
          className={`w-full ${loadError ? "hidden" : "block"} cursor-pointer select-none`}
        />

        {/* Timeline Notches Host Element */}
        <div
          ref={timelineRef}
          className={`w-full bg-[#070a12] border-t border-slate-800/80 ${
            loadError ? "hidden" : "block"
          }`}
        />
      </div>

      {/* Transport Controls Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-xl bg-slate-900 text-white shadow-xs">
        {/* Playback action buttons */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={togglePlay}
            disabled={!audioSrc || isLoading || !!loadError}
            className="w-8 h-8 rounded-lg bg-white text-slate-900 hover:bg-slate-100 disabled:opacity-40 flex items-center justify-center transition shadow-xs cursor-pointer"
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
            disabled={!audioSrc || isLoading || !!loadError}
            className="p-1.5 text-slate-400 hover:text-white disabled:opacity-30 transition cursor-pointer"
            title="Rewind 5s"
          >
            <Rewind className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={() => skipTime(5)}
            disabled={!audioSrc || isLoading || !!loadError}
            className="p-1.5 text-slate-400 hover:text-white disabled:opacity-30 transition cursor-pointer"
            title="Forward 5s"
          >
            <FastForward className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={restartAudio}
            disabled={!audioSrc || isLoading || !!loadError}
            className="p-1.5 text-slate-400 hover:text-white disabled:opacity-30 transition cursor-pointer"
            title="Restart from beginning"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
        </div>

        {/* Center: Live Time Readout */}
        <div className="font-mono text-xs text-slate-300 font-semibold px-2">
          <span>{formatTime(currentTime)}</span>
          <span className="text-slate-500 mx-1.5">/</span>
          <span className="text-slate-400">{formatTime(duration)}</span>
        </div>

        {/* Right:Volume sliders */}
        <div className="flex items-center gap-3">

          {/* Volume slider & mute */}
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={toggleMute}
              className="p-1.5 text-slate-400 hover:text-white transition cursor-pointer"
              title={isMuted ? "Unmute" : "Mute"}
            >
              {isMuted || volume === 0 ? (
                <VolumeX className="w-4 h-4 text-rose-400" />
              ) : (
                <Volume2 className="w-4 h-4" />
              )}
            </button>

            <input
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={isMuted ? 0 : volume}
              onChange={handleVolumeChange}
              className="w-16 sm:w-20 accent-sky-400 h-1.5 bg-slate-700 rounded-lg cursor-pointer"
              title={`Volume: ${Math.round((isMuted ? 0 : volume) * 100)}%`}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
