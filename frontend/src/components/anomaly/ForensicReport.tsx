"use client";

import React, { useState } from "react";
import { useVideo } from "@/context/VideoContext";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { FileText, Copy, Check, Download } from "lucide-react";

export function ForensicReport() {
  const { projectData, selectedVideoStem } = useVideo();
  const [copied, setCopied] = useState(false);

  const s4Report =
    projectData?.stage4?.report_markdown ||
    projectData?.stage4?.markdown_report ||
    "";

  const s3Data =
    projectData?.stage3?.local_vlm ||
    projectData?.stage3?.gemini ||
    projectData?.stage3?.latest;
  const vlmReport =
    s3Data?.report_markdown ||
    s3Data?.markdown_report ||
    (s3Data?.metadata as any)?.executive_summary ||
    s3Data?.summary ||
    "";

  let baseReport = s4Report;
  if (!baseReport && selectedVideoStem) {
    baseReport = `# Anomaly Detection Forensic Report\n**Target Video**: \`${selectedVideoStem}\`\n\n*No Stage 4 anomaly detection report generated yet for this file. Execute the pipeline to run anomaly flagging.*`;
  } else if (!baseReport) {
    baseReport = `# Anomaly Detection Forensic Report\n\n*Please select a surveillance video in Step 1 to inspect forensic findings.*`;
  }

  const report = vlmReport
    ? `${baseReport}\n\n---\n\n# Multimodal Vision-Language Reasoning \n\n${vlmReport}`
    : baseReport;

  const cleanReport = React.useMemo(() => {
    if (!report || typeof report !== "string") return "";
    return report.replace(/file:\/\/.*?\/output\//g, `${process.env.NEXT_PUBLIC_API_URL || ""}/api/media/output/`);
  }, [report]);

  const handleCopy = () => {
    navigator.clipboard.writeText(cleanReport);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    const blob = new Blob([cleanReport], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${selectedVideoStem || "surveillance"}_anomaly_report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="card-white rounded-2xl p-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
            <FileText className="w-4 h-4 text-slate-600" />
            <span>Forensic Anomaly Detection Audit Report</span>
          </h3>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:text-slate-900 hover:bg-slate-50 transition"
            title="Copy Report to Clipboard"
          >
            {copied ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
          </button>
          <button
            type="button"
            onClick={handleDownload}
            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:text-slate-900 hover:bg-slate-50 transition"
            title="Download Report as .md"
          >
            <Download className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="prose max-w-none text-sm text-slate-700 bg-slate-50 p-5 rounded-xl border border-slate-200 leading-relaxed font-sans overflow-x-auto">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            img: ({ src, alt, ...props }) => {
              if (!src || typeof src !== "string" || src.trim() === "") return null;
              let finalSrc: string = src;
              if (finalSrc.startsWith("file://")) {
                const parts = finalSrc.split("/output/");
                if (parts.length > 1) {
                  finalSrc = `${process.env.NEXT_PUBLIC_API_URL || ""}/api/media/output/${parts[1]}`;
                }
              } else if (finalSrc.startsWith("/api/")) {
                finalSrc = `${process.env.NEXT_PUBLIC_API_URL || ""}${finalSrc}`;
              }
              return (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={finalSrc}
                  alt={alt || "Forensic snapshot"}
                  className="rounded-xl border border-slate-200 max-h-80 object-contain my-3 shadow-xs bg-black/5"
                  onError={(e) => {
                    (e.currentTarget as HTMLElement).style.display = "none";
                  }}
                  {...props}
                />
              );
            },
          }}
        >
          {cleanReport}
        </ReactMarkdown>
      </div>
    </div>
  );
}
