"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import {
  Activity,
  ImageIcon,
  Play,
  Pause,
  RotateCcw,
  Sliders,
  Maximize2,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import WaveSurfer from "wavesurfer.js";
import SpectrogramPlugin from "wavesurfer.js/dist/plugins/spectrogram.esm.js";
import HoverPlugin from "wavesurfer.js/dist/plugins/hover.esm.js";

interface AudioSpectrogramProps {
  embedded?: boolean;
}

export function AudioSpectrogram({ embedded = false }: AudioSpectrogramProps = {}) {
  const { selectedVideoStem, openModal, projectData } = useVideo();
  const wsContainerRef = useRef<HTMLDivElement | null>(null);
  const specContainerRef = useRef<HTMLDivElement | null>(null);
  const wavesurferRef = useRef<WaveSurfer | null>(null);

  const [activeTab, setActiveTab] = useState<"wavesurfer" | "server_image">("wavesurfer");
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [wsError, setWsError] = useState<string | null>(null);
  const [fftSize, setFftSize] = useState<number>(512);
  const [scaleType, setScaleType] = useState<"linear" | "mel" | "logarithmic">("linear");
  const [colorMapType, setColorMapType] = useState<"roseus" | "gray" | "igray">("roseus");
  const [hasImageError, setHasImageError] = useState(false);

  const audioSrc = selectedVideoStem ? api.getAudioStreamUrl(selectedVideoStem) : "";
  const spectrogramUrl = selectedVideoStem ? api.getSpectrogramUrl(selectedVideoStem) : "";

  // Initialize WaveSurfer with SpectrogramPlugin
  useEffect(() => {
    if (!wsContainerRef.current || !specContainerRef.current || !audioSrc) return;

    setIsLoading(true);
    setWsError(null);
    setCurrentTime(0);
    setIsPlaying(false);

    if (wavesurferRef.current) {
      try {
        wavesurferRef.current.destroy();
      } catch (err) {
        console.error("Error destroying previous wavesurfer:", err);
      }
      wavesurferRef.current = null;
    }

    try {
      const ws = WaveSurfer.create({
        container: wsContainerRef.current,
        waveColor: "#1e293b",
        progressColor: "#38bdf8",
        cursorColor: "#ef4444",
        cursorWidth: 2,
        height: 24,
        barWidth: 2,
        barGap: 1,
        normalize: true,
        plugins: [
          SpectrogramPlugin.create({
            container: specContainerRef.current,
            height: 180,
            fftSamples: fftSize,
            scale: scaleType,
            colorMap: colorMapType,
            labels: true,
            labelsBackground: "rgba(9, 13, 22, 0.85)",
            labelsColor: "#f8fafc",
            labelsHzColor: "#38bdf8",
          }),
          HoverPlugin.create({
            lineColor: "rgba(255, 255, 255, 0.5)",
            lineWidth: 1,
            labelBackground: "#020617",
            labelColor: "#f8fafc",
            labelSize: 10,
          }),
        ],
      });

      ws.on("ready", () => {
        setIsLoading(false);
        setDuration(ws.getDuration());
      });

      ws.on("play", () => setIsPlaying(true));
      ws.on("pause", () => setIsPlaying(false));
      ws.on("finish", () => setIsPlaying(false));

      ws.on("timeupdate", (time) => {
        setCurrentTime(time);
      });

      ws.on("error", (err) => {
        console.warn("WaveSurfer Spectrogram audio stream error:", err);
        setIsLoading(false);
        setWsError("Could not decode audio frequency data for spectrogram");
      });

      ws.load(audioSrc);
      wavesurferRef.current = ws;
    } catch (err) {
      console.error("Failed to initialize WaveSurfer Spectrogram:", err);
      setIsLoading(false);
      setWsError("Failed to initialize Spectrogram visualizer");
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
  }, [audioSrc, fftSize, scaleType, colorMapType]);

  const togglePlay = useCallback(() => {
    if (wavesurferRef.current) {
      wavesurferRef.current.playPause();
    }
  }, []);

  const restart = useCallback(() => {
    if (wavesurferRef.current) {
      wavesurferRef.current.seekTo(0);
      setCurrentTime(0);
    }
  }, []);

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    const ms = Math.floor((secs % 1) * 10);
    return `${m}:${s.toString().padStart(2, "0")}.${ms}`;
  };

  // Acoustic metrics from project data
  const audioScene = projectData?.stage2?.audio_scene || (projectData as any)?.audio_scene;
  const snr = audioScene?.metrics?.snr_db;
  const dominantFreq = audioScene?.metrics?.dominant_frequency_hz;
  const spectralCentroid = audioScene?.metrics?.spectral_centroid_hz;

  return (
    <div className={embedded ? "space-y-3 w-full" : "card-white rounded-2xl p-6 space-y-4"}>
      {/* Header Bar */}
      <div className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${embedded ? "pb-1" : "border-b border-slate-200 pb-4"}`}>
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
            <Activity className="w-4 h-4 text-slate-600" />
            <span>Short-Time Fourier Transform (STFT) Spectrogram</span>
          </h3>
        </div>

        {/* View Mode Toggle & FFT Options */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Scale & FFT Controls (When in WaveSurfer mode) */}
          {activeTab === "wavesurfer" && (
            <div className="flex items-center gap-1.5">
              <select
                value={scaleType}
                onChange={(e) => setScaleType(e.target.value as any)}
                className="bg-white border border-slate-200 rounded-lg px-2 py-1 text-[11px] font-bold text-slate-700 shadow-2xs cursor-pointer focus:outline-none"
                title="Frequency Scale Algorithm"
              >
                <option value="linear">Linear (Hz)</option>
                <option value="mel">Mel Scale</option>
                <option value="logarithmic">Logarithmic</option>
              </select>

              <select
                value={fftSize}
                onChange={(e) => setFftSize(Number(e.target.value))}
                className="bg-white border border-slate-200 rounded-lg px-2 py-1 text-[11px] font-bold text-slate-700 shadow-2xs cursor-pointer focus:outline-none"
                title="FFT Window Samples"
              >
                <option value={256}>FFT: 256</option>
                <option value={512}>FFT: 512</option>
                <option value={1024}>FFT: 1024</option>
              </select>
            </div>
          )}
        </div>
      </div>

      {/* Main Spectrogram Display Surface */}
      {activeTab === "wavesurfer" ? (
        <div className="space-y-2">
          {/* Visual Spectrogram Surface */}
          <div className="relative rounded-xl overflow-hidden border border-slate-800 bg-[#090d16] shadow-inner select-none">
            {/* Loading Indicator */}
            {isLoading && (
              <div className="absolute inset-0 z-20 bg-slate-950/80 backdrop-blur-xs flex items-center justify-center gap-2 text-xs font-medium text-slate-300">
                <Activity className="w-4 h-4 animate-spin text-slate-400" />
                <span>Computing Short-Time Fourier Transform frequency spectrum...</span>
              </div>
            )}

            {/* Error fallback */}
            {wsError && !isLoading && (
              <div className="h-44 flex flex-col items-center justify-center text-xs text-slate-400 font-medium space-y-1">
                <span>{wsError}</span>
                <span className="text-[11px] text-slate-500">
                  Switch to &ldquo;Acoustic Heatmap&rdquo; tab or run Stage 1
                </span>
              </div>
            )}

            {/* Empty state */}
            {!audioSrc && (
              <div className="h-44 flex items-center justify-center text-xs text-slate-400">
                Select file or Upload to generate acoustic spectrogram
              </div>
            )}

            {/* Spectrogram Plugin Host Container */}
            <div
              ref={specContainerRef}
              className={`w-full ${wsError ? "hidden" : "block"} cursor-crosshair`}
            />

            {/* Mini scrub tracking bar at bottom */}
            <div
              ref={wsContainerRef}
              className={`w-full bg-[#070b14] border-t border-slate-800/80 ${
                wsError ? "hidden" : "block"
              }`}
            />
          </div>

          {/* Interactive Player Transport Bar */}
          <div className="flex items-center justify-between gap-3 p-2.5 rounded-xl bg-slate-900 text-white shadow-xs">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={togglePlay}
                disabled={!audioSrc || isLoading || !!wsError}
                className="w-8 h-8 rounded-lg bg-white text-slate-900 hover:bg-slate-100 disabled:opacity-40 flex items-center justify-center transition shadow-xs cursor-pointer"
                title={isPlaying ? "Pause" : "Play"}
              >
                {isPlaying ? (
                  <Pause className="w-3.5 h-3.5 fill-slate-950" />
                ) : (
                  <Play className="w-3.5 h-3.5 fill-slate-950 ml-0.5" />
                )}
              </button>

              <button
                type="button"
                onClick={restart}
                disabled={!audioSrc || isLoading || !!wsError}
                className="p-1 text-slate-400 hover:text-white transition cursor-pointer disabled:opacity-30"
                title="Restart"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>

              <span className="font-mono text-xs text-slate-300 ml-1">
                {formatTime(currentTime)} / {formatTime(duration)}
              </span>
            </div>
          </div>
        </div>
      ) : (
        /* Server Generated Static Image View */
        <div className="space-y-3">
          <div
            className="relative rounded-xl overflow-hidden border border-slate-800 bg-[#090d16] group cursor-pointer shadow-inner"
            onClick={() => {
              if (spectrogramUrl && !hasImageError) {
                openModal("image", {
                  src: spectrogramUrl,
                  title: "High-Resolution STFT Audio Spectrogram",
                  desc: `Acoustic frequency spectral density analysis for ${selectedVideoStem}`,
                });
              }
            }}
          >
            {spectrogramUrl && !hasImageError ? (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={spectrogramUrl}
                  alt="High-Res Audio Spectrogram"
                  onError={() => setHasImageError(true)}
                  className="w-full h-44 object-cover object-center filter contrast-125 transition group-hover:scale-[1.01]"
                />
                <div className="absolute inset-0 bg-slate-950/30 opacity-0 group-hover:opacity-100 transition flex items-center justify-center gap-2 text-white text-xs font-semibold">
                  <Maximize2 className="w-4 h-4" />
                  <span>Click to Expand Full-Res Spectrogram</span>
                </div>
              </>
            ) : (
              <div className="h-44 flex flex-col items-center justify-center text-sm text-slate-400 font-medium space-y-2">
                <ImageIcon className="w-6 h-6 text-slate-600" />
                <span>Spectrogram rendering will generate upon Stage 1/2 execution</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Telemetry Metrics Footer */}
      {(snr !== undefined || dominantFreq !== undefined || spectralCentroid !== undefined) && (
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-2 border-t border-slate-100">
          {snr !== undefined && (
            <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block">
                Signal-to-Noise Ratio
              </span>
              <span className="text-sm font-extrabold font-mono text-slate-900">
                {snr.toFixed(1)} dB
              </span>
            </div>
          )}

          {dominantFreq !== undefined && (
            <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block">
                Dominant Frequency
              </span>
              <span className="text-sm font-extrabold font-mono text-slate-900">
                {Math.round(dominantFreq)} Hz
              </span>
            </div>
          )}

          {spectralCentroid !== undefined && (
            <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block">
                Spectral Centroid
              </span>
              <span className="text-sm font-extrabold font-mono text-slate-900">
                {Math.round(spectralCentroid)} Hz
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
