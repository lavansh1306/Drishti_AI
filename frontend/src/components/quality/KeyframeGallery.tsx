"use client";

import React from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import { Image as ImageIcon, ZoomIn } from "lucide-react";

export function KeyframeGallery() {
  const { projectData, qualityData, openModal } = useVideo();

  // Extract keyframes from projectData or qualityData
  const rawKeyframes =
    qualityData?.media_urls?.sampled_frames ||
    qualityData?.media_urls?.keyframes ||
    projectData?.media_urls?.sampled_frames ||
    projectData?.stage1?.outputs?.video?.frames?.sample_frames ||
    projectData?.stage2?.keyframes ||
    [];

  // Normalize keyframe items
  const keyframes: Array<{ path: string; timestamp?: number }> = rawKeyframes.map(
    (kf: string | { path?: string; image_path?: string; timestamp?: number }) => {
      if (typeof kf === "string") {
        return { path: kf };
      }
      return { path: kf.path || kf.image_path || "", timestamp: kf.timestamp };
    }
  );

  return (
    <div className="card-white rounded-2xl p-6 space-y-4">
      <div className="flex items-center justify-between border-b border-slate-200 pb-4">
        <div>
          <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
            <ImageIcon className="w-4 h-4 text-slate-600" />
            <span>Extracted Representative Keyframes</span>
          </h3>
          <p className="text-sm text-slate-500 mt-0.5">
            Scene change and motion-differential sampled keyframes for visual inspection
          </p>
        </div>
        <span className="text-sm font-mono font-bold text-slate-500">
          {keyframes.length} frames
        </span>
      </div>

      {keyframes.length > 0 ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-3">
          {keyframes.map((kf, i) => {
            const mediaUrl = api.getMediaUrl(kf.path);
            return (
              <div
                key={i}
                onClick={() =>
                  openModal("image", {
                    src: mediaUrl,
                    title: `Keyframe #${i + 1}`,
                    desc: kf.timestamp !== undefined ? `Timestamp: ${kf.timestamp}s` : undefined,
                  })
                }
                className="group relative rounded-xl overflow-hidden border border-slate-200 bg-slate-100 aspect-video cursor-pointer shadow-2xs hover:shadow-md transition"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={mediaUrl}
                  alt={`Keyframe ${i + 1}`}
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-200"
                />
                <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white">
                  <ZoomIn className="w-5 h-5 drop-shadow" />
                </div>
                {kf.timestamp !== undefined && (
                  <span className="absolute bottom-1 right-1 px-1.5 py-0.5 rounded bg-black/70 text-[9px] font-mono text-white">
                    {kf.timestamp.toFixed(1)}s
                  </span>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="py-8 text-center text-xs text-slate-400">
          No keyframes sampled yet. Keyframes are extracted automatically during Stage 1 / Stage 2 analysis.
        </div>
      )}
    </div>
  );
}
