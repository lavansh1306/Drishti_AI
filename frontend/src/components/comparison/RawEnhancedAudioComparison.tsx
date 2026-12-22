"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import {
  Activity,
  FastForward,
  Maximize2,
  Pause,
  Play,
  Rewind,
  RotateCcw,
  Volume2,
  VolumeX,
} from "lucide-react";
import WaveSurfer from "wavesurfer.js";
import TimelinePlugin from "wavesurfer.js/dist/plugins/timeline.esm.js";
import HoverPlugin from "wavesurfer.js/dist/plugins/hover.esm.js";

interface RawEnhancedAudioComparisonProps {
  audioSource: "raw" | "enhanced";
  onAudioSourceChange: (source: "raw" | "enhanced") => void;
  humPresent?: boolean;
  rawSnr?: number;
  enhSnr?: number;
  rawNoiseFloor?: number;
  enhNoiseFloor?: number;
  rawLoudness?: string;
  enhLoudness?: string;
}

export function RawEnhancedAudioComparison({
  audioSource,
  onAudioSourceChange,
  humPresent = false,
  rawSnr,
  enhSnr,
  rawNoiseFloor,
  enhNoiseFloor,
  rawLoudness,
  enhLoudness,
}: RawEnhancedAudioComparisonProps) {
  const { selectedVideoStem, selectedVideo, openModal } = useVideo();

  const rawContainerRef = useRef<HTMLDivElement | null>(null);
  const rawTimelineRef = useRef<HTMLDivElement | null>(null);
  const enhContainerRef = useRef<HTMLDivElement | null>(null);
  const enhTimelineRef = useRef<HTMLDivElement | null>(null);

  const rawWsRef = useRef<WaveSurfer | null>(null);
  const enhWsRef = useRef<WaveSurfer | null>(null);
  const isSyncingSeekRef = useRef(false);
  const activeSourceRef = useRef<"raw" | "enhanced">(audioSource);
  const volumeRef = useRef(0.85);
  const isMutedRef = useRef(false);

  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(0.85);
  const [isMuted, setIsMuted] = useState(false);
  const [rawLoading, setRawLoading] = useState(false);
  const [enhLoading, setEnhLoading] = useState(false);
  const [rawError, setRawError] = useState<string | null>(null);
  const [enhError, setEnhError] = useState<string | null>(null);

  const hasAudio = selectedVideo?.has_audio !== false;
  const rawAudioSrc = selectedVideoStem && hasAudio ? api.getAudioStreamUrl(selectedVideoStem, "raw") : "";
  const enhAudioSrc = selectedVideoStem && hasAudio ? api.getAudioStreamUrl(selectedVideoStem, "enhanced") : "";
  const rawSpectrogramUrl = selectedVideoStem && hasAudio ? api.getSpectrogramUrl(selectedVideoStem, "raw") : "";
  const enhSpectrogramUrl = selectedVideoStem && hasAudio ? api.getSpectrogramUrl(selectedVideoStem, "enhanced") : "";

  const applyChannelVolumes = useCallback((source: "raw" | "enhanced", vol: number, muted: boolean) => {
    const rawWs = rawWsRef.current;
    const enhWs = enhWsRef.current;
    if (rawWs) {
      rawWs.setMuted(muted || source !== "raw");
      rawWs.setVolume(vol);
    }
    if (enhWs) {
      enhWs.setMuted(muted || source !== "enhanced");
      enhWs.setVolume(vol);
    }
  }, []);

  useEffect(() => {
    activeSourceRef.current = audioSource;
    applyChannelVolumes(audioSource, volumeRef.current, isMutedRef.current);
  }, [audioSource, applyChannelVolumes]);

  useEffect(() => {
    volumeRef.current = volume;
    isMutedRef.current = isMuted;
    applyChannelVolumes(activeSourceRef.current, volume, isMuted);
  }, [volume, isMuted, applyChannelVolumes]);

  // Initialize synchronized Raw & Enhanced WaveSurfer instances
  useEffect(() => {
    if (!rawContainerRef.current || !enhContainerRef.current || !rawAudioSrc || !enhAudioSrc) {
      return;
    }

    setRawLoading(true);
    setEnhLoading(true);
    setRawError(null);
    setEnhError(null);
    setCurrentTime(0);
    setDuration(0);
    setIsPlaying(false);

    const createWave = (
      container: HTMLDivElement,
      timelineContainer: HTMLDivElement | null,
      colors: { waveColor: string; progressColor: string; cursorColor: string }
    ) =>
      WaveSurfer.create({
        container,
        waveColor: colors.waveColor,
        progressColor: colors.progressColor,
        cursorColor: colors.cursorColor,
        cursorWidth: 2,
        barWidth: 2,
        barGap: 1,
        barRadius: 2,
        height: 92,
        normalize: true,
        plugins: [
          TimelinePlugin.create({
            container: timelineContainer || undefined,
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

    let rawWs: WaveSurfer | null = null;
    let enhWs: WaveSurfer | null = null;

    try {
      rawWs = createWave(rawContainerRef.current, rawTimelineRef.current, {
        waveColor: "#b45309",
        progressColor: "#fbbf24",
        cursorColor: "#f59e0b",
      });

      enhWs = createWave(enhContainerRef.current, enhTimelineRef.current, {
        waveColor: "#047857",
        progressColor: "#34d399",
        cursorColor: "#10b981",
      });

      rawWsRef.current = rawWs;
      enhWsRef.current = enhWs;

      rawWs.on("ready", () => {
        setRawLoading(false);
        const dur = rawWs?.getDuration() || 0;
        setDuration((prev) => Math.max(prev, dur));
        applyChannelVolumes(activeSourceRef.current, volumeRef.current, isMutedRef.current);
      });

      enhWs.on("ready", () => {
        setEnhLoading(false);
        const dur = enhWs?.getDuration() || 0;
        setDuration((prev) => Math.max(prev, dur));
        applyChannelVolumes(activeSourceRef.current, volumeRef.current, isMutedRef.current);
      });

      rawWs.on("error", () => {
        setRawLoading(false);
        setRawError("Raw audio stream unavailable");
      });

      enhWs.on("error", () => {
        setEnhLoading(false);
        setEnhError("Enhanced audio stream unavailable");
      });

      rawWs.on("play", () => setIsPlaying(true));
      rawWs.on("pause", () => setIsPlaying(false));
      rawWs.on("finish", () => setIsPlaying(false));

      rawWs.on("timeupdate", (t) => {
        setCurrentTime(t);
        if (enhWs && !isSyncingSeekRef.current) {
          const drift = Math.abs(enhWs.getCurrentTime() - t);
          if (drift > 0.12) {
            const dur = enhWs.getDuration() || 1;
            isSyncingSeekRef.current = true;
            enhWs.seekTo(Math.min(1, Math.max(0, t / dur)));
            isSyncingSeekRef.current = false;
          }
        }
      });

      rawWs.on("interaction", () => {
        if (!rawWs || !enhWs || isSyncingSeekRef.current) return;
        const dur = rawWs.getDuration() || 1;
        const pct = Math.min(1, Math.max(0, rawWs.getCurrentTime() / dur));
        isSyncingSeekRef.current = true;
        enhWs.seekTo(pct);
        isSyncingSeekRef.current = false;
      });

      enhWs.on("interaction", () => {
        if (!rawWs || !enhWs || isSyncingSeekRef.current) return;
        const dur = enhWs.getDuration() || 1;
        const pct = Math.min(1, Math.max(0, enhWs.getCurrentTime() / dur));
        isSyncingSeekRef.current = true;
        rawWs.seekTo(pct);
        isSyncingSeekRef.current = false;
      });

      rawWs.load(rawAudioSrc);
      enhWs.load(enhAudioSrc);
    } catch (err) {
      console.error("Failed to initialize Raw/Enhanced WaveSurfer:", err);
      setRawLoading(false);
      setEnhLoading(false);
      setRawError("Could not initialize audio comparison");
      setEnhError("Could not initialize audio comparison");
    }

    return () => {
      try {
        rawWs?.destroy();
      } catch {
        // ignore
      }
      try {
        enhWs?.destroy();
      } catch {
        // ignore
      }
      rawWsRef.current = null;
      enhWsRef.current = null;
    };
  }, [rawAudioSrc, enhAudioSrc, applyChannelVolumes]);

  const togglePlay = useCallback(() => {
    const rawWs = rawWsRef.current;
    const enhWs = enhWsRef.current;
    if (!rawWs && !enhWs) return;

    const currentlyPlaying = rawWs?.isPlaying() || enhWs?.isPlaying();
    if (currentlyPlaying) {
      rawWs?.pause();
      enhWs?.pause();
      setIsPlaying(false);
    } else {
      if (rawWs && enhWs) {
        const target = rawWs.getCurrentTime();
        const enhDur = enhWs.getDuration() || 1;
        enhWs.seekTo(Math.min(1, Math.max(0, target / enhDur)));
      }
      rawWs?.play().catch(() => {});
      enhWs?.play().catch(() => {});
      setIsPlaying(true);
    }
  }, []);

  const skipTime = useCallback((delta: number) => {
    const rawWs = rawWsRef.current;
    const enhWs = enhWsRef.current;
    const base = rawWs || enhWs;
    if (!base) return;
    const dur = base.getDuration() || 1;
    const target = Math.max(0, Math.min(dur, base.getCurrentTime() + delta));
    const pct = target / dur;
    rawWs?.seekTo(pct);
    enhWs?.seekTo(pct);
    setCurrentTime(target);
  }, []);

  const restartAudio = useCallback(() => {
    rawWsRef.current?.seekTo(0);
    enhWsRef.current?.seekTo(0);
    setCurrentTime(0);
  }, []);

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    const ms = Math.floor((secs % 1) * 10);
    return `${m}:${s.toString().padStart(2, "0")}.${ms}`;
  };

  if (!hasAudio) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-6 text-center space-y-2">
        <VolumeX className="w-8 h-8 text-slate-300 mx-auto" />
        <h3 className="text-sm font-bold text-slate-800">No Audio Track Present</h3>
        <p className="text-xs text-slate-500">
          This media stream does not contain an audio channel for Raw vs Enhanced acoustic comparison.
        </p>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-5">
      {/* Section Header & A/B Monitor Selector */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Volume2 className="w-5 h-5 text-slate-700" />
            <span>Audio Comparison: Raw vs Enhanced Audio</span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Synchronized dual-waveform playback and STFT frequency inspection — toggle A/B live at any timestamp
          </p>
        </div>

        <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl text-xs font-bold self-start sm:self-auto">
          <button
            type="button"
            onClick={() => onAudioSourceChange("raw")}
            className={`px-3 py-1.5 rounded-lg transition cursor-pointer flex items-center gap-1.5 ${
              audioSource === "raw"
                ? "bg-amber-500 text-slate-950 shadow-2xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <span className="w-2 h-2 rounded-full bg-current opacity-80" />
            <span>A · Listen Raw</span>
          </button>
          <button
            type="button"
            onClick={() => onAudioSourceChange("enhanced")}
            className={`px-3 py-1.5 rounded-lg transition cursor-pointer flex items-center gap-1.5 ${
              audioSource === "enhanced"
                ? "bg-emerald-600 text-white shadow-2xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <span className="w-2 h-2 rounded-full bg-current opacity-80" />
            <span>B · Listen Enhanced</span>
          </button>
        </div>
      </div>

      {/* Side-by-Side Raw vs Enhanced Audio Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* A: Raw Audio */}
        <div
          className={`rounded-2xl border p-4 space-y-3 transition ${
            audioSource === "raw"
              ? "border-amber-400 bg-amber-50/25 ring-2 ring-amber-400/20"
              : "border-slate-200 bg-slate-50/50"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Badge className="bg-amber-100 text-amber-900 border border-amber-300 text-[10px] font-extrabold font-mono">
                A · RAW AUDIO
              </Badge>
              {audioSource === "raw" && (
                <span className="text-[10px] font-bold text-amber-700 uppercase tracking-wider">
                  Active Monitor
                </span>
              )}
            </div>
            <div className="flex items-center gap-2 text-[11px] font-mono text-slate-600">
              {rawSnr !== undefined && <span>SNR {rawSnr} dB</span>}
              {rawNoiseFloor !== undefined && <span>· Floor {rawNoiseFloor} dBFS</span>}
              {rawLoudness && <span>· {rawLoudness}</span>}
            </div>
          </div>

          {/* Raw Waveform */}
          <div className="relative rounded-xl overflow-hidden border border-slate-800 bg-[#090d16] shadow-inner">
            {rawLoading && (
              <div className="absolute inset-0 z-20 bg-slate-950/80 backdrop-blur-xs flex items-center justify-center gap-2 text-xs text-slate-300">
                <Activity className="w-4 h-4 animate-spin text-amber-400" />
                <span>Decoding raw audio...</span>
              </div>
            )}
            {rawError && !rawLoading && (
              <div className="h-24 flex items-center justify-center text-xs text-slate-400">
                {rawError}
              </div>
            )}
            <div ref={rawContainerRef} className={`w-full ${rawError ? "hidden" : "block"} cursor-pointer`} />
            <div
              ref={rawTimelineRef}
              className={`w-full bg-[#070a12] border-t border-slate-800/80 ${rawError ? "hidden" : "block"}`}
            />
          </div>

          {/* Raw STFT Spectrogram */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-bold text-slate-600">Raw STFT Spectrogram</span>
              {humPresent && (
                <span className="text-[10px] font-mono font-bold text-amber-700 bg-amber-100 px-1.5 py-0.5 rounded">
                  50 Hz Mains Hum Detected
                </span>
              )}
            </div>
            <div
              className="h-28 bg-slate-900 rounded-xl border border-slate-300 relative overflow-hidden flex items-center justify-center group cursor-pointer"
              onClick={() => {
                if (rawSpectrogramUrl) {
                  openModal("image", {
                    src: rawSpectrogramUrl,
                    title: "Raw Audio STFT Spectrogram",
                    desc: "Unfiltered frequency distribution showing acoustic noise floor and mains hum",
                  });
                }
              }}
              title="Click to expand full resolution raw spectrogram"
            >
              {rawSpectrogramUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={rawSpectrogramUrl}
                  alt="Raw Audio STFT Spectrogram"
                  className="w-full h-full object-cover transition group-hover:scale-105"
                />
              ) : (
                <span className="text-xs text-slate-400">Raw spectrogram unavailable</span>
              )}
              {rawSpectrogramUrl && (
                <span className="absolute top-2 right-2 p-1 rounded bg-black/65 text-white opacity-0 group-hover:opacity-100 transition">
                  <Maximize2 className="w-3.5 h-3.5" />
                </span>
              )}
            </div>
          </div>
        </div>

        {/* B: Enhanced Audio */}
        <div
          className={`rounded-2xl border p-4 space-y-3 transition ${
            audioSource === "enhanced"
              ? "border-emerald-500 bg-emerald-50/25 ring-2 ring-emerald-500/20"
              : "border-slate-200 bg-slate-50/50"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Badge className="bg-emerald-100 text-emerald-900 border border-emerald-300 text-[10px] font-extrabold font-mono">
                B · ENHANCED AUDIO
              </Badge>
              {audioSource === "enhanced" && (
                <span className="text-[10px] font-bold text-emerald-700 uppercase tracking-wider">
                  Active Monitor
                </span>
              )}
            </div>
            <div className="flex items-center gap-2 text-[11px] font-mono text-emerald-700 font-semibold">
              {enhSnr !== undefined && <span>SNR {enhSnr} dB</span>}
              {enhNoiseFloor !== undefined && <span>· Floor {enhNoiseFloor} dBFS</span>}
              {enhLoudness && <span>· {enhLoudness}</span>}
            </div>
          </div>

          {/* Enhanced Waveform */}
          <div className="relative rounded-xl overflow-hidden border border-slate-800 bg-[#090d16] shadow-inner">
            {enhLoading && (
              <div className="absolute inset-0 z-20 bg-slate-950/80 backdrop-blur-xs flex items-center justify-center gap-2 text-xs text-slate-300">
                <Activity className="w-4 h-4 animate-spin text-emerald-400" />
                <span>Decoding enhanced audio...</span>
              </div>
            )}
            {enhError && !enhLoading && (
              <div className="h-24 flex items-center justify-center text-xs text-slate-400">
                {enhError}
              </div>
            )}
            <div ref={enhContainerRef} className={`w-full ${enhError ? "hidden" : "block"} cursor-pointer`} />
            <div
              ref={enhTimelineRef}
              className={`w-full bg-[#070a12] border-t border-slate-800/80 ${enhError ? "hidden" : "block"}`}
            />
          </div>

          {/* Enhanced STFT Spectrogram */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-bold text-emerald-800">Enhanced STFT Spectrogram</span>
              <span className="text-[10px] font-mono font-bold text-emerald-700 bg-emerald-100 px-1.5 py-0.5 rounded">
                Notch + Denoise + EBU R128
              </span>
            </div>
            <div
              className="h-28 bg-slate-900 rounded-xl border border-slate-300 relative overflow-hidden flex items-center justify-center group cursor-pointer"
              onClick={() => {
                if (enhSpectrogramUrl) {
                  openModal("image", {
                    src: enhSpectrogramUrl,
                    title: "Enhanced Audio STFT Spectrogram",
                    desc: "Post-remediation frequency distribution after notch filtering, STFT denoising, and loudness normalization",
                  });
                }
              }}
              title="Click to expand full resolution enhanced spectrogram"
            >
              {enhSpectrogramUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={enhSpectrogramUrl}
                  alt="Enhanced Audio STFT Spectrogram"
                  className="w-full h-full object-cover transition group-hover:scale-105"
                />
              ) : (
                <span className="text-xs text-slate-400">Enhanced spectrogram unavailable</span>
              )}
              {enhSpectrogramUrl && (
                <span className="absolute top-2 right-2 p-1 rounded bg-black/65 text-white opacity-0 group-hover:opacity-100 transition">
                  <Maximize2 className="w-3.5 h-3.5" />
                </span>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Synchronized Audio Transport Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-xl bg-slate-900 text-white shadow-xs">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={togglePlay}
            disabled={(!rawAudioSrc && !enhAudioSrc) || (rawLoading && enhLoading)}
            className="w-8 h-8 rounded-lg bg-white text-slate-900 hover:bg-slate-100 disabled:opacity-40 flex items-center justify-center transition shadow-xs cursor-pointer"
            title={isPlaying ? "Pause synchronized audio" : "Play synchronized audio"}
            aria-label={isPlaying ? "Pause synchronized audio" : "Play synchronized audio"}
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
            disabled={!rawAudioSrc && !enhAudioSrc}
            className="p-1.5 text-slate-400 hover:text-white disabled:opacity-30 transition cursor-pointer"
            title="Rewind 5s"
          >
            <Rewind className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={() => skipTime(5)}
            disabled={!rawAudioSrc && !enhAudioSrc}
            className="p-1.5 text-slate-400 hover:text-white disabled:opacity-30 transition cursor-pointer"
            title="Forward 5s"
          >
            <FastForward className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={restartAudio}
            disabled={!rawAudioSrc && !enhAudioSrc}
            className="p-1.5 text-slate-400 hover:text-white disabled:opacity-30 transition cursor-pointer"
            title="Restart"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
        </div>

        <div className="font-mono text-xs text-slate-300 font-semibold flex items-center gap-2">
          <span>{formatTime(currentTime)}</span>
          <span className="text-slate-500">/</span>
          <span className="text-slate-400">{formatTime(duration)}</span>
          <span className="hidden md:inline-block text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 ml-2">
            Monitoring: {audioSource === "raw" ? "A · Raw Audio" : "B · Enhanced Audio"}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setIsMuted((prev) => !prev)}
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
            onChange={(e) => {
              const v = parseFloat(e.target.value);
              setVolume(v);
              if (v > 0 && isMuted) setIsMuted(false);
            }}
            aria-label="Audio comparison volume"
            className="w-20 accent-emerald-400 h-1.5 bg-slate-700 rounded-lg cursor-pointer"
          />
        </div>
      </div>
    </div>
  );
}
