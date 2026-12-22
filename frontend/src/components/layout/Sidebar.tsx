"use client";

import React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useVideo } from "@/context/VideoContext";
import {
  ShieldCheck,
  Check,
  Lock,
  ArrowRight,
  Play,
  ChevronsUpDown,
  SplitSquareVertical,
  Activity,
  Layers,
  FileSearch,
  Cpu,
  Video,
  Menu,
  X,
  Sparkles,
  Film,
} from "lucide-react";
import { Button } from "@/components/ui/button";

export function Sidebar() {
  const {
    videos,
    selectedVideoStem,
    selectedVideo,
    projectData,
    currentStep,
    unlockedStep,
    isEnhancementApplied,
    selectVideo,
    setWorkflowStep,
    openModal,
  } = useVideo();

  const pathname = usePathname();
  const router = useRouter();
  const [isMobileOpen, setIsMobileOpen] = React.useState(false);

  const steps = React.useMemo(() => {
    const isStep1Done = Boolean(selectedVideo?.has_stage1 || projectData?.stage1);
    const isStep2Done = Boolean(
      selectedVideo?.has_stage2 ||
      selectedVideo?.has_stage3 ||
      projectData?.stage2 ||
      projectData?.stage3
    );
    const isStep3Done = Boolean(
      selectedVideo?.has_stage4 ||
      projectData?.stage4 ||
      (projectData as any)?.unified_anomalies ||
      (projectData as any)?.stage4_anomalies
    );

    if (isEnhancementApplied) {
      return [
        {
          num: 1,
          title: "File Upload & Preprocessing",
          href: "/quality",
          icon: Activity,
          isCompleted: isStep1Done,
          isLocked: false,
        },
        {
          num: 2,
          title: "Enhancement",
          href: "/enhancement",
          icon: Sparkles,
          isCompleted: isStep1Done,
          isLocked: !selectedVideoStem || !isStep1Done,
        },
        {
          num: 3,
          title: "Summarization",
          href: "/storyboard",
          icon: Film,
          isCompleted: isStep1Done,
          isLocked: !selectedVideoStem || !isStep1Done,
        },
        {
          num: 4,
          title: "Scene Description",
          href: "/scene",
          icon: Layers,
          isCompleted: isStep2Done,
          isLocked: !selectedVideoStem || !isStep1Done,
        },
        {
          num: 5,
          title: "Anomaly Detection",
          href: "/anomaly",
          icon: FileSearch,
          isCompleted: isStep3Done,
          isLocked: !selectedVideoStem || !isStep2Done,
        },
      ];
    }

    return [
      {
        num: 1,
        title: "File Upload & Preprocessing",
        href: "/quality",
        icon: Activity,
        isCompleted: isStep1Done,
        isLocked: false,
      },
      {
        num: 2,
        title: "Summarization",
        href: "/storyboard",
        icon: Film,
        isCompleted: isStep1Done,
        isLocked: !selectedVideoStem || !isStep1Done,
      },
      {
        num: 3,
        title: "Scene Description",
        href: "/scene",
        icon: Layers,
        isCompleted: isStep2Done,
        isLocked: !selectedVideoStem || !isStep1Done,
      },
      {
        num: 4,
        title: "Anomaly Detection",
        href: "/anomaly",
        icon: FileSearch,
        isCompleted: isStep3Done,
        isLocked: !selectedVideoStem || !isStep2Done,
      },
    ];
  }, [isEnhancementApplied, selectedVideoStem, selectedVideo, projectData]);

  return (
    <aside
      role="navigation"
      aria-label="Pipeline Navigation"
      className="w-full md:w-64 lg:w-72 bg-white text-slate-800 flex flex-col shrink-0 border-r border-slate-200/90 select-none z-30 sticky top-0 md:h-screen md:overflow-y-auto"
    >
      {/* Top Branding Header */}
      <div className="p-4 sm:p-5 border-b border-slate-100 flex items-center justify-between bg-white">
        <Link
          href="/"
          className="flex items-center gap-2.5 group"
          title="DRISHTI AI (Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI)"
        >
          <div className="h-9 w-9 rounded-xl bg-slate-800 text-white flex items-center justify-center shadow-xs shrink-0 group-hover:bg-slate-900 transition">
            <ShieldCheck className="w-5 h-5 text-emerald-100" />
          </div>
          <div className="overflow-hidden">
            <div className="flex items-center gap-1.5">
              <h1 className="text-sm font-extrabold tracking-tight text-slate-900 leading-tight">
                DRISHTI AI
              </h1>
            </div>
          </div>
        </Link>

        <div className="flex items-center gap-2">

          <button
            type="button"
            onClick={() => setIsMobileOpen((prev) => !prev)}
            className="md:hidden p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:text-slate-900 transition"
            aria-label="Toggle navigation menu"
          >
            {isMobileOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          </button>
        </div>
      </div>

      <div className={`flex-col flex-1 ${isMobileOpen ? "flex" : "hidden md:flex"}`}>

      {/* Active Target Card */}
      <div className="p-3.5 border-b border-slate-100 bg-slate-50/60 space-y-2">
        <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-slate-500">
          <span className="flex items-center gap-1.5">
            <Video className="w-3 h-3 text-slate-400" />
            <span>Target Surveillance Media:</span>
          </span>
          <span
            className={`text-[9px] px-1.5 py-0.5 rounded font-mono font-semibold ${
              selectedVideoStem
                ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
                : "bg-slate-200 text-slate-600"
            }`}
          >
            {selectedVideoStem ? "LOADED" : "UNSET"}
          </span>
        </div>

        <div className="relative">
          <select
            id="sidebar-video-dropdown"
            aria-label="Active Target Video Selection"
            value={selectedVideoStem || ""}
            onChange={(e) => selectVideo(e.target.value || null)}
            className="w-full bg-white text-xs font-bold text-slate-800 border border-slate-300/80 rounded-xl px-3 py-2 pr-8 shadow-2xs hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-400 truncate cursor-pointer appearance-none transition"
          >
            <option value="">-- Select Surveillance Video --</option>
            {videos.map((v) => (
              <option key={v.stem} value={v.stem}>
                {v.file_name}
              </option>
            ))}
          </select>
          <div className="pointer-events-none absolute inset-y-0 right-0 flex items-center pr-2.5 text-slate-400">
            <ChevronsUpDown className="w-3.5 h-3.5" />
          </div>
        </div>

        {selectedVideo ? (
          <div className="flex items-center justify-between text-[10px] text-slate-500 font-mono px-0.5 pt-0.5">
          </div>
        ) : (
          <div className="text-[10px] text-slate-400 italic px-0.5">
            Select or upload a video in Step 1
          </div>
        )}
      </div>

      {/* Workflow Stepper Navigation */}
      <div className="p-3 flex-1 space-y-1.5" role="tablist" aria-label="Workflow Steps">
        <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 px-2 py-1">
          Sequential Steps Process
        </div>

        {steps.map((st) => {
          const isCompleted = st.isCompleted;
          const isActive =
            pathname === st.href ||
            (pathname === "/" && st.num === 1) ||
            (st.href === "/enhancement" && pathname === "/compare");
          const isLocked = st.isLocked;

          return (
            <button
              key={st.num}
              type="button"
              disabled={isLocked}
              onClick={() => {
                setWorkflowStep(st.num);
                setIsMobileOpen(false);
                router.push(st.href);
              }}
              className={`sidebar-step-btn group ${
                isLocked
                  ? "step-locked"
                  : isActive
                  ? "step-active"
                  : isCompleted
                  ? "step-completed"
                  : ""
              }`}
            >
              <div className="step-num">{st.num}</div>
              <div className="overflow-hidden flex-1">
                <div className="step-title">{st.title}</div>
              </div>
              {isLocked ? (
                <Lock className="w-3.5 h-3.5 text-slate-400 shrink-0 opacity-60" />
              ) : isCompleted ? (
                <Check className="w-4 h-4 text-emerald-400 shrink-0 stroke-[2.5]" />
              ) : isActive ? (
                <ArrowRight className="w-3.5 h-3.5 text-slate-300 shrink-0" />
              ) : (
                <div className="w-2 h-2 rounded-full bg-slate-300 shrink-0" />
              )}
            </button>
          );
        })}
      </div>
      
      </div>
    </aside>
  );
}
