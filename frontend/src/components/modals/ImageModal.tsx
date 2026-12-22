"use client";

import React, { useState } from "react";
import { useVideo } from "@/context/VideoContext";
import { X, Download, ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";

export function ImageModal() {
  const { activeModal, closeModal, modalData } = useVideo();
  const [currentFrameNum, setCurrentFrameNum] = useState(375);

  if (activeModal !== "image" || !modalData) return null;

  const title = modalData.title || "Keyframe Inspector";
  const timestamp = modalData.timestamp || "00:00";
  const confidence = modalData.confidence !== undefined ? String(modalData.confidence) : "0.90";
  const frameStr = modalData.frame || `0${currentFrameNum}`;
  const segmentStr = modalData.segment || "1 of 64";
  const src = modalData.url || modalData.src;

  const handleDownload = () => {
    if (src) {
      const a = document.createElement("a");
      a.href = src;
      a.download = `keyframe_${timestamp.replace(":", "_")}.png`;
      a.click();
    } else {
      alert("Downloading frame snapshot...");
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/70 backdrop-blur-xs flex items-center justify-center p-4 animate-in fade-in duration-150"
      onClick={closeModal}
    >
      <div
        className="bg-white rounded-2xl w-full max-w-lg overflow-hidden shadow-2xl border border-slate-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="p-5 border-b border-slate-100 flex items-center justify-between">
          <h3 className="text-base font-extrabold text-slate-900">
            Keyframe {timestamp}
          </h3>
          <button
            type="button"
            onClick={closeModal}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-4">
          {/* Keyframe display container with bounding box & arrows */}
          <div className="relative aspect-video bg-slate-200 rounded-xl overflow-hidden border border-slate-300 flex items-center justify-center shadow-inner">
            {src ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={src} alt="Keyframe" className="w-full h-full object-contain" />
            ) : (
              <div className="w-full h-full bg-slate-100 flex items-center justify-center text-xs text-slate-400 font-medium">
                No keyframe image available for this timestamp
              </div>
            )}

            {/* Left/Right Prev/Next Frame Arrows */}
            <button
              type="button"
              onClick={() => setCurrentFrameNum((p) => Math.max(1, p - 1))}
              className="absolute left-3 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-white/90 hover:bg-white text-slate-800 flex items-center justify-center shadow-md border border-slate-200 cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => setCurrentFrameNum((p) => p + 1)}
              className="absolute right-3 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-white/90 hover:bg-white text-slate-800 flex items-center justify-center shadow-md border border-slate-200 cursor-pointer"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          {/* Details Table / Rows */}
          <div className="space-y-2 text-xs divide-y divide-slate-100 font-medium pt-1">
            <div className="flex items-center justify-between pt-1">
              <span className="text-slate-500">Frame</span>
              <span className="font-mono font-bold text-slate-900">{frameStr}</span>
            </div>
            <div className="flex items-center justify-between pt-2">
              <span className="text-slate-500">Detection confidence</span>
              <span className="font-mono font-bold text-slate-900">{confidence}</span>
            </div>
            <div className="flex items-center justify-between pt-2">
              <span className="text-slate-500">Segment</span>
              <span className="font-mono font-bold text-slate-900">{segmentStr}</span>
            </div>
          </div>

          {/* Footer buttons */}
          <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
            <Button
              type="button"
              variant="outline"
              onClick={handleDownload}
              className="text-xs font-bold border-slate-300"
            >
              Download frame
            </Button>
            <Button
              type="button"
              onClick={closeModal}
              className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold px-5"
            >
              Close
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
