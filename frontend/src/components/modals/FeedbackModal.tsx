"use client";

import React, { useState } from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { X } from "lucide-react";

export function FeedbackModal() {
  const { activeModal, closeModal, modalData, selectedVideoStem } = useVideo();
  const [verdict, setVerdict] = useState<"true_positive" | "false_positive">("true_positive");
  const [comment, setComment] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (activeModal !== "feedback" || !modalData) return null;

  const title = modalData.title || modalData.incident?.title || "Incident Detection";
  const severity = modalData.severity || modalData.incident?.severity || "Warning";
  const timestamp = modalData.timestamp || (modalData.incident?.timestamp_seconds ? `00:${Math.floor(modalData.incident.timestamp_seconds)}` : "00:00");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      if (modalData.onFeedback) modalData.onFeedback(verdict);
      if (selectedVideoStem) {
        await api.saveTriageDecision({
          video_stem: selectedVideoStem,
          incident_id: modalData.incident_id || modalData.id || modalData.incident?.id || "inc-feedback",
          status: verdict === "true_positive" ? "acknowledged" : "false_positive",
          notes: `[Verdict: ${verdict}] ${comment}`,
        });
      }
      closeModal();
    } catch (err) {
      console.warn("Feedback saved locally:", err);
      closeModal();
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4 animate-in fade-in duration-150"
      onClick={closeModal}
    >
      <div
        className="bg-white rounded-2xl w-full max-w-md overflow-hidden shadow-2xl border border-slate-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="p-5 border-b border-slate-100 flex items-center justify-between">
          <h3 className="text-base font-extrabold text-slate-900">Was this detection correct?</h3>
          <button
            type="button"
            onClick={closeModal}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {/* Incident info box */}
          <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 font-mono text-xs">
            <div className="font-bold text-slate-900">{title}</div>
            <div className="text-slate-500 font-semibold mt-0.5">
              {timestamp} · <span className="text-amber-600 font-bold">{severity}</span>
            </div>
          </div>

          {/* Dual Verdict Buttons */}
          <div className="grid grid-cols-2 gap-3 pt-1">
            <div
              onClick={() => setVerdict("true_positive")}
              className={`p-3.5 rounded-xl border text-center cursor-pointer transition ${
                verdict === "true_positive"
                  ? "border-emerald-600 bg-emerald-50/50 shadow-2xs ring-1 ring-emerald-600"
                  : "border-slate-200 hover:border-slate-300 bg-white"
              }`}
            >
              <div className="text-xs font-bold text-emerald-800">True positive</div>
              <div className="text-[11px] text-emerald-600 mt-0.5">Real incident</div>
            </div>

            <div
              onClick={() => setVerdict("false_positive")}
              className={`p-3.5 rounded-xl border text-center cursor-pointer transition ${
                verdict === "false_positive"
                  ? "border-slate-800 bg-slate-100 shadow-2xs ring-1 ring-slate-800"
                  : "border-slate-200 hover:border-slate-300 bg-white"
              }`}
            >
              <div className="text-xs font-bold text-slate-900">False positive</div>
              <div className="text-[11px] text-slate-500 mt-0.5">Not an incident</div>
            </div>
          </div>

          {/* Comment (optional) */}
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-slate-700 block">Comment (optional)</label>
            <Textarea
              rows={3}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="Add context to help future detections."
              className="bg-slate-50 text-xs"
            />
          </div>

          <p className="text-[11px] text-slate-500 leading-normal">
            Your answer is used as active-learning feedback to tune detection.
          </p>

          {/* Footer buttons */}
          <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
            <Button
              type="button"
              variant="outline"
              onClick={closeModal}
              className="text-xs font-bold border-slate-300"
            >
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={isSubmitting}
              className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold px-5"
            >
              Submit feedback
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
