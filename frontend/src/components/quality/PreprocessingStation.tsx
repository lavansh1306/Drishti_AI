"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useVideo } from "@/context/VideoContext";
import {
  Sliders,
  ArrowRight,
  FolderCheck,
  FileAudio,
  FileVideo,
  CheckCircle,
  Copy,
  Check,
} from "lucide-react";
import { Button } from "@/components/ui/button";

export function PreprocessingStation() {
  const router = useRouter();
  const { projectData, selectedVideoStem, qualityData, setWorkflowStep } = useVideo();
  const [selectedMode, setSelectedMode] = useState<string>(
    qualityData?.recommended_mode || "full_pipeline"
  );
  const [copiedVideo, setCopiedVideo] = useState(false);
  const [copiedAudio, setCopiedAudio] = useState(false);

  const pv = qualityData?.preprocessing_values || projectData?.preprocessing_values;
  const normalizedVideoPath =
    pv?.video_pipeline?.normalized_video_path ||
    projectData?.stage1?.outputs?.video?.normalized_video?.normalized_video_path ||
    (selectedVideoStem ? `output/${selectedVideoStem}/video/${selectedVideoStem}_normalized.mp4` : "--");

  const enhancedAudioPath =
    pv?.audio_pipeline?.enhanced_audio_path ||
    projectData?.stage1?.enhancements?.audio_enhancement?.audio_enhanced_path ||
    (selectedVideoStem ? `output/${selectedVideoStem}/audio/${selectedVideoStem}_audio_enhanced.wav` : "--");

  const appliedFilters =
    pv?.audio_pipeline?.filters_applied ||
    projectData?.stage1?.enhancements?.audio_enhancement?.filters_applied || [
      "Zero-DCE Tone Mapping",
      "CLAHE Contrast Boost",
      "Spatio-Temporal Denoising",
      "8x8 Macroblock Deblocking",
      "85Hz Butterworth Highpass",
      "50/60Hz Mains Notch Filter",
      "WPE Dereverberation",
      "EBU R128 Loudness Normalization (-23 LUFS)",
    ];

  const handleCopyPath = (path: string, type: "video" | "audio") => {
    navigator.clipboard.writeText(path);
    if (type === "video") {
      setCopiedVideo(true);
      setTimeout(() => setCopiedVideo(false), 2000);
    } else {
      setCopiedAudio(true);
      setTimeout(() => setCopiedAudio(false), 2000);
    }
  };

  return (
    <div className="card-white rounded-2xl p-6 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-5">
        <div>
          <h2 className="text-lg font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
            <Sliders className="w-5 h-5 text-slate-700" />
            <span>Preprocessing & Conditioning Station</span>
          </h2>
          <p className="text-sm text-slate-500 mt-1">
            Signal processing and neural tone recovery configuration for surveillance streams
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto">
          <label htmlFor="preprocess-mode-select" className="text-sm font-bold text-slate-700">
            Pipeline Preset:
          </label>
          <select
            id="preprocess-mode-select"
            value={selectedMode}
            onChange={(e) => setSelectedMode(e.target.value)}
            className="bg-slate-50 border border-slate-300 rounded-xl px-3.5 py-2 text-sm font-bold text-slate-800 shadow-2xs hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-400 cursor-pointer"
          >
            <option value="full_pipeline">Full Sequential Pipeline (Recommended)</option>
            <option value="enhance_clahe">CLAHE Contrast + Denoising</option>
            <option value="denoise_deblock">Denoising & Deblocking Only</option>
            <option value="stabilize">Motion Stabilization Only</option>
            <option value="pass_through">Direct Pass-Through (Raw Feed)</option>
          </select>
        </div>
      </div>

      {/* Output Paths & File Locations */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
          <div className="flex items-center justify-between text-xs font-bold text-slate-700">
            <span className="flex items-center gap-1.5">
              <FileVideo className="w-4 h-4 text-slate-600" />
              <span>Normalized Video Output Path</span>
            </span>
            <button
              type="button"
              onClick={() => handleCopyPath(normalizedVideoPath, "video")}
              className="p-1 text-slate-400 hover:text-slate-800 transition"
              title="Copy path"
            >
              {copiedVideo ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
            </button>
          </div>
          <div
            className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 truncate select-all"
            title={normalizedVideoPath}
          >
            {normalizedVideoPath}
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
          <div className="flex items-center justify-between text-xs font-bold text-slate-700">
            <span className="flex items-center gap-1.5">
              <FileAudio className="w-4 h-4 text-slate-600" />
              <span>Enhanced Audio Output Path</span>
            </span>
            <button
              type="button"
              onClick={() => handleCopyPath(enhancedAudioPath, "audio")}
              className="p-1 text-slate-400 hover:text-slate-800 transition"
              title="Copy path"
            >
              {copiedAudio ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
            </button>
          </div>
          <div
            className="p-2.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 truncate select-all"
            title={enhancedAudioPath}
          >
            {enhancedAudioPath}
          </div>
        </div>
      </div>

      {/* Applied Filters Badges */}
      <div className="space-y-2.5">
        <div className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
          <FolderCheck className="w-4 h-4 text-slate-500" />
          <span>Active Preprocessing Stages & Restorative Neural Filters</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {appliedFilters.map((filt: string, i: number) => (
            <span
              key={i}
              className="px-2.5 py-1 rounded-lg bg-slate-100 border border-slate-200/80 text-slate-800 text-xs font-medium flex items-center gap-1.5 shadow-2xs"
            >
              <CheckCircle className="w-3.5 h-3.5 text-emerald-600" />
              <span>{filt}</span>
            </span>
          ))}
        </div>
      </div>

      {/* Action to proceed */}
      <div className="pt-4 border-t border-slate-100 flex justify-end">
        <Button
          type="button"
          onClick={() => {
            setWorkflowStep(2);
            router.push("/scene");
          }}
          className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold px-5 py-2.5 rounded-xl shadow-xs flex items-center gap-2 group transition"
        >
          <span>Proceed to Step 2: Scene Description</span>
          <ArrowRight className="w-4 h-4 text-slate-300 group-hover:translate-x-0.5 transition-transform" />
        </Button>
      </div>
    </div>
  );
}
