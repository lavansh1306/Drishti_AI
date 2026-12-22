"use client";

import React from "react";
import { useVideo } from "@/context/VideoContext";
import {
  Mic,
  Volume2,
  FileText,
  Clock,
  Sparkles,
  Radio,
  Music,
  Activity,
  Waves,
  Quote,
  ShieldAlert,
} from "lucide-react";

export function AudioScenePanel() {
  const { projectData, selectedVideoStem } = useVideo();

  const audioScene = projectData?.stage2?.audio_scene || projectData?.audio_scene;
  const rawTranscriptions = audioScene?.transcription;
  const transcriptions: Array<{ start: number; end: number; text: string; no_speech_prob?: number }> =
    Array.isArray(rawTranscriptions) && rawTranscriptions.length > 0 ? rawTranscriptions : [];

  const rawEvents = audioScene?.events;
  const events: Array<{ label: string; confidence: number; timestamp?: number }> =
    Array.isArray(rawEvents) && rawEvents.length > 0 ? rawEvents : [];

  const metrics = audioScene?.metrics || {};
  const sceneType = audioScene?.acoustic_scene_type || (audioScene?.has_conversation ? "Spoken Dialogue / Conversation Detected" : "Ambient Audio Track");
  const isConversation = Boolean(audioScene?.has_conversation || transcriptions.length > 0);
  const isMusicOnly = audioScene?.category === "music_only" || Boolean(audioScene?.music_notes);

  const summary =
    audioScene?.summary ||
    audioScene?.conversation_description ||
    (selectedVideoStem
      ? `Acoustic environment analysis for ${selectedVideoStem}. ${
          isConversation
            ? "Conversational dialogue and acoustic features extracted."
            : isMusicOnly
            ? "Surveillance audio contains background music only. No human speech detected."
            : "Environmental ambient acoustic telemetry extracted."
        }`
      : "Select a video to view acoustic scene analysis.");

  return (
    <div className="space-y-6">
      {/* Acoustic Classification & Spectral Telemetry Header Bar */}
      <div className="card-white rounded-2xl p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                Acoustic Scene Telemetry & Classification
              </h3>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`px-3 py-1.5 rounded-xl text-xs font-bold border flex items-center gap-1.5 shadow-2xs ${
                isConversation
                  ? "bg-emerald-50 text-emerald-800 border-emerald-300"
                  : isMusicOnly
                  ? "bg-amber-50 text-amber-800 border-amber-300"
                  : "bg-blue-50 text-blue-800 border-blue-300"
              }`}
            >
              {isConversation ? (
                <Mic className="w-3.5 h-3.5 text-emerald-600" />
              ) : isMusicOnly ? (
                <Music className="w-3.5 h-3.5 text-amber-600" />
              ) : (
                <Volume2 className="w-3.5 h-3.5 text-blue-600" />
              )}
              <span>{sceneType}</span>
            </span>
          </div>
        </div>

        {/* Acoustic Metrics Grid */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Signal-to-Noise</span>
              <Activity className="w-3.5 h-3.5 text-slate-600" />
            </div>
            <div className="text-xl font-black font-mono text-slate-900 mt-1">
              {metrics.snr_db !== undefined ? `${metrics.snr_db.toFixed(1)} dB` : "--"}
            </div>
            <div className="text-[10px] text-slate-400 font-mono mt-0.5">Acoustic SNR Ratio</div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Spectral Centroid</span>
              <Waves className="w-3.5 h-3.5 text-slate-600" />
            </div>
            <div className="text-xl font-black font-mono text-slate-900 mt-1">
              {metrics.spectral_centroid_hz !== undefined
                ? `${metrics.spectral_centroid_hz.toFixed(0)} Hz`
                : "--"}
            </div>
            <div className="text-[10px] text-slate-400 font-mono mt-0.5">Brightness Center</div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Dominant Frequency</span>
              <Volume2 className="w-3.5 h-3.5 text-slate-600" />
            </div>
            <div className="text-xl font-black font-mono text-slate-900 mt-1">
              {metrics.dominant_frequency_hz !== undefined
                ? `${metrics.dominant_frequency_hz.toFixed(0)} Hz`
                : "--"}
            </div>
            <div className="text-[10px] text-slate-400 font-mono mt-0.5">Peak Spectral Peak</div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 shadow-2xs">
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Dynamic Range</span>
              <Radio className="w-3.5 h-3.5 text-slate-600" />
            </div>
            <div className="text-xl font-black font-mono text-slate-900 mt-1">
              {metrics.dynamic_range_db !== undefined
                ? `${metrics.dynamic_range_db.toFixed(1)} dB`
                : "--"}
            </div>
            <div className="text-[10px] text-slate-400 font-mono mt-0.5">Peak vs Floor Range</div>
          </div>
        </div>
      </div>

      {/* Speech Transcription & Whisper ASR */}
      <div className="card-white rounded-2xl p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-200 pb-4">
          <div>
            <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
              <span>ASR Speech Transcription</span>
            </h3>
          </div>
          <span className="text-xs font-mono font-bold text-slate-500 bg-slate-100 px-2.5 py-1 rounded-lg border border-slate-200">
            {transcriptions.length} utterance segment{transcriptions.length === 1 ? "" : "s"}
          </span>
        </div>

        {transcriptions.length > 0 ? (
          <div className="space-y-2.5 max-h-[300px] overflow-y-auto pr-1">
            {transcriptions.map((seg, i) => (
              <div
                key={i}
                className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 hover:border-slate-300 transition flex items-start gap-3 shadow-2xs"
              >
                <div className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-xs font-mono font-bold text-slate-700 shrink-0 shadow-2xs">
                  <Clock className="w-3.5 h-3.5 text-slate-400" />
                  <span>
                    {seg.start !== undefined ? seg.start.toFixed(1) : "0.0"}s &ndash;{" "}
                    {seg.end !== undefined ? seg.end.toFixed(1) : "0.0"}s
                  </span>
                </div>
                <div className="space-y-1 flex-1">
                  <p className="text-sm text-slate-900 font-semibold leading-relaxed">
                    &ldquo;{seg.text}&rdquo;
                  </p>
                  {seg.no_speech_prob !== undefined && (
                    <div className="text-[10px] font-mono text-slate-400">
                      speech confidence: {((1 - seg.no_speech_prob) * 100).toFixed(0)}%
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-6 rounded-xl bg-slate-50 border border-slate-200 text-center space-y-1.5">
            <div className="text-xs text-slate-600 font-semibold">
              {isMusicOnly
                ? "Background music track detected — no conversational speech transcribed by Whisper ASR."
                : "No conversational speech segments transcribed for this surveillance stream."}
            </div>
            {audioScene?.music_notes && (
              <p className="text-xs text-slate-500 italic max-w-xl mx-auto">
                &ldquo;{audioScene.music_notes}&rdquo;
              </p>
            )}
          </div>
        )}
      </div>

      {/* Conversational Intelligence Breakdown (If Conversation Present) */}
      {isConversation && (audioScene?.conversation_summary || audioScene?.what_happened_summary) && (
        <div className="card-white rounded-2xl p-6 space-y-4">
          <div className="border-b border-slate-100 pb-4">
            <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
              <span>Conversational Intelligence & What Happened Analysis</span>
            </h3>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {audioScene.conversation_summary && (
              <div className="p-4 rounded-xl bg-emerald-50/60 border border-emerald-200/80 space-y-1.5">
                <span className="text-xs font-bold uppercase tracking-wider text-emerald-800">
                  Dialogue & Social Dynamic Summary
                </span>
                <p className="text-sm text-slate-800 leading-relaxed">
                  {audioScene.conversation_summary}
                </p>
              </div>
            )}

            {audioScene.what_happened_summary && (
              <div className="p-4 rounded-xl bg-blue-50/60 border border-blue-200/80 space-y-1.5">
                <span className="text-xs font-bold uppercase tracking-wider text-blue-800">
                  Action & Narrative Context
                </span>
                <p className="text-sm text-slate-800 leading-relaxed">
                  {audioScene.what_happened_summary}
                </p>
              </div>
            )}
          </div>

          {audioScene.key_dialogue_quotes && audioScene.key_dialogue_quotes.length > 0 && (
            <div className="pt-2 flex flex-wrap items-center gap-2">
              <span className="text-xs font-bold text-slate-500 mr-1">Key Quotes:</span>
              {audioScene.key_dialogue_quotes.map((q, idx) => (
                <span
                  key={idx}
                  className="px-3 py-1 rounded-lg text-xs font-mono font-medium bg-slate-100 border border-slate-200 text-slate-800"
                >
                  &ldquo;{q}&rdquo;
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Acoustic Event Classification & Narrative */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Events */}
        <div className="card-white rounded-2xl p-6 space-y-4">
          <div className="border-b border-slate-200 pb-4">
            <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
              <span>Acoustic Sound Event Detection</span>
            </h3>
          </div>

          {events.length > 0 ? (
            <div className="space-y-2">
              {events.map((evt, i) => (
                <div
                  key={i}
                  className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between"
                >
                  <div className="space-y-0.5">
                    <div className="text-sm font-bold text-slate-800">{evt.label}</div>
                    {evt.timestamp !== undefined && (
                      <div className="text-xs font-mono text-slate-400">
                        t = {evt.timestamp.toFixed(1)}s
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-20 bg-slate-200 h-1.5 rounded-full overflow-hidden">
                      <div
                        className="bg-emerald-500 h-full rounded-full"
                        style={{ width: `${evt.confidence * 100}%` }}
                      />
                    </div>
                    <span className="text-xs font-mono font-bold text-slate-700 w-10 text-right">
                      {(evt.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="p-6 rounded-xl bg-slate-50 border border-slate-200 text-center text-xs text-slate-500 italic">
              No anomalous acoustic transient events flagged for this surveillance stream.
            </div>
          )}
        </div>

        {/* Narrative Summary */}
        <div className="card-white rounded-2xl p-6 space-y-4 flex flex-col justify-between">
          <div className="space-y-3">
            <div className="border-b border-slate-200 pb-4">
              <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
                <span>Auditory Context Summary</span>
              </h3>
            </div>
            <p className="text-sm text-slate-700 leading-relaxed bg-slate-50 p-4 rounded-xl border border-slate-200">
              {summary}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-blue-50 border border-blue-200 text-sm text-blue-900 flex items-center gap-2">
            <FileText className="w-4 h-4 text-blue-600 shrink-0" />
            <span>Audio scene data is unified into Step 3 Multimodal Anomaly Detection</span>
          </div>
        </div>
      </div>
    </div>
  );
}
