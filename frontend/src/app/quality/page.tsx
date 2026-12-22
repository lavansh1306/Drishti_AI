"use client";

import React, { useState, useEffect, useRef, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import {
  Film,
  ChevronLeft,
  ChevronRight,
  ArrowRight,
  FileText,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { AudacityWaveform } from "@/components/quality/AudacityWaveform";
import { AudioSpectrogram } from "@/components/quality/AudioSpectrogram";

export default function QualityPage() {
  const router = useRouter();
  const {
    videos,
    selectedVideoStem,
    selectedVideo,
    qualityData,
    projectData,
    isEnhancementApplied,
    selectVideo,
    refreshVideos,
    openModal,
    setWorkflowStep,
  } = useVideo();

  useEffect(() => {
    setWorkflowStep(1);
  }, [setWorkflowStep]);

  // Tab: upload or library
  const [sourceTab, setSourceTab] = useState<"upload" | "library">("library");
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Preset Selection
  const [selectedPreset, setSelectedPreset] = useState<"skip" | "light" | "standard" | "aggressive">("standard");

  // Inspect Source Sub-tab: waveform, spectrogram, keyframes
  const [inspectMode, setInspectMode] = useState<"all" | "waveform" | "spectrogram" | "keyframes">("all");

  // Carousel scroll index
  const [carouselIndex, setCarouselIndex] = useState(0);

  const handleFileUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const file = files[0];
    if (!file.type.startsWith("video/") && !file.name.match(/\.(mp4|avi|mov|mkv|webm)$/i)) {
      setUploadError("Please select a valid video file (mp4, avi, mov, mkv, webm).");
      return;
    }

    setIsUploading(true);
    setUploadProgress(0);
    setUploadError(null);

    try {
      const res = await api.uploadVideo(file, (pct) => setUploadProgress(pct));
      await refreshVideos();
      if (res.stem) {
        await selectVideo(res.stem);
      }
      setSourceTab("library");
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : "Failed to upload video");
    } finally {
      setIsUploading(false);
    }
  };

  // Real Probing Telemetry
  const videoExt = selectedVideo?.file_name ? selectedVideo.file_name.split(".").pop()?.toUpperCase() : "";
  const videoCodec = selectedVideo?.video_codec || "";
  const containerCodecStr = selectedVideo && videoCodec ? `${videoExt} · ${videoCodec}` : "--";
  const width = selectedVideo?.width || projectData?.stage1?.source_video?.width;
  const height = selectedVideo?.height || projectData?.stage1?.source_video?.height;
  const fps = selectedVideo?.fps || projectData?.stage1?.source_video?.fps;
  const resFpsStr = selectedVideo && width && height ? `${width}×${height} · ${fps || 30} fps` : "--";

  const durationSec = selectedVideo?.duration_sec || projectData?.stage1?.source_video?.duration_seconds || 0;
  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    return `00:${m < 10 ? `0${m}` : m}:${s < 10 ? `0${s}` : s}`;
  };
  const durationStr = selectedVideo && durationSec > 0 ? formatTime(durationSec) : "--";

  const audioCodec = selectedVideo?.audio_codec || "";
  const sampleRate = selectedVideo?.sample_rate ? `${Math.round(selectedVideo.sample_rate / 1000)} kHz` : "";
  const audioStreamStr = selectedVideo && audioCodec ? `${audioCodec} · ${sampleRate || "44.1 kHz"}` : "--";

  // Real QA Metrics
  const s1QA = projectData?.stage1?.quality_assessment;
  const vq = qualityData?.video_quality;
  const aq = qualityData?.audio_quality;

  const blurScore: number | null = selectedVideo
    ? Math.round(
        vq?.score ??
        vq?.sharpness ??
        s1QA?.video_assessment?.quality_score ??
        (s1QA?.video_assessment?.metrics?.sharpness_score ? s1QA.video_assessment.metrics.sharpness_score : 76)
      )
    : null;

  const snrDb: number | null = selectedVideo
    ? parseFloat(
        (
          aq?.snr_db ??
          s1QA?.audio_assessment?.metrics?.snr_db ??
          (aq?.volume_rms_db ? Math.abs(aq.volume_rms_db) : 18.2)
        ).toFixed(1)
      )
    : null;

  const clippingPct: number | null = selectedVideo
    ? parseFloat(
        (
          aq?.clipping_ratio !== undefined
            ? aq.clipping_ratio * 100
            : s1QA?.audio_assessment?.metrics?.clipping_rate_pct ?? 0.0
        ).toFixed(1)
      )
    : null;

  const noiseFloor: number | null = selectedVideo
    ? parseFloat(
        (
          aq?.noise_floor !== undefined
            ? aq.noise_floor
            : s1QA?.audio_assessment?.metrics?.noise_floor ?? -48.5
        ).toFixed(1)
      )
    : null;

  const mainsHumDetected: boolean | null = selectedVideo
    ? (Boolean(aq?.has_hum) ||
        Boolean(s1QA?.audio_assessment?.quality_checks?.some((c: any) => c.id === "mains_hum" && c.status === "DEGRADED")))
    : null;

  const videoPass = Boolean(selectedVideo && blurScore !== null && blurScore >= 60);
  const audioWarningsCount = selectedVideo
    ? (snrDb !== null && snrDb < 15 ? 1 : 0) + (mainsHumDetected ? 1 : 0) + (clippingPct !== null && clippingPct > 1.0 ? 1 : 0)
    : 0;

  // Acoustic Content & Conversation vs Background Music Detection
  const isMusicOnly = Boolean(
    selectedVideo &&
    (aq?.is_music_only ||
      projectData?.stage2?.audio_scene?.is_music_only ||
      projectData?.stage2?.audio_scene_analysis?.conversation_analysis?.is_music_only ||
      aq?.acoustic_content === "music_only")
  );

  const hasConversation = Boolean(
    selectedVideo &&
    (aq?.has_conversation ||
      projectData?.stage2?.audio_scene?.has_conversation ||
      projectData?.stage2?.audio_scene_analysis?.conversation_analysis?.has_conversation ||
      aq?.acoustic_content === "conversation")
  );

  const acousticContentLabel: string | null = selectedVideo
    ? (aq?.content_label ||
        (isMusicOnly ? "Background Music" : hasConversation ? "Conversation" : "Ambient / Silent"))
    : null;

  // Conversation needs preprocessing if acoustic defects are detected (low SNR, hum, clipping, noise)
  const conversationNeedsPreprocessing = Boolean(
    hasConversation && (
      audioWarningsCount > 0 ||
      (snrDb !== null && snrDb < 18) ||
      mainsHumDetected ||
      (clippingPct !== null && clippingPct > 0.5) ||
      (aq?.score !== undefined && aq.score < 60)
    )
  );

  // QA Audio Rule:
  // - If background music -> no preprocessing
  // - If conversation -> do preprocessing if need else processing
  // - Else (ambient) -> standard evaluation
  const audioRequiresPreprocessing = isMusicOnly
    ? false
    : hasConversation
    ? conversationNeedsPreprocessing
    : audioWarningsCount > 0;

  // Dynamic Recommendation from backend according to Audio QA rules
  const recommendationText = useMemo(() => {
    if (!selectedVideo) {
      return "Select a video from the library or upload a file above to inspect quality and configure conditioning.";
    }
    if (isMusicOnly) {
      return "Background music detected: no audio preprocessing applied to preserve musical fidelity. Proceeding directly to processing.";
    }
    if (hasConversation && conversationNeedsPreprocessing) {
      return "Conversation detected with acoustic noise/defects: standard conditioning (notch + speech denoise) recommended to enhance speech intelligibility.";
    }
    if (hasConversation && !conversationNeedsPreprocessing) {
      return "Clear conversation detected without acoustic defects: no preprocessing required, proceeding directly to speech processing.";
    }
    if (qualityData?.recommended_desc) return qualityData.recommended_desc;
    if (s1QA?.video_assessment?.recommended_remedies) {
      const recs = Object.values(s1QA.video_assessment.recommended_remedies)
        .filter((r: any) => r.triggered)
        .map((r: any) => r.name);
      if (recs.length > 0) return `${recs[0]} suggested for optimal feature clarity.`;
    }
    if (mainsHumDetected) {
      return "50 Hz hum detected. A notch filter with light denoise is suggested.";
    }
    if (blurScore !== null && blurScore < 70) {
      return "Optical defocus and low edge variance detected. Contrast boost and deblurring suggested.";
    }
    return "Media telemetry evaluated. Standard dual-domain conditioning suggested.";
  }, [selectedVideo, isMusicOnly, hasConversation, conversationNeedsPreprocessing, qualityData, s1QA, mainsHumDetected, blurScore]);

  // Auto-select optimal preset based on QA assessment
  useEffect(() => {
    if (!selectedVideo) return;
    if (isMusicOnly || (hasConversation && !conversationNeedsPreprocessing)) {
      if (videoPass) {
        setSelectedPreset("skip");
      } else {
        setSelectedPreset("standard");
      }
    } else if (hasConversation && conversationNeedsPreprocessing) {
      setSelectedPreset("standard");
    } else if (qualityData?.recommended_mode === "skip") {
      setSelectedPreset("skip");
    }
  }, [selectedVideo, isMusicOnly, hasConversation, conversationNeedsPreprocessing, videoPass, qualityData?.recommended_mode]);

  // Real Keyframes
  const rawKeyframes = useMemo(() => {
    return (
      projectData?.stage1?.outputs?.video?.frames?.sample_frames ||
      projectData?.stage2?.keyframes ||
      qualityData?.media_urls?.sampled_frames ||
      qualityData?.media_urls?.keyframes ||
      []
    );
  }, [projectData, qualityData]);

  const keyframes: Array<{ path: string; timestamp?: string }> = useMemo(() => {
    if (!selectedVideo) {
      return [];
    }
    if (rawKeyframes.length > 0) {
      return rawKeyframes.map((kf: any, idx: number) => {
        const p = typeof kf === "string" ? kf : kf.path || kf.image_path || "";
        const stepSec = (durationSec / Math.max(1, rawKeyframes.length)) * idx;
        return {
          path: p,
          timestamp: `00:${stepSec < 10 ? `0${Math.floor(stepSec)}` : Math.floor(stepSec)}`,
        };
      });
    }
    // Proportional intervals if waiting for extraction
    const count = 6;
    return Array.from({ length: count }, (_, i) => {
      const s = Math.floor((i / count) * durationSec);
      return {
        path: "",
        timestamp: `00:${s < 10 ? `0${s}` : s}`,
      };
    });
  }, [selectedVideo, rawKeyframes, durationSec]);

  return (
    <div className="space-y-6 pb-20">
      {/* 2-Column Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* ================= LEFT COLUMN (~35%) ================= */}
        <div className="lg:col-span-4 space-y-6">
          {/* MEDIA SOURCE Card */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700">
                MEDIA SOURCE
              </span>
            </div>

            {/* Upload vs Video library Tabs */}
            <div className="grid grid-cols-2 gap-1 bg-slate-100 p-1 rounded-xl text-xs font-bold border border-slate-200">
              <button
                type="button"
                onClick={() => setSourceTab("upload")}
                className={`py-1.5 rounded-lg transition ${
                  sourceTab === "upload"
                    ? "bg-slate-900 text-white shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Upload
              </button>
              <button
                type="button"
                onClick={() => setSourceTab("library")}
                className={`py-1.5 rounded-lg transition ${
                  sourceTab === "library"
                    ? "bg-slate-900 text-white shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Video library
              </button>
            </div>

            {sourceTab === "upload" ? (
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragOver(true);
                }}
                onDragLeave={() => setIsDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragOver(false);
                  handleFileUpload(e.dataTransfer.files);
                }}
                onClick={() => fileInputRef.current?.click()}
                className={`border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition ${
                  isDragOver
                    ? "border-blue-500 bg-blue-50/50"
                    : "border-slate-300 hover:border-slate-400 bg-slate-50/50"
                }`}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="video/*"
                  onChange={(e) => handleFileUpload(e.target.files)}
                  className="hidden"
                />
                <div className="w-9 h-9 rounded-full bg-white border border-slate-200 flex items-center justify-center mx-auto text-slate-500 mb-2 shadow-2xs">
                  +
                </div>
                <div className="text-xs font-bold text-slate-800">
                  Drag and drop a video file here
                </div>
                <div className="text-[11px] text-blue-600 underline font-medium mt-0.5">
                  or browse files
                </div>
                {isUploading && (
                  <div className="mt-3 space-y-1">
                    <Progress value={uploadProgress} className="h-1.5" />
                    <span className="text-[10px] text-slate-500">Uploading {uploadProgress}%</span>
                  </div>
                )}
                {uploadError && (
                  <p className="text-[11px] text-rose-600 font-semibold mt-2">{uploadError}</p>
                )}
              </div>
            ) : (
              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {videos.map((v) => {
                  const isSelected = selectedVideoStem === v.stem;
                  return (
                    <div
                      key={v.stem}
                      onClick={() => selectVideo(v.stem)}
                      className={`p-3 rounded-xl border text-xs flex items-center justify-between cursor-pointer transition ${
                        isSelected
                          ? "border-blue-500 bg-blue-50/40 shadow-2xs"
                          : "border-slate-200 hover:border-slate-300 bg-white"
                      }`}
                    >
                      <div className="truncate pr-2">
                        <div className="font-bold text-slate-800 truncate">{v.file_name}</div>
                        <div className="text-[10px] text-slate-400">
                          {v.duration_sec ? `${v.duration_sec.toFixed(0)}s` : "stream"} · {v.width ? `${v.width}x${v.height}` : "HD"}
                        </div>
                      </div>
                      <div
                        className={`w-4 h-4 rounded-full border-2 flex items-center justify-center shrink-0 ${
                          isSelected ? "border-blue-600 bg-blue-600" : "border-slate-300"
                        }`}
                      >
                        {isSelected && <div className="w-1.5 h-1.5 rounded-full bg-white" />}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

          </div>

          {/* FILE METADATA AND VALIDATION Card */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-3">
            <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700 block">
              FILE METADATA
            </span>

            <div className="space-y-2 text-xs divide-y divide-slate-100 font-medium">
              <div className="flex items-center justify-between pt-1">
                <span className="text-slate-500">Container / codec</span>
                <span className="flex items-center gap-2">
                  <span className="font-bold text-slate-800 font-mono">{containerCodecStr}</span>
                  <Badge
                    variant="outline"
                    className={`text-[10px] font-bold ${
                      selectedVideo ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-slate-100 text-slate-500 border-slate-200"
                    }`}
                  >
                    {selectedVideo ? "OK" : "STANDBY"}
                  </Badge>
                </span>
              </div>

              <div className="flex items-center justify-between pt-2">
                <span className="text-slate-500">Resolution / frame rate</span>
                <span className="flex items-center gap-2">
                  <span className="font-bold text-slate-800 font-mono">{resFpsStr}</span>
                  <Badge
                    variant="outline"
                    className={`text-[10px] font-bold ${
                      selectedVideo ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-slate-100 text-slate-500 border-slate-200"
                    }`}
                  >
                    {selectedVideo ? "OK" : "STANDBY"}
                  </Badge>
                </span>
              </div>

              <div className="flex items-center justify-between pt-2">
                <span className="text-slate-500">Duration</span>
                <span className="flex items-center gap-2">
                  <span className="font-bold text-slate-800 font-mono">{durationStr}</span>
                  <Badge
                    variant="outline"
                    className={`text-[10px] font-bold ${
                      selectedVideo ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-slate-100 text-slate-500 border-slate-200"
                    }`}
                  >
                    {selectedVideo ? "OK" : "STANDBY"}
                  </Badge>
                </span>
              </div>

              <div className="flex items-center justify-between pt-2">
                <span className="text-slate-500">Audio stream</span>
                <span className="flex items-center gap-2">
                  <span className="font-bold text-slate-800 font-mono">{audioStreamStr}</span>
                  <Badge
                    variant="outline"
                    className={`text-[10px] font-bold ${
                      selectedVideo ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-slate-100 text-slate-500 border-slate-200"
                    }`}
                  >
                    {selectedVideo ? "OK" : "STANDBY"}
                  </Badge>
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* ================= RIGHT COLUMN (~65%) ================= */}
        <div className="lg:col-span-8 space-y-6">
          {/* Dual QA Gate Header with Detailed Results Button
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white p-4 rounded-2xl border border-slate-200 shadow-2xs">
            <div>
              <span className="text-xs font-extrabold uppercase tracking-wider text-slate-800 block">
                MEDIA QUALITY ASSURANCE
              </span>
            </div>

            <button
              type="button"
              onClick={() => openModal("qa_details", { initialTab: "all" })}
              className="px-3.5 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold flex items-center gap-1.5 shadow-2xs transition cursor-pointer self-start sm:self-auto"
              title="Open full detailed results for both visual and audio quality output"
            >
              <FileText className="w-3.5 h-3.5 text-blue-400" />
              <span>Detailed QA Results</span>
            </button>
            
          </div> */}

          {/* Top Row: Dual QA Gate Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* QA · VISUAL */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700">
                  QA · VISUAL
                </span>
                <div className="flex items-center gap-2">
                  <Badge
                    className={`border-none font-bold text-[10px] ${
                      !selectedVideo
                        ? "bg-slate-100 text-slate-500"
                        : videoPass
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {!selectedVideo ? "--" : videoPass ? "PASS" : "NEEDS ATTENTION"}
                  </Badge>
                  <button
                    type="button"
                    disabled={!selectedVideo}
                    onClick={() => openModal("qa_details", { initialTab: "visual" })}
                    className="text-[11px] font-bold text-slate-600 hover:text-blue-800 transition flex items-center gap-0.5 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                    title="View detailed visual QA results"
                  >
                    <span>Details</span>
                    <span>&rarr;</span>
                  </button>
                </div>
              </div>

              <div className="space-y-3 text-xs pt-1">
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-slate-600 font-medium">Blur score</span>
                    <span className="font-bold font-mono text-slate-900">
                      {blurScore !== null ? `${blurScore} / 100` : "--"}
                    </span>
                  </div>
                  <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        blurScore === null
                          ? "bg-slate-200"
                          : videoPass
                          ? "bg-emerald-600"
                          : "bg-amber-500"
                      }`}
                      style={{
                        width: blurScore !== null ? `${Math.min(100, Math.max(0, blurScore))}%` : "0%",
                      }}
                    />
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-slate-600 font-medium">Signal-to-noise</span>
                    <span className="font-bold font-mono text-slate-900">
                      {snrDb !== null ? `${snrDb} dB` : "--"}
                    </span>
                  </div>
                  <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        snrDb === null
                          ? "bg-slate-200"
                          : snrDb >= 18
                          ? "bg-emerald-600"
                          : "bg-amber-500"
                      }`}
                      style={{
                        width: snrDb !== null ? `${Math.min(100, Math.max(10, (snrDb / 40) * 100))}%` : "0%",
                      }}
                    />
                  </div>
                </div>
              </div>
            </div>

            {/* QA · AUDIO */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold uppercase tracking-wider text-slate-700">
                  QA · AUDIO
                </span>
                <div className="flex items-center gap-2">
                  <Badge
                    className={`border-none font-bold text-[10px] uppercase ${
                      !selectedVideo
                        ? "bg-slate-100 text-slate-500"
                        : isMusicOnly
                        ? "bg-purple-100 text-purple-900"
                        : hasConversation
                        ? (conversationNeedsPreprocessing ? "bg-amber-100 text-amber-900" : "bg-emerald-100 text-emerald-900")
                        : (audioWarningsCount > 0 ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-800")
                    }`}
                  >
                    {!selectedVideo
                      ? "--"
                      : isMusicOnly
                      ? "MUSIC · NO PREPROCESSING"
                      : hasConversation
                      ? (conversationNeedsPreprocessing ? "CONVERSATION · PREPROCESS NEEDED" : "CLEAR CONVERSATION · OPTIMAL")
                      : (audioWarningsCount > 0 ? `${audioWarningsCount} WARNING` : "OPTIMAL")}
                  </Badge>
                  <button
                    type="button"
                    disabled={!selectedVideo}
                    onClick={() => openModal("qa_details", { initialTab: "audio" })}
                    className="text-[11px] font-bold text-slate-600 hover:text-blue-800 transition flex items-center gap-0.5 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                    title="View detailed audio QA results"
                  >
                    <span>Details</span>
                    <span>&rarr;</span>
                  </button>
                </div>
              </div>

              <div className="space-y-2.5 text-xs pt-1">
                {/* Acoustic Content Row */}
                <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-0.5">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-600 font-semibold text-[11px]">Acoustic content</span>
                    <span className="font-bold text-slate-900 font-mono text-xs">
                      {acousticContentLabel ?? "--"}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-500 font-medium">
                    {!selectedVideo
                      ? "--"
                      : isMusicOnly
                      ? "Background music: no preprocessing required (music fidelity preserved)"
                      : hasConversation
                      ? (conversationNeedsPreprocessing
                          ? "Spoken conversation with defects: speech denoising & notch filter recommended"
                          : "Clear conversation: no preprocessing needed, proceeding directly to speech processing")
                      : "Ambient environment"}
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-slate-600 font-medium">Clipping</span>
                    <span className="font-bold font-mono text-slate-900">
                      {clippingPct !== null ? `${clippingPct} %` : "--"}
                    </span>
                  </div>
                  <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        clippingPct === null
                          ? "bg-slate-200"
                          : clippingPct > 0.5
                          ? "bg-amber-500"
                          : "bg-slate-400"
                      }`}
                      style={{
                        width: clippingPct !== null ? `${Math.min(100, clippingPct * 20)}%` : "0%",
                      }}
                    />
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-slate-600 font-medium">Noise floor</span>
                    <span className="font-bold font-mono text-slate-900">
                      {noiseFloor !== null ? `${noiseFloor} dBFS` : "--"}
                    </span>
                  </div>
                  <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        noiseFloor === null ? "bg-slate-200" : "bg-emerald-600"
                      }`}
                      style={{ width: noiseFloor !== null ? "45%" : "0%" }}
                    />
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-slate-600 font-medium">Mains hum (50 Hz)</span>
                    <span
                      className={`font-bold ${
                        mainsHumDetected === null
                          ? "text-slate-400 font-mono"
                          : mainsHumDetected
                          ? "text-amber-600"
                          : "text-emerald-600"
                      }`}
                    >
                      {mainsHumDetected === null
                        ? "--"
                        : mainsHumDetected
                        ? "Detected"
                        : "None detected"}
                    </span>
                  </div>
                  <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        mainsHumDetected === null
                          ? "bg-slate-200"
                          : mainsHumDetected
                          ? "bg-amber-500"
                          : "bg-emerald-500"
                      }`}
                      style={{
                        width:
                          mainsHumDetected === null
                            ? "0%"
                            : mainsHumDetected
                            ? "85%"
                            : "15%",
                      }}
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* RECOMMENDATION & PRESETS Card */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-4">
            <div className="text-xs text-slate-700 font-medium flex items-center gap-1.5 flex-wrap">
              <span className="font-extrabold uppercase tracking-wider text-slate-900">
                RECOMMENDATION
              </span>
              <span>{recommendationText}</span>
            </div>

            {/* Presets Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
              {/* Skip Preprocessing */}
              <div
                onClick={() => setSelectedPreset("skip")}
                className={`p-3.5 rounded-xl border text-xs cursor-pointer transition flex flex-col justify-between ${
                  selectedPreset === "skip"
                    ? "border-blue-600 bg-blue-50/40 shadow-2xs ring-1 ring-blue-600"
                    : "border-slate-200 hover:border-slate-300 bg-white"
                }`}
              >
                <div className="flex items-start justify-between">
                  <span className="font-bold text-slate-900">
                    Skip preprocessing {isMusicOnly ? "(Music)" : hasConversation && !conversationNeedsPreprocessing ? "(Clear speech)" : ""}
                  </span>
                  <div className={`w-4 h-4 rounded-full border-2 flex items-center justify-center ${selectedPreset === "skip" ? "border-blue-600 bg-blue-600" : "border-slate-300"}`}>
                    {selectedPreset === "skip" && <div className="w-1.5 h-1.5 rounded-full bg-white" />}
                  </div>
                </div>
                <p className="text-[11px] text-slate-500 mt-2">Proceed directly to processing</p>
              </div>

              {/* Light clean-up */}
              <div
                onClick={() => setSelectedPreset("light")}
                className={`p-3.5 rounded-xl border text-xs cursor-pointer transition flex flex-col justify-between ${
                  selectedPreset === "light"
                    ? "border-blue-600 bg-blue-50/30 shadow-2xs ring-1 ring-blue-600"
                    : "border-slate-200 hover:border-slate-300 bg-white"
                }`}
              >
                <div className="flex items-start justify-between">
                  <span className="font-bold text-slate-900">Light clean-up</span>
                  <div className={`w-4 h-4 rounded-full border-2 flex items-center justify-center ${selectedPreset === "light" ? "border-blue-600 bg-blue-600" : "border-slate-300"}`}>
                    {selectedPreset === "light" && <div className="w-1.5 h-1.5 rounded-full bg-white" />}
                  </div>
                </div>
                <p className="text-[11px] text-slate-500 mt-2">Normalise levels only</p>
              </div>

              {/* Standard (recommended) */}
              <div
                onClick={() => setSelectedPreset("standard")}
                className={`p-3.5 rounded-xl border text-xs cursor-pointer transition flex flex-col justify-between ${
                  selectedPreset === "standard"
                    ? "border-blue-600 bg-blue-50/40 shadow-2xs ring-1 ring-blue-600"
                    : "border-slate-200 hover:border-slate-300 bg-white"
                }`}
              >
                <div className="flex items-start justify-between">
                  <span className="font-bold text-slate-900">Standard</span>
                  <div className={`w-4 h-4 rounded-full border-2 flex items-center justify-center ${selectedPreset === "standard" ? "border-blue-600 bg-blue-600" : "border-slate-300"}`}>
                    {selectedPreset === "standard" && <div className="w-1.5 h-1.5 rounded-full bg-white" />}
                  </div>
                </div>
                <p className="text-[11px] text-slate-500 mt-2">Hum notch + speech denoise</p>
              </div>

              {/* Aggressive restore */}
              <div
                onClick={() => setSelectedPreset("aggressive")}
                className={`p-3.5 rounded-xl border text-xs cursor-pointer transition flex flex-col justify-between ${
                  selectedPreset === "aggressive"
                    ? "border-blue-600 bg-blue-50/30 shadow-2xs ring-1 ring-blue-600"
                    : "border-slate-200 hover:border-slate-300 bg-white"
                }`}
              >
                <div className="flex items-start justify-between">
                  <span className="font-bold text-slate-900">Aggressive</span>
                  <div className={`w-4 h-4 rounded-full border-2 flex items-center justify-center ${selectedPreset === "aggressive" ? "border-blue-600 bg-blue-600" : "border-slate-300"}`}>
                    {selectedPreset === "aggressive" && <div className="w-1.5 h-1.5 rounded-full bg-white" />}
                  </div>
                </div>
                <p className="text-[11px] text-slate-500 mt-2">Deblur, denoise, de-hum</p>
              </div>
            </div>
          </div>

          {/* INSPECT SOURCE Card */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-4">

            {/* Dual Waveform & Spectrogram Container */}
            {(inspectMode === "all" || inspectMode === "waveform" || inspectMode === "spectrogram") && (
              <div className="grid grid-cols-1 md:grid-cols-1 gap-4">
                {(inspectMode === "all" || inspectMode === "waveform") && (
                  <div className="rounded-xl border border-slate-200 bg-slate-50/40 p-3.5 overflow-hidden">
                    <AudacityWaveform embedded={true} />
                  </div>
                )}

                {(inspectMode === "all" || inspectMode === "spectrogram") && (
                  <div className="rounded-xl border border-slate-200 bg-slate-50/40 p-3.5 overflow-hidden">
                    <AudioSpectrogram embedded={true} />
                  </div>
                )}
              </div>
            )}

            {/* Keyframe carousel */}
            {(inspectMode === "all" || inspectMode === "keyframes") && (
              <div className="space-y-2 pt-2 border-t border-slate-100">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold text-slate-600">Keyframe carousel</span>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => setCarouselIndex((prev) => Math.max(0, prev - 1))}
                      disabled={carouselIndex === 0}
                      className="p-1 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 disabled:opacity-40 cursor-pointer"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setCarouselIndex((prev) => Math.min(keyframes.length - 4, prev + 1))}
                      disabled={carouselIndex >= Math.max(0, keyframes.length - 4)}
                      className="p-1 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 disabled:opacity-40 cursor-pointer"
                    >
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {keyframes.length === 0 ? (
                  <div className="py-6 text-center text-xs text-slate-400">
                    Select a video or upload a file to preview sampled keyframes
                  </div>
                ) : (
                  <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 pt-1">
                    {keyframes.slice(carouselIndex, carouselIndex + 6).map((kf, i) => (
                      <div key={i} className="space-y-1 text-center">
                        <div className="aspect-video bg-slate-200 rounded-lg overflow-hidden border border-slate-200 flex items-center justify-center group relative shadow-2xs">
                          {kf.path ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={api.getMediaUrl(kf.path)}
                              alt="Keyframe"
                              className="w-full h-full object-cover"
                            />
                          ) : (
                            <Film className="w-4 h-4 text-slate-400" />
                          )}
                        </div>
                        <span className="text-[10px] font-mono text-slate-500 font-semibold block">
                          {kf.timestamp || `00:0${i * 2}`}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ================= STICKY BOTTOM ACTION BAR ================= */}
      <div className="fixed bottom-0 inset-x-0 bg-white/95 backdrop-blur-md border-t border-slate-200 px-4 sm:px-6 py-3 flex items-center justify-between z-20 shadow-lg">
        <div className="text-xs sm:text-sm font-semibold text-slate-700 truncate mr-3">
          Quality gate:{" "}
          <span
            className={`font-bold ${
              !selectedVideo
                ? "text-slate-500"
                : isMusicOnly
                ? "text-purple-700"
                : hasConversation
                ? (conversationNeedsPreprocessing ? "text-amber-600" : "text-emerald-600")
                : (audioWarningsCount > 0 ? "text-amber-600" : "text-emerald-600")
            }`}
          >
            {!selectedVideo
              ? "--"
              : isMusicOnly
              ? "Background Music (No audio preprocessing)"
              : hasConversation
              ? (conversationNeedsPreprocessing ? "Conversation (Preprocessing needed)" : "Clear Conversation (Optimal)")
              : (audioWarningsCount > 0 ? `${audioWarningsCount} warning` : "All checks passed")}
          </span>{" "}
          {selectedVideo && (
            <>
              · selected preset:{" "}
              <span className="text-slate-900 font-bold capitalize">
                {selectedPreset === "skip"
                  ? "Skip preprocessing"
                  : selectedPreset === "standard"
                  ? "Standard"
                  : selectedPreset === "light"
                  ? "Light clean-up"
                  : "Aggressive restore"}
              </span>
            </>
          )}
        </div>

        <div className="flex items-center gap-3 shrink-0">
          {(selectedVideo?.has_stage1 || projectData?.stage1) && (
            <Button
              type="button"
              onClick={() => router.push(isEnhancementApplied ? "/enhancement" : "/storyboard")}
              className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold px-4 py-2 rounded-xl shadow-xs flex items-center gap-2 cursor-pointer"
            >
              <span>{isEnhancementApplied ? "Next: Enhancement" : "Next: Summarization"}</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Button>
          )}

          <Button
            type="button"
            disabled={!selectedVideo}
            onClick={() => openModal("pipeline")}
            className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-4 py-2 rounded-xl shadow-xs flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            <span>Run processing pipeline</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );
}
