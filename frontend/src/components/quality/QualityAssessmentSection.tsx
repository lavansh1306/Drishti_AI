"use client";

import React, { useState } from "react";
import { useVideo } from "@/context/VideoContext";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ShieldAlert,
  ShieldCheck,
  Video,
  Volume2,
  Sparkles,
  Info,
  AlertTriangle,
  RotateCcw,
  CheckCircle2,
} from "lucide-react";

export function QualityAssessmentSection() {
  const { qualityData, selectedVideoStem, refreshQuality, isQualityLoading } = useVideo();
  const [qaTab, setQaTab] = useState<"video" | "audio">("video");

  if (!selectedVideoStem) {
    return (
      <div className="card-white rounded-2xl p-8 text-center space-y-3 border border-dashed border-slate-300">
        <Info className="w-8 h-8 text-slate-400 mx-auto" />
        <h3 className="text-sm font-bold text-slate-700">No Target Surveillance Media Selected</h3>
        <p className="text-xs text-slate-500 max-w-md mx-auto">
          Select a surveillance stream from the library above to initiate automated frame sharpness,
          dynamic range, and acoustic SNR quality assessment.
        </p>
      </div>
    );
  }

  if (isQualityLoading && !qualityData) {
    return (
      <div className="card-white rounded-2xl p-10 text-center space-y-3">
        <div className="w-6 h-6 border-2 border-slate-800 border-t-transparent rounded-full animate-spin mx-auto" />
        <p className="text-xs font-semibold text-slate-600">
          Running automated media quality assessment on {selectedVideoStem}...
        </p>
      </div>
    );
  }

  const vq = qualityData?.video_quality;
  const aq = qualityData?.audio_quality;
  const overallScore = qualityData?.overall_score ?? (qualityData?.video_score ?? 75);
  const isGood = overallScore >= 70;
  const decision = qualityData?.system_decision || (isGood ? "PROCEED_AS_IS" : "NEEDS_ENHANCEMENT");

  return (
    <div className="card-white rounded-2xl p-6 space-y-6">
      {/* Header & Overall Score */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-5">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-lg font-extrabold text-slate-900 tracking-tight">
              Media Quality Score
            </h2>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-3 bg-slate-50 px-4 py-2.5 rounded-xl border border-slate-200 shadow-2xs">
            <div className="text-right">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Composite Score
              </div>
              <div
                className={`text-2xl font-black font-mono leading-none tracking-tight ${
                  isGood ? "text-emerald-600" : "text-amber-600"
                }`}
              >
                {overallScore.toFixed(1)}
                <span className="text-sm font-normal text-slate-400 ml-0.5">/100</span>
              </div>
            </div>
            {isGood ? (
              <div className="w-9 h-9 rounded-xl bg-emerald-100 text-emerald-600 flex items-center justify-center">
                <ShieldCheck className="w-5 h-5" />
              </div>
            ) : (
              <div className="w-9 h-9 rounded-xl bg-amber-100 text-amber-600 flex items-center justify-center">
                <ShieldAlert className="w-5 h-5" />
              </div>
            )}
          </div>

          <Button
            variant="ghost"
            size="icon"
            onClick={() => refreshQuality(true)}
            className="text-slate-500 hover:text-slate-900 rounded-xl"
            title="Force Re-evaluate QA"
          >
            <RotateCcw className="w-4 h-4" />
          </Button>
        </div>
      </div>

      {/* Decision Banner */}
      <div
        className={`p-4 rounded-xl text-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3 border ${
          isGood
            ? "bg-emerald-50/70 border-emerald-200 text-emerald-950"
            : "bg-amber-50/70 border-amber-200 text-amber-950"
        }`}
      >
        <div className="flex items-center gap-2.5">
          <Sparkles className={`w-4 h-4 shrink-0 ${isGood ? "text-slate-600" : "text-amber-600"}`} />
          <span className="leading-relaxed">
            <strong className="font-bold">System Recommendation:</strong>{" "}
            {qualityData?.recommended_mode || (isGood ? "Direct Feed Pass-Through" : "Dynamic Tone Enhancement & Denoising")}
          </span>
        </div>
        <Badge variant="outline" className="bg-white font-mono text-xs font-bold text-slate-800 shadow-2xs self-start sm:self-auto px-2.5 py-1">
          Mode: {qualityData?.recommended_mode || "pass_through"}
        </Badge>
      </div>

      {/* Stream Tabs: Video QA vs Audio QA */}
      <div className="space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-200 overflow-x-auto whitespace-nowrap">
          <button
            type="button"
            onClick={() => setQaTab("video")}
            className={`pb-2.5 px-3.5 text-sm font-bold transition flex items-center gap-2 border-b-2 -mb-px shrink-0 ${
              qaTab === "video"
                ? "border-slate-900 text-slate-900"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Video className="w-4 h-4" />
            <span>Visual Stream Quality</span>
            {qualityData?.video_score !== undefined && (
              <Badge variant="secondary" className="px-2 py-0.5 text-xs font-mono">
                {qualityData.video_score.toFixed(1)}
              </Badge>
            )}
          </button>
          <button
            type="button"
            onClick={() => setQaTab("audio")}
            className={`pb-2.5 px-3.5 text-sm font-bold transition flex items-center gap-2 border-b-2 -mb-px shrink-0 ${
              qaTab === "audio"
                ? "border-slate-900 text-slate-900"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Volume2 className="w-4 h-4" />
            <span>Audio Stream Quality</span>
            {qualityData?.audio_score !== undefined && (
              <Badge variant="secondary" className="px-2 py-0.5 text-xs font-mono">
                {qualityData.audio_score.toFixed(1)}
              </Badge>
            )}
          </button>
        </div>

        {/* Video Quality Tab Content */}
        {qaTab === "video" && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Resolution</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {vq?.resolution || "--"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">FPS</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {vq?.fps !== undefined ? `${vq.fps} fps` : "--"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Sharpness</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {vq?.sharpness !== undefined ? vq.sharpness.toFixed(1) : "--"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Noise Level</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {vq?.noise_level !== undefined ? vq.noise_level.toFixed(2) : "--"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Contrast</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {vq?.contrast !== undefined ? vq.contrast.toFixed(1) : "--"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Bitrate</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {vq?.bitrate_kbps ? `${vq.bitrate_kbps} kbps` : "--"}
                </div>
              </div>
            </div>

            {/* Video Defects & Remedies */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
                <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
                  <span>Detected Video Degradations / Defects</span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {vq?.defects && vq.defects.length > 0 ? (
                    vq.defects.map((d, i) => (
                      <Badge
                        key={i}
                        variant="secondary"
                        className="bg-amber-100 text-amber-800 text-[11px] font-medium border border-amber-200"
                      >
                        {d.label || d.code}
                      </Badge>
                    ))
                  ) : (
                    <span className="text-xs text-slate-500">
                      No critical video degradation detected. Frame sharp and clear.
                    </span>
                  )}
                </div>
              </div>

              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
                <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                  <span>Prescribed Restorative Preprocessing</span>
                </div>
                <ul className="text-xs text-slate-700 space-y-1.5">
                  {vq?.remedies && vq.remedies.length > 0 ? (
                    vq.remedies.map((rem, i) => (
                      <li key={i} className="flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span>{rem}</span>
                      </li>
                    ))
                  ) : (
                    <>
                      <li className="flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span>Zero-DCE curve tone mapping for low-light shadow dynamic recovery</span>
                      </li>
                      <li className="flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span>Spatio-temporal motion-compensated bilateral filtering for shot noise</span>
                      </li>
                    </>
                  )}
                </ul>
              </div>
            </div>
          </div>
        )}

        {/* Audio Quality Tab Content */}
        {qaTab === "audio" && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Sample Rate</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {aq?.has_audio ? `${aq?.sample_rate || 44100} Hz` : "No Audio"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Channels</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {!aq?.has_audio ? "None" : aq?.channels === 2 ? "Stereo (2)" : "Mono (1)"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">SNR Ratio</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {aq?.has_audio && aq?.snr_db !== undefined ? `${aq.snr_db.toFixed(1)} dB` : "--"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Volume RMS</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {aq?.has_audio && aq?.volume_rms_db !== undefined ? `${aq.volume_rms_db.toFixed(1)} dBFS` : "--"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Clipping</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {aq?.has_audio && aq?.clipping_ratio !== undefined ? `${(aq.clipping_ratio * 100).toFixed(2)}%` : "--"}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Mains Hum</div>
                <div className="text-xs font-mono font-bold text-slate-900 mt-1">
                  {!aq?.has_audio ? "None" : aq?.has_hum ? "Detected (50Hz)" : "None"}
                </div>
              </div>
            </div>

            {/* Audio Defects & Remedies */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
                <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
                  <span>Detected Audio Artifacts / Noise</span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {aq?.defects && aq.defects.length > 0 ? (
                    aq.defects.map((d, i) => (
                      <Badge
                        key={i}
                        variant="secondary"
                        className="bg-amber-100 text-amber-800 text-[11px] font-medium border border-amber-200"
                      >
                        {d.label || d.code}
                      </Badge>
                    ))
                  ) : (
                    <span className="text-xs text-slate-500">
                      Clean acoustic profile. Speech frequencies intelligible.
                    </span>
                  )}
                </div>
              </div>

              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
                <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                  <span>Prescribed Restorative Filters</span>
                </div>
                <ul className="text-xs text-slate-700 space-y-1.5">
                  {aq?.remedies && aq.remedies.length > 0 ? (
                    aq.remedies.map((rem, i) => (
                      <li key={i} className="flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span>{rem}</span>
                      </li>
                    ))
                  ) : (
                    <>
                      <li className="flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span>High-pass 85Hz Butterworth filter & 50/60Hz notch harmonic suppression</span>
                      </li>
                      <li className="flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span>Complex-domain STFT denoising & EBU R128 loudness normalization (-23 LUFS)</span>
                      </li>
                    </>
                  )}
                </ul>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
