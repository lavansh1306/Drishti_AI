"use client";

import React, { useState, useRef } from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import {
  UploadCloud,
  Film,
  Search,
  CheckCircle2,
  Clock,
  HardDrive,
  FileVideo,
  Check,
} from "lucide-react";

export function VideoSourceTabs() {
  const { videos, selectedVideoStem, selectVideo, refreshVideos } = useVideo();
  const [activeTab, setActiveTab] = useState<"upload" | "library">("upload");
  const [searchQuery, setSearchQuery] = useState("");
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const filteredVideos = videos.filter((v) => {
    const q = searchQuery.toLowerCase();
    return (
      (v.file_name && v.file_name.toLowerCase().includes(q)) ||
      (v.stem && v.stem.toLowerCase().includes(q))
    );
  });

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
      setActiveTab("upload");
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : "Failed to upload video");
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="card-white rounded-2xl p-6 space-y-6">
      {/* Tab Switcher Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h2 className="text-lg font-extrabold text-slate-900 flex items-center gap-2">
            <Film className="w-5 h-5 text-slate-700" />
            <span>Media Source</span>
          </h2>
          <p className="text-sm text-slate-500 mt-0.5">
            Select a surveillance video from the local folder or upload a new camera stream
          </p>
        </div>

        <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl self-start sm:self-auto border border-slate-200">
          <Button
            type="button"
            variant={activeTab === "upload" ? "default" : "ghost"}
            size="sm"
            onClick={() => setActiveTab("upload")}
            className="flex items-center gap-1.5 font-bold text-xs"
          >
            <UploadCloud className="w-3.5 h-3.5" />
            <span>Upload Media</span>
          </Button>
          <Button
            type="button"
            variant={activeTab === "library" ? "default" : "ghost"}
            size="sm"
            onClick={() => setActiveTab("library")}
            className="flex items-center gap-1.5 font-bold text-xs"
          >
            <Film className="w-3.5 h-3.5" />
            <span>Video Library ({videos.length})</span>
          </Button>
          
        </div>
      </div>

      {/* Tab 1: Upload Dropzone */}
      {activeTab === "upload" && (
        <div className="space-y-4">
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
            className={`border-2 border-dashed rounded-2xl p-8 text-center transition cursor-pointer flex flex-col items-center justify-center space-y-3 ${
              isDragOver
                ? "border-slate-800 bg-slate-100"
                : "border-slate-300 hover:border-slate-500 bg-slate-50 hover:bg-slate-100/60"
            }`}
          >
            <input
              type="file"
              ref={fileInputRef}
              accept="video/*,.mp4,.avi,.mov,.mkv,.webm"
              onChange={(e) => handleFileUpload(e.target.files)}
              className="hidden"
            />
            <div className="w-12 h-12 rounded-2xl bg-white border border-slate-200 flex items-center justify-center shadow-xs text-slate-700">
              <UploadCloud className="w-6 h-6" />
            </div>
            <div>
              <p className="text-sm font-bold text-slate-900">
                Click to browse or drag & drop video stream
              </p>
              <p className="text-xs text-slate-500 mt-0.5">
                Supports MP4, AVI, MOV, MKV files up to 500MB
              </p>
            </div>
          </div>

          {isUploading && (
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                <span>Uploading surveillance file...</span>
                <span>{uploadProgress}%</span>
              </div>
              <Progress value={uploadProgress} />
            </div>
          )}

          {uploadError && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-medium">
              {uploadError}
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Video Library Grid */}
      {activeTab === "library" && (
        <div className="space-y-4">
          <div className="relative">
            <Search className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
            <Input
              type="text"
              placeholder="Search available surveillance footage..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10 bg-slate-50 text-sm font-medium"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5 max-h-95 overflow-y-auto pr-1">
            {filteredVideos.map((video) => {
              const isSelected = selectedVideoStem === video.stem;
              return (
                <div
                  key={video.stem}
                  onClick={() => selectVideo(video.stem)}
                  className={`p-3.5 rounded-xl border transition cursor-pointer flex flex-col justify-between group ${
                    isSelected
                      ? "border-slate-900 bg-slate-900 text-white shadow-sm"
                      : "border-slate-200 bg-white hover:border-slate-400 hover:bg-slate-50 text-slate-800"
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <FileVideo
                          className={`w-4 h-4 shrink-0 ${
                            isSelected ? "text-emerald-400" : "text-slate-500"
                          }`}
                        />
                        <h4
                          className={`text-sm font-bold truncate flex-1 min-w-0 ${
                            isSelected ? "text-white" : "text-slate-900"
                          }`}
                          title={video.file_name}
                        >
                          {video.file_name}
                        </h4>
                      </div>
                      {isSelected && (
                        <span className="p-0.5 rounded-full bg-emerald-500 text-slate-950 shrink-0">
                          <Check className="w-3 h-3 stroke-[3]" />
                        </span>
                      )}
                    </div>

                    <div
                      className={`flex flex-wrap items-center gap-x-3 gap-y-1 text-xs ${
                        isSelected ? "text-slate-300" : "text-slate-500"
                      }`}
                    >
                      <span className="flex items-center gap-1">
                        <Clock className="w-3 h-3" />
                        {video.duration_sec}s
                      </span>
                      <span className="flex items-center gap-1">
                        <HardDrive className="w-3 h-3" />
                        {video.file_size_mb || video.size_mb || "--"} MB
                      </span>
                      <span>
                        {video.width}x{video.height}
                      </span>
                    </div>
                  </div>

                  <div className="mt-3 pt-2.5 border-t border-slate-200/40 flex items-center justify-between text-xs">
                    <span
                      className={`font-mono px-2 py-0.5 rounded ${
                        isSelected
                          ? "bg-slate-800 text-slate-300"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {video.fps} FPS
                    </span>
                    <div className="flex items-center gap-1">
                      {video.has_stage1 && (
                        <Badge variant="secondary" className="bg-emerald-100 text-emerald-800 font-bold px-1.5 py-0 text-xs">
                          S1
                        </Badge>
                      )}
                      {video.has_stage2 && (
                        <Badge variant="secondary" className="bg-blue-100 text-blue-800 font-bold px-1.5 py-0 text-xs">
                          S2
                        </Badge>
                      )}
                      {(video.has_stage3 || video.has_stage4) && (
                        <Badge variant="secondary" className="bg-purple-100 text-purple-800 font-bold px-1.5 py-0 text-[10px]">
                          S3
                        </Badge>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}

            {filteredVideos.length === 0 && (
              <div className="col-span-full py-8 text-center text-xs text-slate-400">
                No surveillance footage found matching &quot;{searchQuery}&quot;.
              </div>
            )}
          </div>
        </div>
      )}

      

      {/* Selected Video Summary Bar */}
      {selectedVideoStem && (
        <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span className="font-semibold text-slate-700">Active Video Target:</span>
            <span className="font-bold text-slate-900 font-mono">{selectedVideoStem}</span>
          </div>
        </div>
      )}
    </div>
  );
}
