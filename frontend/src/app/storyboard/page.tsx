"use client";

import React, { useState, useEffect, useRef, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import { KeyframeStoryboardData, KeyframeStoryboardItem } from "@/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Film,
  Sparkles,
  ArrowRight,
  ChevronLeft,
  Play,
  Pause,
  ZoomIn,
  Clock,
  Activity,
  Layers,
  Eye,
  SlidersHorizontal,
  Download,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  LayoutGrid,
  Columns,
  Maximize2,
  Users,
  Car,
  Flame,
  Check,
  Video,
} from "lucide-react";

export default function StoryboardPage() {
  const router = useRouter();
  const {
    selectedVideoStem,
    selectedVideo,
    projectData,
    isEnhancementApplied,
    setWorkflowStep,
    openModal,
  } = useVideo();

  // Keep stepper synchronized (Step 3 if enhancement applied, else Step 2)
  useEffect(() => {
    setWorkflowStep(isEnhancementApplied ? 3 : 2);
  }, [setWorkflowStep, isEnhancementApplied]);

  // Storyboard data state
  const [storyboard, setStoryboard] = useState<KeyframeStoryboardData | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  // View Mode: 'filmstrip' | 'grid' | 'inspector'
  const [viewMode, setViewMode] = useState<"filmstrip" | "grid" | "inspector">("grid");

  // Filter & Sort
  const [selectedTag, setSelectedTag] = useState<string>("all");
  const [sortBy, setSortBy] = useState<"time" | "salience" | "motion">("time");

  // Video playback & timeline sync
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);

  // Selected focal keyframe for detail inspector
  const [selectedKeyframeId, setSelectedKeyframeId] = useState<number | null>(null);

  // Pinned keyframes for downstream VLM
  const [pinnedIds, setPinnedIds] = useState<Set<number>>(new Set());

  // Fetch storyboard data
  const fetchStoryboard = async (stem: string) => {
    setIsLoading(true);
    setLoadError(null);
    try {
      // First check if already in projectData
      if (projectData?.keyframe_storyboard && projectData.keyframe_storyboard.keyframes?.length > 0) {
        setStoryboard(projectData.keyframe_storyboard);
        if (projectData.keyframe_storyboard.keyframes.length > 0) {
          setSelectedKeyframeId(projectData.keyframe_storyboard.keyframes[0].id);
        }
        setIsLoading(false);
        return;
      }
      const data = await api.getKeyframeStoryboard(stem);
      setStoryboard(data);
      if (data.keyframes && data.keyframes.length > 0) {
        setSelectedKeyframeId(data.keyframes[0].id);
      }
    } catch (err: any) {
      console.error("Failed to load keyframe storyboard:", err);
      setLoadError(err?.message || "Could not generate keyframe storyboard.");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (selectedVideoStem) {
      fetchStoryboard(selectedVideoStem);
    }
  }, [selectedVideoStem, projectData?.keyframe_storyboard]);

  // Video source resolution
  const videoSrc = useMemo(() => {
    const urls = projectData?.media_urls;
    const candidate =
      urls?.normalized_video ||
      urls?.enhanced_video ||
      urls?.raw_video;
    return candidate ? api.getMediaUrl(candidate) : "";
  }, [projectData]);

  const duration = useMemo(() => {
    return (
      storyboard?.duration_seconds ||
      selectedVideo?.duration_sec ||
      projectData?.stage1?.source_video?.duration_seconds ||
      projectData?.stage2?.video_properties?.duration_seconds ||
      42.0
    );
  }, [storyboard, selectedVideo, projectData]);

  // Handle Video Time Update & Active Keyframe Sync
  const handleTimeUpdate = () => {
    if (!videoRef.current) return;
    const t = videoRef.current.currentTime;
    setCurrentTime(t);
  };

  const togglePlay = () => {
    if (!videoRef.current) return;
    if (isPlaying) {
      videoRef.current.pause();
      setIsPlaying(false);
    } else {
      videoRef.current.play();
      setIsPlaying(true);
    }
  };

  const seekTo = (seconds: number) => {
    if (!videoRef.current) return;
    videoRef.current.currentTime = Math.max(0, Math.min(duration, seconds));
    if (!isPlaying) {
      videoRef.current.play().catch(() => {});
      setIsPlaying(true);
    }
  };

  // Identify active keyframe closest to video currentTime
  const activeKeyframe = useMemo(() => {
    if (!storyboard || !storyboard.keyframes || storyboard.keyframes.length === 0) return null;
    let closest = storyboard.keyframes[0];
    let minDiff = Math.abs(currentTime - closest.timestamp_seconds);
    for (const kf of storyboard.keyframes) {
      const diff = Math.abs(currentTime - kf.timestamp_seconds);
      if (diff < minDiff) {
        minDiff = diff;
        closest = kf;
      }
    }
    return closest;
  }, [storyboard, currentTime]);

  // Focal keyframe item
  const focalKeyframe = useMemo(() => {
    if (!storyboard || !storyboard.keyframes) return null;
    if (selectedKeyframeId !== null) {
      const match = storyboard.keyframes.find((k) => k.id === selectedKeyframeId);
      if (match) return match;
    }
    return activeKeyframe || storyboard.keyframes[0] || null;
  }, [storyboard, selectedKeyframeId, activeKeyframe]);

  // Pinned toggle
  const togglePin = (id: number) => {
    setPinnedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  // Filtered and sorted keyframes
  const displayedKeyframes = useMemo(() => {
    if (!storyboard || !storyboard.keyframes) return [];
    let list = [...storyboard.keyframes];

    if (selectedTag !== "all") {
      list = list.filter((kf) => kf.tags.includes(selectedTag));
    }

    if (sortBy === "salience") {
      list.sort((a, b) => b.salience_score - a.salience_score);
    } else if (sortBy === "motion") {
      list.sort((a, b) => b.motion_delta - a.motion_delta);
    } else {
      list.sort((a, b) => a.timestamp_seconds - b.timestamp_seconds);
    }

    return list;
  }, [storyboard, selectedTag, sortBy]);

  // All available tags
  const availableTags = useMemo(() => {
    if (!storyboard || !storyboard.keyframes) return [];
    const tagSet = new Set<string>();
    storyboard.keyframes.forEach((kf) => kf.tags.forEach((t) => tagSet.add(t)));
    return Array.from(tagSet);
  }, [storyboard]);

  const stepNumber = isEnhancementApplied ? 3 : 2;
  const totalSteps = isEnhancementApplied ? 5 : 4;

  if (!selectedVideoStem) {
    return (
      <div className="card-white rounded-2xl p-12 text-center space-y-4 max-w-lg mx-auto mt-12 border border-slate-200 shadow-sm">
        <div className="w-12 h-12 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center mx-auto">
          <Film className="w-6 h-6" />
        </div>
        <h2 className="text-lg font-extrabold text-slate-900">
          No Surveillance Video Loaded
        </h2>
        <p className="text-sm text-slate-500 max-w-md mx-auto">
          Please select or upload a video file in Step 1 to inspect media quality and view the video summarization.
        </p>
        <Button
          type="button"
          onClick={() => router.push("/quality")}
          className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-4 py-2 rounded-xl"
        >
          Go to Step 1: File Upload
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-6 pb-24">
      {/* ================= HEADER BANNER ================= */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-2xs">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <Badge className="bg-blue-600 text-white text-[10px] font-extrabold uppercase px-2 py-0.5 rounded-full">
              Step {stepNumber} of {totalSteps}
            </Badge>
            <span className="text-xs font-bold text-slate-500 font-mono">
              {selectedVideo?.file_name}
            </span>
          </div>
          <h1 className="text-lg font-extrabold text-slate-900 flex items-center gap-2">
            <span>Summarization</span>
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Salient scene transitions, peak motion events, and semantic keyframes curated between preprocessing and scene analysis
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {storyboard && (
            <Badge className="bg-emerald-50 text-emerald-800 border border-emerald-200 text-[11px] font-bold flex items-center gap-1.5 py-1 px-2.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>{storyboard.salient_keyframes_count} Salient Keyframes</span>
            </Badge>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => selectedVideoStem && fetchStoryboard(selectedVideoStem)}
            disabled={isLoading}
            className="text-xs font-bold border-slate-300 text-slate-700 hover:bg-slate-100 flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin" : ""}`} />
            <span>Refresh Summarization</span>
          </Button>
        </div>
      </div>

      {/* ================= TELEMETRY SUMMARY METRICS ================= */}
      {storyboard && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="card-white p-3.5 rounded-xl border border-slate-200 shadow-2xs space-y-1">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
              <Eye className="w-3 h-3 text-slate-400" />
              <span>Analyzed Frames</span>
            </div>
            <div className="text-lg font-extrabold text-slate-900 font-mono">
              {storyboard.total_frames_analyzed} <span className="text-xs text-slate-500 font-normal">frames ({storyboard.fps} fps)</span>
            </div>
            <div className="text-[10px] text-slate-500">
              Duration: <span className="font-mono font-bold text-slate-700">{Math.round(storyboard.duration_seconds)}s</span>
            </div>
          </div>

          <div className="card-white p-3.5 rounded-xl border border-slate-200 shadow-2xs space-y-1">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
              <Flame className="w-3 h-3 text-amber-500" />
              <span>Peak Dynamic Activity</span>
            </div>
            <div className="text-lg font-extrabold text-amber-600 font-mono">
              {storyboard.peak_motion_timestamp}s <span className="text-xs text-slate-500 font-normal">timestamp</span>
            </div>
            <div className="text-[10px] text-slate-500">
              Motion Delta: <span className="font-mono font-bold text-slate-700">+{storyboard.peak_motion_value}</span>
            </div>
          </div>

          <div className="card-white p-3.5 rounded-xl border border-slate-200 shadow-2xs space-y-1">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
              <Sparkles className="w-3 h-3 text-emerald-500" />
              <span>Visual Sharpness</span>
            </div>
            <div className="text-lg font-extrabold text-slate-900 font-mono">
              {storyboard.average_sharpness} <span className="text-xs text-emerald-600 font-bold">Laplacian</span>
            </div>
            <div className="text-[10px] text-slate-500">
              Clarity rating: <span className="font-semibold text-emerald-700">Optimal (Noise-filtered)</span>
            </div>
          </div>

          <div className="card-white p-3.5 rounded-xl border border-slate-200 shadow-2xs space-y-1">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
              <Layers className="w-3 h-3 text-blue-500" />
              <span>Temporal Segments</span>
            </div>
            <div className="text-lg font-extrabold text-blue-600 font-mono">
              {storyboard.scenes_detected} <span className="text-xs text-slate-500 font-normal">shots / cuts</span>
            </div>
            <div className="text-[10px] text-slate-500">
              Forwarded to Stage 2: <span className="font-bold text-slate-700">100% Salient</span>
            </div>
          </div>
        </div>
      )}

      {/* ================= MAIN INTERACTIVE WORKSPACE ================= */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Synchronized Video Feed & Active Frame Inspector (5 cols) */}
        <div className="lg:col-span-5 space-y-4">
          {/* Synchronized Surveillance Video Player */}
          <div className="card-white rounded-2xl border border-slate-200 p-4 shadow-2xs space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <span className="text-xs font-extrabold text-slate-900 flex items-center gap-1.5">
                <Video className="w-4 h-4 text-slate-600" />
                <span>Reference Surveillance Feed</span>
              </span>
              <span className="text-[11px] font-mono text-slate-500 font-bold">
                {currentTime.toFixed(1)}s / {duration.toFixed(1)}s
              </span>
            </div>

            <div className="relative aspect-video bg-slate-900 rounded-xl overflow-hidden border border-slate-800 shadow-inner group">
              {videoSrc ? (
                <video
                  ref={videoRef}
                  src={videoSrc}
                  onTimeUpdate={handleTimeUpdate}
                  onEnded={() => setIsPlaying(false)}
                  className="w-full h-full object-contain"
                />
              ) : (
                <div className="w-full h-full flex flex-col items-center justify-center text-slate-400 text-xs">
                  <Film className="w-8 h-8 mb-2 opacity-40" />
                  <span>No video stream loaded</span>
                </div>
              )}

              {/* Player Overlay Controls */}
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 via-black/40 to-transparent p-3 flex items-center justify-between opacity-0 group-hover:opacity-100 transition-opacity">
                <button
                  type="button"
                  onClick={togglePlay}
                  className="p-1.5 rounded-lg bg-white/20 text-white hover:bg-white/30 transition cursor-pointer"
                >
                  {isPlaying ? <Pause className="w-4 h-4 fill-current" /> : <Play className="w-4 h-4 fill-current" />}
                </button>
                <input
                  type="range"
                  min="0"
                  max={duration}
                  step="0.1"
                  value={currentTime}
                  onChange={(e) => seekTo(parseFloat(e.target.value))}
                  className="mx-3 flex-1 h-1 bg-white/30 rounded-lg appearance-none cursor-pointer accent-blue-500"
                />
                <span className="text-[10px] font-mono font-semibold text-white">
                  {Math.floor(currentTime)}s
                </span>
              </div>
            </div>

            <div className="flex items-center justify-between text-[11px] text-slate-500 pt-1">
              <span>Clicking any keyframe card automatically seeks video to that frame.</span>
            </div>
          </div>

          {/* Focal Keyframe Detailed Forensic Card */}
          {focalKeyframe && (
            <div className="card-white rounded-2xl border border-slate-200 p-4 shadow-2xs space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-extrabold text-slate-900">
                    Focal Keyframe #{focalKeyframe.id}
                  </span>
                  <Badge variant="outline" className="text-[9px] font-mono bg-blue-50 text-blue-700 border-blue-200">
                    {focalKeyframe.timestamp_formatted} ({focalKeyframe.timestamp_seconds}s)
                  </Badge>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      openModal("image", {
                        src: api.getMediaUrl(focalKeyframe.image_path),
                        title: `Keyframe #${focalKeyframe.id} @ ${focalKeyframe.timestamp_formatted}`,
                        timestamp: focalKeyframe.timestamp_formatted,
                        desc: `Salience: ${focalKeyframe.salience_percent}% | Tags: ${focalKeyframe.tags.join(", ")}`,
                        frame: focalKeyframe.frame_file,
                      })
                    }
                    className="h-7 text-[10px] font-bold border-slate-200 text-slate-700 hover:bg-slate-100 cursor-pointer"
                  >
                    <Maximize2 className="w-3 h-3 mr-1" />
                    <span>Zoom</span>
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={pinnedIds.has(focalKeyframe.id) ? "default" : "outline"}
                    onClick={() => togglePin(focalKeyframe.id)}
                    className={`h-7 text-[10px] font-bold cursor-pointer ${
                      pinnedIds.has(focalKeyframe.id)
                        ? "bg-emerald-600 hover:bg-emerald-700 text-white"
                        : "border-slate-200 text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <Check className="w-3 h-3 mr-1" />
                    <span>{pinnedIds.has(focalKeyframe.id) ? "Pinned" : "Pin for VLM"}</span>
                  </Button>
                </div>
              </div>

              {/* Main Still Image */}
              <div
                className="relative aspect-video rounded-xl overflow-hidden border border-slate-200 bg-slate-900 cursor-pointer group shadow-xs"
                onClick={() =>
                  openModal("image", {
                    src: api.getMediaUrl(focalKeyframe.image_path),
                    title: `Keyframe #${focalKeyframe.id} @ ${focalKeyframe.timestamp_formatted}`,
                    timestamp: focalKeyframe.timestamp_formatted,
                    desc: `Salience: ${focalKeyframe.salience_percent}% | Tags: ${focalKeyframe.tags.join(", ")}`,
                    frame: focalKeyframe.frame_file,
                  })
                }
              >
                <img
                  src={api.getMediaUrl(focalKeyframe.image_path)}
                  alt={`Keyframe #${focalKeyframe.id}`}
                  className="w-full h-full object-cover group-hover:scale-102 transition-transform duration-200"
                />
                <div className="absolute inset-0 bg-black/30 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white">
                  <ZoomIn className="w-6 h-6 drop-shadow" />
                </div>
                <div className="absolute top-2 left-2 flex gap-1 flex-wrap">
                  {focalKeyframe.tags.map((t, idx) => (
                    <span
                      key={idx}
                      className="px-1.5 py-0.5 rounded bg-black/75 text-white text-[9px] font-bold backdrop-blur-xs"
                    >
                      {t}
                    </span>
                  ))}
                </div>
              </div>

              {/* Salience Bar */}
              <div className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-slate-700">Salience Importance Score</span>
                  <span className="font-extrabold font-mono text-emerald-600">
                    {focalKeyframe.salience_percent}%
                  </span>
                </div>
                <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden border border-slate-200">
                  <div
                    className="bg-emerald-500 h-full rounded-full transition-all duration-300"
                    style={{ width: `${focalKeyframe.salience_percent}%` }}
                  />
                </div>
              </div>

              {/* Forensic Metrics Grid */}
              <div className="grid grid-cols-2 gap-2 text-xs pt-1">
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-100">
                  <span className="text-[10px] text-slate-400 block font-bold uppercase">Sharpness</span>
                  <span className="font-mono font-extrabold text-slate-800">
                    {focalKeyframe.sharpness} <span className="text-[10px] font-normal text-slate-500">Laplacian</span>
                  </span>
                </div>
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-100">
                  <span className="text-[10px] text-slate-400 block font-bold uppercase">Motion Delta</span>
                  <span className="font-mono font-extrabold text-slate-800">
                    +{focalKeyframe.motion_delta} <span className="text-[10px] font-normal text-slate-500">px diff</span>
                  </span>
                </div>
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-100">
                  <span className="text-[10px] text-slate-400 block font-bold uppercase">Color Shift</span>
                  <span className="font-mono font-extrabold text-slate-800">
                    {focalKeyframe.hist_diff} <span className="text-[10px] font-normal text-slate-500">HSV χ²</span>
                  </span>
                </div>
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-100">
                  <span className="text-[10px] text-slate-400 block font-bold uppercase">Entities</span>
                  <span className="font-mono font-extrabold text-slate-800">
                    {focalKeyframe.person_count > 0 || focalKeyframe.vehicle_count > 0 ? (
                      `${focalKeyframe.person_count}P / ${focalKeyframe.vehicle_count}V`
                    ) : (
                      "Pre-Detection"
                    )}
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Right Column: Storyboard View Controls, Tag Filters, and Keyframe Grid / Filmstrip (7 cols) */}
        <div className="lg:col-span-7 space-y-4">
          {/* Controls Bar */}
          <div className="card-white rounded-2xl border border-slate-200 p-4 shadow-2xs space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              {/* View Mode Toggle */}
              <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl border border-slate-200">
                <button
                  type="button"
                  onClick={() => setViewMode("grid")}
                  className={`px-3 py-1 rounded-lg text-xs font-bold transition flex items-center gap-1.5 cursor-pointer ${
                    viewMode === "grid"
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  <LayoutGrid className="w-3.5 h-3.5" />
                  <span>Card Grid</span>
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("filmstrip")}
                  className={`px-3 py-1 rounded-lg text-xs font-bold transition flex items-center gap-1.5 cursor-pointer ${
                    viewMode === "filmstrip"
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  <Columns className="w-3.5 h-3.5" />
                  <span>Filmstrip Ribbon</span>
                </button>
              </div>

              {/* Sort By Dropdown */}
              <div className="flex items-center gap-2 text-xs">
                <span className="font-bold text-slate-500">Sort by:</span>
                <select
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as any)}
                  className="bg-white border border-slate-200 rounded-lg px-2.5 py-1 text-xs font-bold text-slate-700 cursor-pointer shadow-2xs"
                >
                  <option value="time">Timeline (Chronological)</option>
                  <option value="salience">Highest Salience</option>
                  <option value="motion">Peak Motion Delta</option>
                </select>
              </div>
            </div>

            {/* Filter Tags */}
            <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-100">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mr-1">
                Filter:
              </span>
              <button
                type="button"
                onClick={() => setSelectedTag("all")}
                className={`text-[11px] px-2.5 py-1 rounded-lg font-bold transition cursor-pointer ${
                  selectedTag === "all"
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                All ({storyboard?.keyframes?.length || 0})
              </button>
              {availableTags.map((tag) => (
                <button
                  key={tag}
                  type="button"
                  onClick={() => setSelectedTag(tag)}
                  className={`text-[11px] px-2.5 py-1 rounded-lg font-semibold transition cursor-pointer ${
                    selectedTag === tag
                      ? "bg-blue-600 text-white"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {tag}
                </button>
              ))}
            </div>
          </div>

          {/* Keyframes Container */}
          {isLoading ? (
            <div className="card-white rounded-2xl border border-slate-200 p-12 text-center space-y-3">
              <RefreshCw className="w-8 h-8 mx-auto text-blue-600 animate-spin" />
              <div className="text-sm font-extrabold text-slate-900">
                Extracting & Analyzing Salient Keyframes...
              </div>
              <p className="text-xs text-slate-500 max-w-sm mx-auto">
                Computing inter-frame optical delta, color histogram boundaries, and Laplacian sharpness variance.
              </p>
            </div>
          ) : loadError ? (
            <div className="card-white rounded-2xl border border-amber-200 bg-amber-50/50 p-6 text-center space-y-2">
              <AlertCircle className="w-6 h-6 text-amber-600 mx-auto" />
              <div className="text-sm font-bold text-amber-900">Summarization Generation Error</div>
              <p className="text-xs text-amber-700">{loadError}</p>
            </div>
          ) : displayedKeyframes.length === 0 ? (
            <div className="card-white rounded-2xl border border-slate-200 p-12 text-center text-slate-400 text-xs">
              No keyframes matching the selected filter.
            </div>
          ) : viewMode === "grid" ? (
            /* Multi-column Card Grid */
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
              {displayedKeyframes.map((kf) => {
                const isSelected = selectedKeyframeId === kf.id;
                const isPinned = pinnedIds.has(kf.id);
                const mediaUrl = api.getMediaUrl(kf.image_path);

                return (
                  <div
                    key={kf.id}
                    onClick={() => {
                      setSelectedKeyframeId(kf.id);
                      seekTo(kf.timestamp_seconds);
                    }}
                    className={`card-white rounded-xl overflow-hidden border transition-all cursor-pointer shadow-2xs hover:shadow-md flex flex-col ${
                      isSelected
                        ? "border-blue-600 ring-2 ring-blue-500/20"
                        : "border-slate-200 hover:border-slate-300"
                    }`}
                  >
                    {/* Thumbnail */}
                    <div className="relative aspect-video bg-slate-900 overflow-hidden group">
                      <img
                        src={mediaUrl}
                        alt={`Keyframe #${kf.id}`}
                        className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-200"
                      />
                      <div className="absolute inset-0 bg-black/30 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white">
                        <Play className="w-5 h-5 fill-current drop-shadow" />
                      </div>

                      {/* Timestamp Pill */}
                      <span className="absolute bottom-1 right-1 px-1.5 py-0.5 rounded bg-black/75 text-[9px] font-mono font-bold text-white flex items-center gap-1 backdrop-blur-2xs">
                        <Clock className="w-2.5 h-2.5" />
                        {kf.timestamp_formatted}
                      </span>

                      {/* Salience Pill */}
                      <span className="absolute top-1 right-1 px-1.5 py-0.5 rounded bg-emerald-600 text-[9px] font-bold text-white shadow-xs">
                        {kf.salience_percent}%
                      </span>

                      {/* Pin Toggle */}
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          togglePin(kf.id);
                        }}
                        className={`absolute top-1 left-1 p-1 rounded-md transition backdrop-blur-2xs cursor-pointer ${
                          isPinned
                            ? "bg-emerald-600 text-white"
                            : "bg-black/50 text-white/80 hover:bg-black/75"
                        }`}
                        title="Pin for VLM Analysis"
                      >
                        <Check className="w-3 h-3 stroke-[3]" />
                      </button>
                    </div>

                    {/* Card Content */}
                    <div className="p-3 flex-1 flex flex-col justify-between space-y-2 bg-white">
                      <div>
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-extrabold text-slate-800">
                            Keyframe #{kf.id}
                          </span>
                          <span className="text-[10px] font-mono text-slate-500">
                            Frame #{kf.frame_index + 1}
                          </span>
                        </div>

                        {/* Tag Chips */}
                        <div className="flex flex-wrap gap-1 mt-1.5">
                          {kf.tags.slice(0, 2).map((t, idx) => (
                            <span
                              key={idx}
                              className={`text-[9px] px-1.5 py-0.5 rounded font-semibold ${
                                t === "Peak Motion"
                                  ? "bg-amber-100 text-amber-800"
                                  : t === "Scene Cut"
                                  ? "bg-blue-100 text-blue-800"
                                  : t === "Person Detected"
                                  ? "bg-purple-100 text-purple-800"
                                  : "bg-slate-100 text-slate-700"
                              }`}
                            >
                              {t}
                            </span>
                          ))}
                          {kf.tags.length > 2 && (
                            <span className="text-[9px] text-slate-400 font-bold self-center">
                              +{kf.tags.length - 2}
                            </span>
                          )}
                        </div>
                      </div>

                      {/* Mini Telemetry Row */}
                      <div className="flex items-center justify-between text-[10px] text-slate-500 pt-2 border-t border-slate-100 font-mono">
                        <span>Motion: +{kf.motion_delta}</span>
                        <span>Sharp: {kf.sharpness}</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            /* Horizontal Filmstrip Ribbon */
            <div className="card-white rounded-2xl border border-slate-200 p-4 shadow-2xs space-y-3">
              <div className="text-xs font-bold text-slate-600">
                Chronological Sequence Ribbon (Scroll horizontally to inspect)
              </div>
              <div className="flex gap-3 overflow-x-auto pb-3 pt-1 scrollbar-thin">
                {displayedKeyframes.map((kf) => {
                  const isSelected = selectedKeyframeId === kf.id;
                  const mediaUrl = api.getMediaUrl(kf.image_path);

                  return (
                    <div
                      key={kf.id}
                      onClick={() => {
                        setSelectedKeyframeId(kf.id);
                        seekTo(kf.timestamp_seconds);
                      }}
                      className={`shrink-0 w-48 rounded-xl overflow-hidden border transition-all cursor-pointer flex flex-col bg-white shadow-2xs ${
                        isSelected
                          ? "border-blue-600 ring-2 ring-blue-500/20"
                          : "border-slate-200 hover:border-slate-300"
                      }`}
                    >
                      <div className="relative aspect-video bg-slate-900">
                        <img
                          src={mediaUrl}
                          alt={`Keyframe #${kf.id}`}
                          className="w-full h-full object-cover"
                        />
                        <span className="absolute bottom-1 right-1 px-1 py-0.5 rounded bg-black/75 text-[9px] font-mono text-white">
                          {kf.timestamp_formatted}
                        </span>
                        <span className="absolute top-1 right-1 px-1 py-0.5 rounded bg-emerald-600 text-[9px] font-bold text-white">
                          {kf.salience_percent}%
                        </span>
                      </div>
                      <div className="p-2 space-y-1">
                        <div className="flex items-center justify-between text-[11px] font-bold text-slate-800">
                          <span>Keyframe #{kf.id}</span>
                          <span className="font-mono text-[9px] text-slate-500">
                            {kf.timestamp_seconds}s
                          </span>
                        </div>
                        <div className="text-[9px] text-slate-500 truncate">
                          {kf.tags.join(" · ")}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ================= STICKY BOTTOM NAVIGATION BAR ================= */}
      <div className="fixed bottom-0 inset-x-0 bg-white/95 backdrop-blur-md border-t border-slate-200 px-4 sm:px-6 py-3 flex items-center justify-between z-20 shadow-lg">
        <Button
          type="button"
          variant="outline"
          onClick={() => router.push(isEnhancementApplied ? "/enhancement" : "/quality")}
          className="text-xs font-bold border-slate-300 cursor-pointer"
        >
          <ChevronLeft className="w-3.5 h-3.5 mr-1" />
          <span>{isEnhancementApplied ? "Back to enhancement" : "Back to file upload"}</span>
        </Button>

        <span className="text-xs text-slate-500 hidden sm:inline-block font-semibold">
          Step {stepNumber} of {totalSteps} · Keyframes summarized. Ready for scene description.
        </span>

        <Button
          type="button"
          onClick={() => router.push("/scene")}
          className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-4 py-2 rounded-xl shadow-xs flex items-center gap-2 cursor-pointer"
        >
          <span>Continue to scene description</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </Button>
      </div>
    </div>
  );
}
