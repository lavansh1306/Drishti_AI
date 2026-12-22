"use client";

import React, { useState } from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { X, Check } from "lucide-react";

export function DispatchModal() {
  const { activeModal, closeModal, modalData, selectedVideoStem } = useVideo();
  const [unit, setUnit] = useState("Security Operations Center (SOC)");
  const [priority, setPriority] = useState<"Routine" | "Urgent" | "Immediate">("Immediate");
  const [notes, setNotes] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (activeModal !== "dispatch" || !modalData) return null;

  const title = modalData.title || modalData.incident?.title || "Anomaly Incident Alert";
  const severity = modalData.severity || modalData.incident?.severity || "Warning";
  const timestamp = modalData.timestamp || (modalData.incident?.timestamp_seconds ? `00:${Math.floor(modalData.incident.timestamp_seconds)}` : "00:00");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      if (modalData.onDispatch) modalData.onDispatch();
      if (selectedVideoStem) {
        await api.saveTriageDecision({
          video_stem: selectedVideoStem,
          incident_id: modalData.incident_id || modalData.id || modalData.incident?.id || "inc-dispatch",
          status: "dispatched",
          dispatched_unit: unit,
          priority,
          notes,
        });
      }
      closeModal();
    } catch (err) {
      console.warn("Dispatch decision logged locally:", err);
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
          <h3 className="text-base font-extrabold text-slate-900">Dispatch Response Unit</h3>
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
              {timestamp} · <span className="text-rose-600 font-bold">{severity}</span>
            </div>
          </div>

          {/* Unit selection */}
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-slate-700 block">Response Team / Unit</label>
            <select
              value={unit}
              onChange={(e) => setUnit(e.target.value)}
              className="w-full bg-slate-50 border border-slate-300 rounded-xl px-3 py-2.5 text-xs font-bold text-slate-800 focus:bg-white cursor-pointer"
            >
              <option value="Security Operations Center (SOC)">Security Operations Center (SOC)</option>
              <option value="Emergency Medical Services (EMS)">Emergency Medical Services (EMS)</option>
              <option value="Law Enforcement / Patrol">Law Enforcement / Patrol</option>
              <option value="Traffic & Incident Response">Traffic &amp; Incident Response</option>
              <option value="Facility Security Officer">Facility Security Officer</option>
            </select>
          </div>

          {/* Priority pills */}
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-slate-700 block">Priority</label>
            <div className="grid grid-cols-3 gap-1 bg-slate-100 p-1 rounded-xl text-xs font-bold border border-slate-200">
              <button
                type="button"
                onClick={() => setPriority("Routine")}
                className={`py-1.5 rounded-lg transition ${
                  priority === "Routine" ? "bg-white text-slate-900 shadow-2xs" : "text-slate-600"
                }`}
              >
                Routine
              </button>
              <button
                type="button"
                onClick={() => setPriority("Urgent")}
                className={`py-1.5 rounded-lg transition ${
                  priority === "Urgent" ? "bg-white text-slate-900 shadow-2xs" : "text-slate-600"
                }`}
              >
                Urgent
              </button>
              <button
                type="button"
                onClick={() => setPriority("Immediate")}
                className={`py-1.5 rounded-lg transition ${
                  priority === "Immediate" ? "bg-rose-700 text-white shadow-2xs font-extrabold" : "text-slate-600"
                }`}
              >
                Immediate
              </button>
            </div>
          </div>

          {/* Notes textarea */}
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-slate-700 block">Notes</label>
            <Textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Describe what the unit should check on arrival."
              className="bg-slate-50 text-xs"
            />
          </div>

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
              className="bg-rose-700 hover:bg-rose-800 text-white text-xs font-bold px-5"
            >
              Dispatch
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
