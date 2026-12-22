import os
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np
import soundfile as sf
from scipy import signal
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

logger = logging.getLogger(__name__)


class AudioSceneAnalyzer:
    """
    Analyzes audio streams to produce:
    1. Acoustic Scene Classification (e.g., Urban Street, Quiet Interior, High-Energy)
    2. Comprehensive Natural Language Audio Scene Narrative Description
    3. Acoustic telemetry (SNR, RMS energy, noise floor, dynamic range, clipping)
    4. Frequency-Domain STFT Spectrogram Generation & Telemetry (Centroid, Rolloff, Peak Freq)
    5. Frame-aligned audio energy envelope for UI waveform rendering
    6. Sudden acoustic anomaly spikes (bursts/impacts)
    """

    def __init__(self, energy_envelope_points: int = 240, whisper_model: str = "base"):
        self.energy_envelope_points = energy_envelope_points
        self.whisper_model_size = whisper_model

    def generate_spectrogram(
        self,
        audio_path: Union[str, Path],
        output_png_path: Union[str, Path],
        video_duration_sec: Optional[float] = None,
        overwrite: bool = False,
    ) -> Optional[str]:
        """
        Generate and persist an STFT frequency-time spectrogram PNG plot.
        Optimized with downsampling and imshow for sub-second rendering.
        """
        output_png_path = Path(output_png_path).resolve()
        if output_png_path.exists() and not overwrite:
            return str(output_png_path)

        audio_path = Path(audio_path).resolve()
        if not audio_path.exists():
            logger.warning(f"Cannot generate spectrogram: audio file does not exist at {audio_path}")
            return None

        try:
            data, sr = sf.read(str(audio_path))
            if len(data) == 0:
                return None

            if data.ndim > 1:
                mono = np.mean(data, axis=1)
            else:
                mono = data

            # Downsample to ~22,050 Hz to accelerate STFT FFT without sacrificing perceptual frequencies
            target_sr = 22050
            if sr > target_sr:
                step = int(sr // target_sr)
                mono = mono[::step]
                sr = sr // step

            nperseg = min(1024, len(mono))
            noverlap = nperseg // 2

            f, t, Sxx = signal.spectrogram(
                mono,
                fs=sr,
                nperseg=nperseg,
                noverlap=noverlap,
                scaling='spectrum'
            )

            # Convert to decibels relative to peak
            Sxx_db = 10 * np.log10(np.maximum(Sxx, 1e-10))
            vmax = float(np.percentile(Sxx_db, 99.5))
            vmin = vmax - 60.0  # 60 dB dynamic range floor

            # Determine temporal bounds
            max_t = video_duration_sec if (video_duration_sec and video_duration_sec > 0) else (float(t[-1]) if len(t) > 0 else 1.0)
            max_f_khz = (sr / 2.0) / 1000.0

            fig = plt.figure(figsize=(10, 2.6), dpi=120)
            fig.patch.set_facecolor('#090d16')

            # Deterministic coordinates [left, bottom, width, height]
            # Main plot starts at exactly 7.0% (left=0.07) and ends at exactly 90.0% (0.07 + 0.83 = 0.90)
            ax = fig.add_axes([0.07, 0.20, 0.83, 0.72])
            ax.set_facecolor('#090d16')

            im = ax.imshow(
                Sxx_db,
                aspect='auto',
                origin='lower',
                extent=[0, max_t, 0, max_f_khz],
                cmap='inferno',
                vmin=vmin,
                vmax=vmax,
                interpolation='nearest'
            )

            ax.set_ylabel('Freq (kHz)', color='#94a3b8', fontsize=8, fontweight='bold')
            ax.set_xlabel('Time (seconds)', color='#94a3b8', fontsize=8, fontweight='bold')
            ax.tick_params(colors='#94a3b8', labelsize=8)
            for spine in ax.spines.values():
                spine.set_color('#1e293b')

            # Colorbar placed strictly on the right side from 91.5% to 93.5%
            cbar_ax = fig.add_axes([0.915, 0.20, 0.02, 0.72])
            cbar = fig.colorbar(im, cax=cbar_ax)
            cbar.set_label('Energy (dB)', color='#94a3b8', fontsize=8)
            cbar.ax.yaxis.set_tick_params(color='#94a3b8', labelsize=7)
            plt.setp(plt.getp(cbar.ax.axes, 'yticklabels'), color='#94a3b8', fontsize=7)
            cbar.outline.set_edgecolor('#1e293b')

            output_png_path.parent.mkdir(parents=True, exist_ok=True)
            plt.savefig(str(output_png_path), facecolor=fig.get_facecolor(), edgecolor='none')
            plt.close(fig)
            return str(output_png_path)
        except Exception as e:
            logger.error(f"Failed to generate spectrogram for {audio_path}: {e}")
            return None

    def analyze_audio_file(
        self,
        audio_path: Union[str, Path],
        video_duration_sec: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Extract acoustic scene description and properties from a WAV audio file.
        """
        audio_path = Path(audio_path).resolve()
        if not audio_path.exists():
            return self._empty_response("Audio file does not exist.")

        try:
            data, sr = sf.read(str(audio_path))
            if len(data) == 0:
                return self._empty_response("Audio stream contains 0 samples.")

            # Convert to mono if multi-channel
            if data.ndim > 1:
                channels = data.shape[1]
                mono = np.mean(data, axis=1)
            else:
                channels = 1
                mono = data

            total_samples = len(mono)
            duration_sec = round(total_samples / sr, 2)
            if video_duration_sec and video_duration_sec > 0:
                duration_sec = round(video_duration_sec, 2)

            # Compute fundamental acoustic metrics
            rms = float(np.sqrt(np.mean(mono ** 2)))
            peak = float(np.max(np.abs(mono)))
            clipping_rate = float(np.mean(np.abs(mono) >= 0.98) * 100.0)

            # Frame energy distribution (50ms chunks)
            chunk_size = max(1, int(sr * 0.05))
            num_chunks = total_samples // chunk_size
            if num_chunks > 0:
                chunks = mono[:num_chunks * chunk_size].reshape(num_chunks, chunk_size)
                chunk_energies = np.sqrt(np.mean(chunks ** 2, axis=1))

                noise_floor = float(np.percentile(chunk_energies, 15))
                signal_energy = float(np.percentile(chunk_energies, 85))
                snr_ratio = signal_energy / max(noise_floor, 1e-6)
                snr_db = round(float(10.0 * np.log10(max(snr_ratio, 1.0))), 2)

                dynamic_range_db = round(float(20.0 * np.log10(max(peak / max(noise_floor, 1e-5), 1.0))), 2)
                active_ratio = round(float(np.mean(chunk_energies > (noise_floor * 2.2)) * 100.0), 1)
            else:
                chunk_energies = np.array([rms], dtype=np.float32)
                noise_floor = 1e-4
                snr_db = 15.0
                dynamic_range_db = 20.0
                active_ratio = 10.0

            # Energy Envelope for legacy compatibility
            pts = max(20, min(self.energy_envelope_points, len(chunk_energies)))
            indices = np.linspace(0, len(chunk_energies) - 1, pts, dtype=int)
            sampled_energies = chunk_energies[indices]
            max_sampled = float(np.max(sampled_energies)) if len(sampled_energies) > 0 else 1.0
            if max_sampled > 0:
                norm_envelope = [round(float(e / max_sampled), 3) for e in sampled_energies]
            else:
                norm_envelope = [0.0] * pts

            # Audacity-style Waveform Data: Downsampled Min, Max, and RMS values
            # 600 points gives sub-pixel precision across standard desktop displays
            num_waveform_pts = min(600, max(60, total_samples // 100))
            if total_samples >= num_waveform_pts and num_waveform_pts > 0:
                chunk_len = total_samples // num_waveform_pts
                mono_trimmed = mono[:num_waveform_pts * chunk_len].reshape(num_waveform_pts, chunk_len)
                p_max = np.max(mono_trimmed, axis=1)
                p_min = np.min(mono_trimmed, axis=1)
                r_band = np.sqrt(np.mean(mono_trimmed ** 2, axis=1))
                waveform_data = {
                    "peaks_max": [round(float(x), 4) for x in p_max],
                    "peaks_min": [round(float(x), 4) for x in p_min],
                    "rms": [round(float(x), 4) for x in r_band],
                }
            else:
                waveform_data = {
                    "peaks_max": norm_envelope,
                    "peaks_min": [-round(float(x), 4) for x in norm_envelope],
                    "rms": [round(float(x * 0.55), 4) for x in norm_envelope],
                }

            # Compute Spectral Telemetry (Centroid, Dominant Frequency, Rolloff) via STFT
            try:
                target_sr = 22050
                if sr > target_sr:
                    step = int(sr // target_sr)
                    mono_ds = mono[::step]
                    sr_ds = sr // step
                else:
                    mono_ds = mono
                    sr_ds = sr

                nperseg = min(1024, len(mono_ds))
                noverlap = nperseg // 2
                f, t, Sxx = signal.spectrogram(mono_ds, fs=sr_ds, nperseg=nperseg, noverlap=noverlap, scaling='spectrum')
                mean_spectrum = np.mean(Sxx, axis=1)
                total_energy = np.sum(mean_spectrum)
                if total_energy > 0:
                    spectral_centroid = float(np.sum(f * mean_spectrum) / total_energy)
                    dominant_freq = float(f[np.argmax(mean_spectrum)])
                    cumsum = np.cumsum(mean_spectrum)
                    rolloff_idx = np.searchsorted(cumsum, 0.85 * total_energy)
                    spectral_rolloff = float(f[min(rolloff_idx, len(f) - 1)])
                else:
                    spectral_centroid, dominant_freq, spectral_rolloff = 0.0, 0.0, 0.0
            except Exception as e:
                logger.warning(f"Could not compute spectral metrics: {e}")
                spectral_centroid, dominant_freq, spectral_rolloff = 0.0, 0.0, 0.0

            # Classify Acoustic Scene Type
            is_high_freq_hiss = (spectral_centroid > 5500.0 or (dominant_freq >= 6000.0 and dominant_freq <= 14000.0)) and rms > 0.02
            if is_high_freq_hiss:
                scene_type = "High-Frequency Acoustic Anomaly / Hiss"
                noise_desc = "continuous high-frequency hiss or sharp tonal audio signal"
            elif snr_db < 6.0 and rms > 0.04:
                scene_type = "High-Energy Ambient Soundscape (Continuous Background Noise)"
                noise_desc = "continuous low-frequency traffic, mechanical, or environmental rumble"
            elif snr_db < 10.0:
                scene_type = "Moderate Ambient Environment (Steady Background Noise)"
                noise_desc = "steady environmental background ambience and ventilation noise"
            elif snr_db >= 20.0 and rms < 0.03:
                scene_type = "Quiet Indoor / Low-Noise Environment"
                noise_desc = "minimal background interference and low acoustic reflections"
            elif dynamic_range_db > 24.0 or peak > 0.65:
                scene_type = "Dynamic Soundscape (Sudden Acoustic Transients)"
                noise_desc = "noticeable dynamic shifts with sudden impact sounds or loud transients"
            else:
                scene_type = "Standard Environmental Acoustic Space"
                noise_desc = "balanced baseline environmental sound"

            # Detect Acoustic Anomaly Spikes
            mean_energy = float(np.mean(chunk_energies))
            spike_threshold = max(mean_energy * 2.5, 0.15)
            chunk_duration_sec = 0.05
            acoustic_anomalies = []
            
            in_spike = False
            spike_start_sec = 0.0
            peak_spike_energy = 0.0

            for c_idx, energy in enumerate(chunk_energies):
                curr_sec = c_idx * chunk_duration_sec
                if energy >= spike_threshold:
                    if not in_spike:
                        in_spike = True
                        spike_start_sec = curr_sec
                        peak_spike_energy = energy
                    else:
                        peak_spike_energy = max(peak_spike_energy, energy)
                else:
                    if in_spike:
                        spike_duration = curr_sec - spike_start_sec
                        if spike_duration >= 0.15:  # At least 150ms
                            # Determine acoustic anomaly type
                            if is_high_freq_hiss or spectral_centroid > 5000:
                                anom_type = "high_frequency_acoustic_hiss"
                                anom_desc = f"High-frequency acoustic transient at {spike_start_sec:.1f}s (peak {peak_spike_energy:.2f} RMS, centroid {spectral_centroid:.0f}Hz)."
                            elif peak_spike_energy > 0.5:
                                anom_type = "sudden_impact_or_acoustic_burst"
                                anom_desc = f"Sharp acoustic impact / loud transient burst at {spike_start_sec:.1f}s peaking at {peak_spike_energy:.2f} RMS."
                            else:
                                anom_type = "acoustic_energy_surge"
                                anom_desc = f"Acoustic energy surge detected at {spike_start_sec:.1f}s peaking at {peak_spike_energy:.2f} RMS energy."

                            acoustic_anomalies.append({
                                "anomaly_id": f"AUDIO_SPIKE_{len(acoustic_anomalies)+1:02d}",
                                "anomaly_type": anom_type,
                                "start_time_seconds": round(spike_start_sec, 2),
                                "end_time_seconds": round(curr_sec, 2),
                                "duration_seconds": round(spike_duration, 2),
                                "peak_energy": round(float(peak_spike_energy), 3),
                                "severity": "Warning" if peak_spike_energy < 0.5 else "Critical",
                                "description": anom_desc,
                            })
                        in_spike = False

            if in_spike:
                spike_duration = duration_sec - spike_start_sec
                if spike_duration >= 0.15:
                    if is_high_freq_hiss or spectral_centroid > 5000:
                        anom_type = "high_frequency_acoustic_hiss"
                        anom_desc = f"High-frequency acoustic transient at {spike_start_sec:.1f}s (peak {peak_spike_energy:.2f} RMS)."
                    elif peak_spike_energy > 0.5:
                        anom_type = "sudden_impact_or_acoustic_burst"
                        anom_desc = f"Sharp acoustic impact / burst transient at {spike_start_sec:.1f}s peaking at {peak_spike_energy:.2f} RMS."
                    else:
                        anom_type = "acoustic_energy_surge"
                        anom_desc = f"Acoustic energy surge detected at {spike_start_sec:.1f}s peaking at {peak_spike_energy:.2f} RMS energy."

                    acoustic_anomalies.append({
                        "anomaly_id": f"AUDIO_SPIKE_{len(acoustic_anomalies)+1:02d}",
                        "anomaly_type": anom_type,
                        "start_time_seconds": round(spike_start_sec, 2),
                        "end_time_seconds": round(duration_sec, 2),
                        "duration_seconds": round(spike_duration, 2),
                        "peak_energy": round(float(peak_spike_energy), 3),
                        "severity": "Warning" if peak_spike_energy < 0.5 else "Critical",
                        "description": anom_desc,
                    })

            # Auto-generate and cache Spectrogram PNG
            spectrogram_url = None
            try:
                stem_clean = audio_path.stem.replace('_audio_enhanced', '').replace('_audio', '')
                spectrogram_file = audio_path.parent / f"{stem_clean}_spectrogram.png"
                self.generate_spectrogram(audio_path, spectrogram_file, video_duration_sec=duration_sec)
                if spectrogram_file.exists():
                    spectrogram_url = f"/api/audio/spectrogram/{stem_clean}"
            except Exception as e:
                logger.warning(f"Spectrogram generation skipped: {e}")

            # Analyze Speech / Conversation vs Music-Only Content
            conv_analysis = self.analyze_conversation_content(audio_path, video_duration_sec=duration_sec)

            # Assemble Acoustic Scene Description & Narrative based on Content
            if conv_analysis.get("has_conversation"):
                scene_type = "Spoken Dialogue / Conversation Detected"
                narrative = conv_analysis.get("conversation_description") or (
                    f"Spoken conversation detected: {conv_analysis.get('conversation_summary', '')}"
                )
            elif conv_analysis.get("is_music_only") or conv_analysis.get("category") == "music_only":
                scene_type = "Music Only (No Conversation)"
                notes = conv_analysis.get("music_notes") or "Background music track detected without speech or conversation."
                narrative = f"The audio track contains background music only. Conversation description and dialogue summarization are omitted since no spoken dialogue is present. {notes}"
            elif conv_analysis.get("category") == "silent":
                scene_type = "Silent Audio Track"
                narrative = "The surveillance audio track is silent with no audible dialogue or background sound."
            else:
                scene_type = "Environmental Ambient Sounds (No Conversation)"
                narrative = "Ambient acoustic environment detected without spoken dialogue. Conversation description is omitted."

            return {
                "has_audio": True,
                "duration_seconds": duration_sec,
                "sample_rate_hz": sr,
                "channels": channels,
                "acoustic_scene_type": scene_type,
                "acoustic_scene_description": narrative,
                "conversation_analysis": conv_analysis,
                "metrics": {
                    "snr_db": snr_db,
                    "rms_level": round(rms, 4),
                    "peak_amplitude": round(peak, 4),
                    "noise_floor": round(float(noise_floor), 4),
                    "dynamic_range_db": dynamic_range_db,
                    "active_sound_ratio_pct": active_ratio,
                    "clipping_rate_pct": round(clipping_rate, 2),
                    "spectral_centroid_hz": round(spectral_centroid, 1),
                    "dominant_frequency_hz": round(dominant_freq, 1),
                    "spectral_rolloff_hz": round(spectral_rolloff, 1),
                },
                "spectrogram_url": spectrogram_url,
                "spectrogram_bounds": {
                    "left_pct": 7.0,
                    "right_pct": 90.0,
                    "top_pct": 8.0,
                    "bottom_pct": 80.0,
                },
                "energy_envelope": norm_envelope,
                "waveform_data": waveform_data,
                "acoustic_anomalies": acoustic_anomalies,
            }

        except Exception as e:
            logger.error(f"Error analyzing audio file {audio_path}: {e}")
            return self._empty_response(f"Audio analysis error: {e}")

    def analyze_conversation_content(
        self,
        audio_path: Union[str, Path],
        video_duration_sec: Optional[float] = None,
        force_reanalyze: bool = False,
    ) -> Dict[str, Any]:
        """
        Analyze audio track using Whisper ASR and Voice Activity Detection (VAD)
        for spoken dialogue/conversation vs music-only vs ambient/silence.
        Checks for cached {stem}_audio_conversation.json first, and queries Whisper/Gemini if needed.
        """
        audio_path = Path(audio_path).resolve()
        stem = audio_path.name.replace("_audio_enhanced.wav", "").replace("_audio.wav", "").replace(".wav", "")
        cached_file = audio_path.parent / f"{stem}_audio_conversation.json"
        if not cached_file.exists():
            stem_simple = stem.split("_")[0]
            cand = audio_path.parent / f"{stem_simple}_audio_conversation.json"
            if cand.exists():
                cached_file = cand

        if cached_file.exists() and not force_reanalyze:
            try:
                with open(cached_file, "r", encoding="utf-8") as f:
                    cached_data = json.load(f)
                    if cached_data.get("whisper_segments") is not None or cached_data.get("category"):
                        return cached_data
            except Exception as e:
                logger.warning(f"Failed to load cached conversation json from {cached_file}: {e}")

        # Default fallback structure
        fallback = {
            "category": "ambient_noise_only",
            "has_conversation": False,
            "is_music_only": False,
            "conversation_description": None,
            "conversation_summary": None,
            "transcript": None,
            "asr_engine": f"Whisper ({self.whisper_model_size})",
            "whisper_language": None,
            "whisper_segments": [],
            "music_notes": None,
        }

        if not audio_path.exists() or audio_path.stat().st_size == 0:
            fallback["category"] = "silent"
            return fallback

        # 1. Run local Whisper ASR & Voice Activity Detection (VAD)
        whisper_res = None
        try:
            try:
                from .whisper_transcriber import WhisperAudioTranscriber
            except (ImportError, ValueError):
                from whisper_transcriber import WhisperAudioTranscriber
            transcriber = WhisperAudioTranscriber(model_size=self.whisper_model_size)
            whisper_res = transcriber.transcribe(audio_path)
            logger.info(f"Whisper transcribed {audio_path.name}: has_speech={whisper_res.get('has_speech')}, lang={whisper_res.get('language')}, segments={len(whisper_res.get('segments', []))}")
        except Exception as we:
            logger.warning(f"Whisper transcription failed for {audio_path}: {we}")

        has_speech = whisper_res.get("has_speech", False) if whisper_res else False
        whisper_transcript = whisper_res.get("full_transcript", "") if whisper_res else ""
        whisper_segments = whisper_res.get("segments", []) if whisper_res else []
        whisper_language = whisper_res.get("language") if whisper_res else None

        # 2. Case A: Whisper detected NO spoken speech segments -> Music or Ambient
        if not has_speech:
            category = "music_only"
            music_notes = "Audio contains background music track. No speech or spoken utterances detected by Whisper ASR."
            result = {
                "category": category,
                "has_conversation": False,
                "is_music_only": True,
                "conversation_description": None,
                "conversation_summary": None,
                "transcript": None,
                "asr_engine": f"Whisper ({self.whisper_model_size})",
                "whisper_language": whisper_language,
                "whisper_segments": [],
                "music_notes": music_notes,
            }
            try:
                with open(cached_file, "w", encoding="utf-8") as f:
                    json.dump(result, f, indent=2)
            except Exception as ce:
                logger.warning(f"Could not cache conversation json: {ce}")
            return result

        # 3. Case B: Whisper detected active speech/dialogue segments
        lang_str = whisper_language.upper() if whisper_language else "speech"
        conv_summary = f"Spoken conversation detected in {lang_str} across {len(whisper_segments)} dialogue segment(s)."
        what_happened = f"Spoken interaction took place across {len(whisper_segments)} segment(s) in {lang_str}."
        first_s = whisper_segments[0]['start'] if whisper_segments else 0.0
        last_s = whisper_segments[-1]['end'] if whisper_segments else 0.0
        conv_desc = (
            f"Whisper automatic speech recognition identified active spoken dialogue between "
            f"{first_s:.1f}s and {last_s:.1f}s ({len(whisper_segments)} segment(s)). "
            f"Transcribed dialogue: \"{whisper_transcript[:250]}\""
        )
        key_quotes = []
        llm_engine = "Whisper Native ASR"

        # Enhance with Multimodal LLM (Gemini) if API key is present
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            env_file = Path(__file__).resolve().parent.parent.parent / ".env"
            if env_file.exists():
                try:
                    import dotenv
                    dotenv.load_dotenv(env_file, override=False)
                    api_key = os.getenv("GEMINI_API_KEY")
                except Exception:
                    pass

        if api_key:
            try:
                from google import genai
                client = genai.Client(api_key=api_key)
                uploaded = client.files.upload(file=str(audio_path))
                prompt = (
                    "You are an expert Multimodal Video Surveillance & Acoustic Forensic Analyst.\n"
                    f"Whisper Automatic Speech Recognition transcribed the following audio dialogue segments from the surveillance recording:\n"
                    f"\"{whisper_transcript}\"\n\n"
                    "Listen to the uploaded audio recording and analyze the dialogue within its situational and behavioral context.\n"
                    "Output a valid JSON object with the following fields:\n"
                    "1. \"conversation_summary\": A concise 2-3 sentence executive summary of the spoken communication, callouts, or incident exchanges.\n"
                    "2. \"what_happened_summary\": A detailed narrative summary of WHAT HAPPENED during this incident/recording (what participants were doing, objects/vehicles involved, anomalies or risks observed, actions taken, and the chain of events).\n"
                    "3. \"conversation_description\": Detailed analysis of speaker tones (urgent, distressed, calm), background sounds/alarms audible, key phrases, and surrounding environment.\n"
                    "4. \"key_dialogue_quotes\": A list of key dialogue quotes, commands, or verbal distress/warning calls spoken by participants.\n"
                )
                resp = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=[uploaded, prompt]
                )
                txt = resp.text.strip()
                if txt.startswith("```json"):
                    txt = txt[7:]
                if txt.startswith("```"):
                    txt = txt[3:]
                if txt.endswith("```"):
                    txt = txt[:-3]
                gemini_data = json.loads(txt.strip())
                if gemini_data.get("conversation_summary"):
                    conv_summary = gemini_data["conversation_summary"]
                if gemini_data.get("what_happened_summary"):
                    what_happened = gemini_data["what_happened_summary"]
                if gemini_data.get("conversation_description"):
                    conv_desc = gemini_data["conversation_description"]
                if gemini_data.get("key_dialogue_quotes"):
                    key_quotes = gemini_data["key_dialogue_quotes"]
                llm_engine = "Gemini Flash LLM"
            except Exception as ge:
                logger.warning(f"LLM conversation summarization failed: {ge}")

        result = {
            "category": "conversation",
            "has_conversation": True,
            "is_music_only": False,
            "conversation_summary": conv_summary,
            "what_happened_summary": what_happened,
            "conversation_description": conv_desc,
            "transcript": whisper_transcript or "Spoken dialogue detected",
            "key_dialogue_quotes": key_quotes,
            "asr_engine": f"Whisper ({self.whisper_model_size})",
            "llm_engine": llm_engine,
            "whisper_language": whisper_language,
            "whisper_segments": whisper_segments,
            "music_notes": None,
        }

        try:
            with open(cached_file, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=2)
        except Exception as ce:
            logger.warning(f"Could not cache conversation json: {ce}")

        return result

    def _empty_response(self, reason: str) -> Dict[str, Any]:
        return {
            "has_audio": False,
            "duration_seconds": 0.0,
            "sample_rate_hz": 0,
            "channels": 0,
            "acoustic_scene_type": "No Audio Track / Silent Environment",
            "acoustic_scene_description": f"No audio stream available ({reason}). The surveillance recording is evaluated solely via visual frames.",
            "conversation_analysis": {
                "category": "silent",
                "has_conversation": False,
                "is_music_only": False,
                "conversation_summary": None,
                "what_happened_summary": None,
                "conversation_description": None,
                "transcript": None,
                "key_dialogue_quotes": [],
                "asr_engine": f"Whisper ({self.whisper_model_size})",
                "llm_engine": None,
                "whisper_language": None,
                "whisper_segments": [],
                "music_notes": None,
            },
            "metrics": {
                "snr_db": 0.0,
                "rms_level": 0.0,
                "peak_amplitude": 0.0,
                "noise_floor": 0.0,
                "dynamic_range_db": 0.0,
                "active_sound_ratio_pct": 0.0,
                "clipping_rate_pct": 0.0,
                "spectral_centroid_hz": 0.0,
                "dominant_frequency_hz": 0.0,
                "spectral_rolloff_hz": 0.0,
            },
            "spectrogram_url": None,
            "spectrogram_bounds": None,
            "energy_envelope": [],
            "waveform_data": {
                "peaks_max": [],
                "peaks_min": [],
                "rms": [],
            },
            "acoustic_anomalies": [],
        }
