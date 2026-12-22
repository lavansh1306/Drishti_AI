"use client";

import React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useVideo } from "@/context/VideoContext";
import { Check, Lock, Video, Play, RefreshCw, Layers } from "lucide-react";
import { Badge } from "@/components/ui/badge";

export function Header() {
  const {
    currentStep,
    unlockedStep,
    selectedVideoStem,
    selectedVideo,
    projectData,
    videos,
    isEnhancementApplied,
    selectVideo,
    openModal,
  } = useVideo();

  const pathname = usePathname();
  const router = useRouter();

  const isQuality = pathname === "/quality" || pathname === "/";
  const isEnhancement = pathname === "/enhancement" || pathname === "/compare";
  const isStoryboard = pathname === "/storyboard";
  const isScene = pathname === "/scene";
  const isAnomaly = pathname === "/anomaly";

  const isStep1Done =
    unlockedStep >= 2 ||
    Boolean(selectedVideo?.has_stage1 || projectData?.stage1);

  const isStep2Done =
    unlockedStep >= 3 ||
    Boolean(
      selectedVideo?.has_stage2 ||
      selectedVideo?.has_stage3 ||
      projectData?.stage2 ||
      projectData?.stage3
    );

  const isStep3Done =
    unlockedStep >= 4 ||
    Boolean(
      selectedVideo?.has_stage4 ||
      projectData?.stage4 ||
      (projectData?.unified_anomalies && projectData.unified_anomalies.length > 0) ||
      ((projectData as any)?.stage4?.anomaly_events && (projectData as any).stage4.anomaly_events.length > 0)
    );

  return (
    <header
      role="banner"
      className="sticky top-0 z-30 bg-white/95 backdrop-blur-md border-b border-slate-200/90 px-4 sm:px-6 py-3 flex items-center justify-between shadow-2xs select-none"
    >
      {/* Left: Brand Identity */}
      <div className="flex items-center gap-3">
        <Link
          href="/quality"
          className="flex items-center gap-2.5 group"
          title="DRISHTI AI (Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI)"
        >
          <div className="w-8 h-8 rounded-lg bg-slate-900 border border-slate-800 flex items-center justify-center shadow-xs group-hover:bg-slate-800 transition">
            <div className="w-3.5 h-3.5 rounded-sm border-2 border-white" />
          </div>
          <div>
            <span className="font-extrabold text-sm sm:text-base tracking-tight text-slate-900 block leading-none">
              DRISHTI AI
            </span>
            <span className="text-[10px] font-bold text-blue-600 tracking-wider uppercase block mt-0.5">
              Video Surveillance &amp; Anomaly AI
            </span>
          </div>
        </Link>
      </div>

      {/* Center: Stepper */}
      <nav aria-label="Workflow Stepper" className="hidden md:flex items-center gap-2 lg:gap-3 text-xs font-semibold">
        {/* Step 1: File Upload and Preprocessing */}
        <button
          type="button"
          onClick={() => router.push("/quality")}
          className={`flex items-center gap-2 px-3 py-1.5 rounded-full transition cursor-pointer ${
            isQuality
              ? "bg-blue-600 text-white font-bold shadow-xs"
              : isStep1Done
              ? "bg-slate-100 text-slate-800 hover:bg-slate-200"
              : "bg-slate-100 text-slate-700"
          }`}
        >
          {isStep1Done ? (
            <span className="w-4 h-4 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
              <Check className="w-2.5 h-2.5 stroke-[3]" />
            </span>
          ) : (
            <span className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold ${isQuality ? "bg-white text-blue-600" : "bg-slate-300 text-slate-700"}`}>
              1
            </span>
          )}
          <span>File Upload</span>
        </button>

        {/* Connector */}
        <div className={`w-6 lg:w-10 h-0.5 ${isStep1Done ? "bg-emerald-500" : "bg-slate-200"}`} />

        {/* Step 2 (Conditional): Enhancement */}
        {isEnhancementApplied && (
          <>
            <button
              type="button"
              onClick={() => {
                if (isStep1Done) router.push("/enhancement");
              }}
              disabled={!isStep1Done}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-full transition ${
                isEnhancement
                  ? "bg-blue-600 text-white font-bold shadow-xs cursor-pointer"
                  : isStep1Done
                  ? "bg-slate-100 text-slate-800 hover:bg-slate-200 cursor-pointer"
                  : "bg-slate-100 text-slate-400 cursor-not-allowed opacity-75"
              }`}
            >
              {isStep1Done ? (
                <span className="w-4 h-4 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
                  <Check className="w-2.5 h-2.5 stroke-[3]" />
                </span>
              ) : (
                <span className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold ${isEnhancement ? "bg-white text-blue-600" : "bg-slate-300 text-slate-700"}`}>
                  2
                </span>
              )}
              <span>Enhancement</span>
            </button>

            {/* Connector */}
            <div className={`w-6 lg:w-10 h-0.5 ${isStep1Done ? "bg-emerald-500" : "bg-slate-200"}`} />
          </>
        )}

        {/* Keyframe Storyboard */}
        <button
          type="button"
          onClick={() => {
            if (isStep1Done) router.push("/storyboard");
          }}
          disabled={!isStep1Done}
          className={`flex items-center gap-2 px-3 py-1.5 rounded-full transition ${
            isStoryboard
              ? "bg-blue-600 text-white font-bold shadow-xs cursor-pointer"
              : isStep1Done
              ? "bg-slate-100 text-slate-800 hover:bg-slate-200 cursor-pointer"
              : "bg-slate-100 text-slate-400 cursor-not-allowed opacity-75"
          }`}
        >
          {isStep1Done ? (
            <span className="w-4 h-4 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
              <Check className="w-2.5 h-2.5 stroke-[3]" />
            </span>
          ) : (
            <span className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold ${isStoryboard ? "bg-white text-blue-600" : "bg-slate-300 text-slate-700"}`}>
              {isEnhancementApplied ? 3 : 2}
            </span>
          )}
          <span>Summarization</span>
        </button>

        {/* Connector */}
        <div className={`w-6 lg:w-10 h-0.5 ${isStep1Done ? "bg-emerald-500" : "bg-slate-200"}`} />

        {/* Scene */}
        <button
          type="button"
          onClick={() => {
            if (unlockedStep >= 2 || isStep1Done) router.push("/scene");
          }}
          disabled={unlockedStep < 2 && !isStep1Done}
          className={`flex items-center gap-2 px-3 py-1.5 rounded-full transition ${
            isScene
              ? "bg-blue-600 text-white font-bold shadow-xs cursor-pointer"
              : isStep2Done
              ? "bg-slate-100 text-slate-800 hover:bg-slate-200 cursor-pointer"
              : unlockedStep >= 2 || isStep1Done
              ? "bg-slate-100 text-slate-800 hover:bg-slate-200 cursor-pointer"
              : "bg-slate-100 text-slate-400 cursor-not-allowed opacity-75"
          }`}
        >
          {isStep2Done ? (
            <span className="w-4 h-4 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
              <Check className="w-2.5 h-2.5 stroke-[3]" />
            </span>
          ) : (
            <span className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold ${isScene ? "bg-white text-blue-600" : "bg-slate-300 text-slate-700"}`}>
              {isEnhancementApplied ? 4 : 3}
            </span>
          )}
          <span>Scene</span>
        </button>

        {/* Connector */}
        <div className={`w-6 lg:w-10 h-0.5 ${isStep2Done ? "bg-emerald-500" : "bg-slate-200"}`} />

        {/* Anomaly */}
        <button
          type="button"
          onClick={() => {
            if (unlockedStep >= 3 || isStep2Done) router.push("/anomaly");
          }}
          disabled={unlockedStep < 3 && !isStep2Done}
          className={`flex items-center gap-2 px-3 py-1.5 rounded-full transition ${
            isAnomaly
              ? "bg-blue-600 text-white font-bold shadow-xs cursor-pointer"
              : isStep3Done
              ? "bg-slate-100 text-slate-800 hover:bg-slate-200 cursor-pointer"
              : unlockedStep >= 3 || isStep2Done
              ? "bg-slate-100 text-slate-800 hover:bg-slate-200 cursor-pointer"
              : "bg-slate-100 text-slate-400 cursor-not-allowed opacity-75"
          }`}
        >
          {isStep3Done ? (
            <span className="w-4 h-4 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
              <Check className="w-2.5 h-2.5 stroke-[3]" />
            </span>
          ) : (
            <span className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold ${isAnomaly ? "bg-white text-blue-600" : "bg-slate-300 text-slate-700"}`}>
              {isEnhancementApplied ? 5 : 4}
            </span>
          )}
          <span>Anomaly</span>
        </button>
      </nav>

      {/* Right: Quick Target Selector & URL Badge */}
      <div className="flex items-center gap-3">
        {/* Compact Media Switcher */}
        {videos.length > 0 && (
          <div className="hidden sm:flex items-center gap-1.5 bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1 text-xs">
            <Video className="w-3.5 h-3.5 text-slate-500 shrink-0" />
            <select
              aria-label="Target Surveillance Media"
              value={selectedVideoStem || ""}
              onChange={(e) => selectVideo(e.target.value || null)}
              className="bg-transparent font-semibold text-slate-800 text-xs focus:outline-none cursor-pointer max-w-[140px] truncate"
            >
              <option value="">Choose video...</option>
              {videos.map((v) => (
                <option key={v.stem} value={v.stem}>
                  {v.file_name}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>
    </header>
  );
}
