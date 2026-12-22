"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useVideo } from "@/context/VideoContext";
import { api } from "@/lib/api";
import { IncidentItem } from "@/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  AlertCircle,
  Clock,
  MessageSquareWarning,
  Check,
  Filter,
  Image as ImageIcon,
} from "lucide-react";

interface IncidentTriageQueueProps {
  onJumpToTimestamp: (seconds: number) => void;
}

export function IncidentTriageQueue({ onJumpToTimestamp }: IncidentTriageQueueProps) {
  const { projectData, openModal, selectedVideoStem } = useVideo();

  // Severity condition dropdown filter
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [acknowledgedIds, setAcknowledgedIds] = useState<Set<string | number>>(new Set());

  // Load persistent triage logs from projectData
  useEffect(() => {
    if (projectData?.triage_log) {
      const keys = Object.keys(projectData.triage_log);
      setAcknowledgedIds((prev) => new Set([...prev, ...keys]));
    }
  }, [projectData?.triage_log]);

  const incidentsList =
    projectData?.unified_anomalies ||
    projectData?.stage4?.anomaly_events ||
    projectData?.stage4?.anomalies ||
    projectData?.stage3?.local_vlm?.metadata?.flagged_incidents ||
    projectData?.stage3?.latest?.metadata?.flagged_incidents ||
    [];

  const rawIncidents: IncidentItem[] = useMemo(
    () => (Array.isArray(incidentsList) ? incidentsList : []),
    [incidentsList]
  );

  // Compute severity counts
  const counts = useMemo(() => {
    let critical = 0;
    let warning = 0;
    let medium = 0;
    let low = 0;

    rawIncidents.forEach((inc) => {
      const sev = (inc.severity || "low").toLowerCase();
      if (sev.includes("crit")) critical++;
      else if (sev.includes("warn") || sev.includes("high")) warning++;
      else if (sev.includes("med") || sev.includes("mod")) medium++;
      else low++;
    });

    return { critical, warning, medium, low };
  }, [rawIncidents]);

  // Priority ranking: Critical (4) > Warning/High (3) > Medium/Moderate (2) > Low/Info (1)
  const getSeverityRank = (severity: string | undefined): number => {
    const s = (severity || "").toLowerCase();
    if (s.includes("crit")) return 4;
    if (s.includes("warn") || s.includes("high")) return 3;
    if (s.includes("med") || s.includes("mod")) return 2;
    if (s.includes("low") || s.includes("info")) return 1;
    return 0;
  };

  // Filter and sort incidents: Critical first, then Warning, then Medium, then Low
  const filteredIncidents = useMemo(() => {
    const list = rawIncidents.filter((inc) => {
      if (severityFilter === "all") return true;
      const sev = (inc.severity || "low").toLowerCase();
      if (severityFilter === "critical") return sev.includes("crit");
      if (severityFilter === "warning") return sev.includes("warn") || sev.includes("high");
      if (severityFilter === "medium") return sev.includes("med") || sev.includes("mod");
      if (severityFilter === "low") return sev.includes("low") || sev.includes("info");
      return sev.includes(severityFilter);
    });

    return list.sort((a, b) => {
      // 1. Primary order: Critical first, then Warning, then Medium, then Low
      const rankDiff = getSeverityRank(b.severity) - getSeverityRank(a.severity);
      if (rankDiff !== 0) return rankDiff;

      // 2. Secondary order: Earliest timestamp first
      return (a.timestamp_seconds ?? 0) - (b.timestamp_seconds ?? 0);
    });
  }, [rawIncidents, severityFilter]);

  const handleAcknowledge = async (inc: IncidentItem, id: string | number) => {
    setAcknowledgedIds((prev) => new Set([...prev, id]));
    if (selectedVideoStem) {
      try {
        await api.saveTriageDecision({
          video_stem: selectedVideoStem,
          incident_id: id,
          status: "acknowledged",
        });
      } catch (err) {
        console.error("Failed to record triage acknowledge:", err);
      }
    }
  };

  const formatSeconds = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${s.toString().padStart(2, "0")}`;
  };

  return (
    <div className="card-white rounded-2xl p-6 space-y-4">
      {/* Header Bar with Severity Condition Dropdown Filter */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
            <span>Anomaly &amp; Incident Triage</span>
          </h3>
        </div>

        {/* Severity Condition Dropdown Filter */}
        <div className="flex items-center gap-2 self-start sm:self-auto">
          <label
            htmlFor="triage-severity-select"
            className="text-xs font-bold text-slate-600 flex items-center gap-1.5 shrink-0"
          >
            <Filter className="w-3.5 h-3.5 text-slate-400" />
          </label>
          <select
            id="triage-severity-select"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="bg-white border border-slate-300 rounded-xl px-3 py-1.5 text-xs font-bold text-slate-800 shadow-2xs hover:border-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-400 cursor-pointer"
          >
            <option value="all">All Severities ({rawIncidents.length})</option>
            <option value="critical">Critical ({counts.critical})</option>
            <option value="warning">Warning ({counts.warning})</option>
            <option value="medium">Medium ({counts.medium})</option>
            <option value="low">Low / Info ({counts.low})</option>
          </select>
        </div>
      </div>

      {/* Incident Cards List: exactly 4 cards visible, then scrollable */}
      <div className="space-y-3 max-h-[610px] overflow-y-auto pr-1">
        {filteredIncidents.length === 0 ? (
          <div className="p-8 rounded-xl bg-slate-50 border border-slate-200 text-center space-y-2">
            <p className="text-xs text-slate-500 italic">
              {rawIncidents.length === 0
                ? "No incident anomalies flagged for this surveillance footage."
                : `No incident anomalies found matching the "${severityFilter}" severity condition.`}
            </p>
            {severityFilter !== "all" && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setSeverityFilter("all")}
                className="text-xs h-7 px-3 font-semibold mt-1"
              >
                Show All Severities
              </Button>
            )}
          </div>
        ) : (
          filteredIncidents.map((inc, i) => {
            const id = inc.id || inc.anomaly_id || `inc-${i}`;
            const isAck = acknowledgedIds.has(id);
            const sev = (inc.severity || "low").toLowerCase();
            const isCrit = sev.includes("crit");
            const isWarn = sev.includes("warn") || sev.includes("high");
            const isMed = sev.includes("med") || sev.includes("mod");

            const screenshotSrc = inc.screenshot_url
              ? inc.screenshot_url.startsWith("/api/")
                ? `${process.env.NEXT_PUBLIC_API_URL || ""}${inc.screenshot_url}`
                : inc.screenshot_url
              : null;

            return (
              <div
                key={id}
                className={`p-3.5 rounded-xl border transition flex flex-col sm:flex-row sm:items-start justify-between gap-3.5 ${
                  isAck
                    ? "bg-emerald-50/40 border-slate-300"
                    : isCrit
                    ? "bg-white border-rose-300 shadow-2xs"
                    : isWarn
                    ? "bg-white border-amber-300 shadow-2xs"
                    : isMed
                    ? "bg-white border-blue-300 shadow-2xs"
                    : "bg-white border-green-200"
                }`}
              >
                <div className="space-y-2 flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge
                      variant={isCrit ? "destructive" : "secondary"}
                      className={`text-xs font-bold uppercase tracking-wider ${
                        isCrit
                          ? "bg-rose-100 text-rose-800 border border-rose-200"
                          : isWarn
                          ? "bg-amber-100 text-amber-800 border border-amber-200"
                          : isMed
                          ? "bg-blue-100 text-blue-800 border border-blue-200"
                          : "bg-green-100 text-green-800 border border-green-200"
                      }`}
                    >
                      {inc.severity}
                    </Badge>

                    <button
                      type="button"
                      onClick={() => onJumpToTimestamp(inc.timestamp_seconds)}
                      className="flex items-center gap-1 px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 border border-slate-200 text-xs font-mono font-bold text-slate-700 transition cursor-pointer"
                      title="Jump video player to this timestamp"
                    >
                      <Clock className="w-3 h-3 text-slate-500" />
                      <span>{formatSeconds(inc.timestamp_seconds)}</span>
                    </button>

                    {inc.confidence !== undefined && (
                      <span className="text-xs font-mono text-slate-500 bg-slate-50 px-2 py-0.5 rounded border border-slate-200">
                        Conf: {(inc.confidence * 100).toFixed(0)}%
                      </span>
                    )}

                    {isAck && (
                      <span className="text-[11px] font-bold text-emerald-700 bg-emerald-100 px-2 py-0.5 rounded border border-emerald-300 flex items-center gap-1">
                        <Check className="w-3 h-3" />
                        <span>Acknowledged</span>
                      </span>
                    )}

                    {inc.anomaly_type && (
                      <span className="text-[10px] font-mono text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200">
                        {inc.anomaly_type}
                      </span>
                    )}
                  </div>

                  <div className="flex items-start gap-3">
                    {/* Optional Snapshot Thumbnail */}
                    {screenshotSrc && (
                      <div
                        className="w-16 h-12 rounded-lg overflow-hidden border border-slate-200 bg-black shrink-0 cursor-pointer group relative shadow-2xs"
                        onClick={() =>
                          openModal("image", {
                            src: screenshotSrc,
                            title: inc.title || inc.incident_title || "Anomaly Snapshot",
                            desc: `Timestamp: ${formatSeconds(inc.timestamp_seconds)} | Severity: ${inc.severity}`,
                          })
                        }
                        title="Click to view full snapshot"
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={screenshotSrc}
                          alt="Incident Snapshot"
                          className="w-full h-full object-cover group-hover:scale-105 transition"
                          onError={(e) => {
                            (e.currentTarget as HTMLElement).style.display = "none";
                          }}
                        />
                        <div className="absolute inset-0 bg-black/30 opacity-0 group-hover:opacity-100 transition flex items-center justify-center">
                          <ImageIcon className="w-3.5 h-3.5 text-white" />
                        </div>
                      </div>
                    )}

                    <div className="space-y-0.5 flex-1 min-w-0">
                      <h4 className="text-sm font-bold text-slate-900 truncate">
                        {inc.title || inc.incident_title || "Anomaly Event"}
                      </h4>
                      <p className="text-xs text-slate-600 leading-relaxed line-clamp-2">
                        {inc.description}
                      </p>
                    </div>
                  </div>
                </div>

                {/* Action Buttons: Acknowledge & Feedback */}
                <div className="flex flex-wrap sm:flex-col items-stretch gap-1.5 shrink-0 w-full sm:w-28 self-end sm:self-start">
                  <Button
                    size="sm"
                    variant={isAck ? "secondary" : "outline"}
                    onClick={() => handleAcknowledge(inc, id)}
                    disabled={isAck}
                    className="w-full text-xs font-semibold h-7.5"
                  >
                    <Check className="w-3.5 h-3.5 mr-1" />
                    <span>{isAck ? "Acknowledged" : "Acknowledge"}</span>
                  </Button>

                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => openModal("feedback", { incident: inc })}
                    className="w-full text-[11px] text-slate-500 h-6.5"
                  >
                    <MessageSquareWarning className="w-3 h-3 mr-1" />
                    <span>Feedback</span>
                  </Button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
