"use client";

import React, { useState } from "react";
import { Eye, Volume2 } from "lucide-react";
import { VisualScenePanel } from "./VisualScenePanel";
import { AudioScenePanel } from "./AudioScenePanel";

export function SceneTabs() {
  const [activeTab, setActiveTab] = useState<"visual" | "audio">("visual");

  return (
    <div className="space-y-6">
      {/* Sub-navigation tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200 overflow-x-auto whitespace-nowrap">
        <button
          type="button"
          onClick={() => setActiveTab("visual")}
          className={`pb-3 px-4 text-sm font-bold transition flex items-center gap-2 border-b-2 -mb-px shrink-0 ${
            activeTab === "visual"
              ? "border-slate-900 text-slate-900"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          <Eye className="w-4 h-4" />
          <span>Visual Scene Description</span>
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("audio")}
          className={`pb-3 px-4 text-sm font-bold transition flex items-center gap-2 border-b-2 -mb-px shrink-0 ${
            activeTab === "audio"
              ? "border-slate-900 text-slate-900"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          <Volume2 className="w-4 h-4" />
          <span>Audio Scene & Transcription</span>
        </button>
      </div>

      {activeTab === "visual" ? <VisualScenePanel /> : <AudioScenePanel />}
    </div>
  );
}
