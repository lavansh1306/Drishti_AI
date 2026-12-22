import {
  KeyframeStoryboardData,
  QualityCheckResponse,
  TriageRecord,
  VideoItem,
  VideoProjectData,
} from "@/types";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "";

export const api = {
  /**
   * Fetch all available videos in library
   */
  async getVideos(): Promise<VideoItem[]> {
    const res = await fetch(`${BASE_URL}/api/videos`);
    if (!res.ok) {
      throw new Error(`Failed to fetch videos: ${res.statusText}`);
    }
    return res.json();
  },

  /**
   * Fetch real-time quality check metrics for a video
   */
  async getQualityCheck(videoStem: string, forceFresh = false): Promise<QualityCheckResponse> {
    const query = forceFresh ? "?force_fresh=true" : "";
    const res = await fetch(`${BASE_URL}/api/quality-check/${encodeURIComponent(videoStem)}${query}`);
    if (!res.ok) {
      throw new Error(`Failed to fetch quality check: ${res.statusText}`);
    }
    return res.json();
  },

  /**
   * Fetch full multi-stage project data (stages 1-4, yolo, transcript, incidents)
   */
  async getVideoProject(videoStem: string): Promise<VideoProjectData> {
    const res = await fetch(`${BASE_URL}/api/video/${encodeURIComponent(videoStem)}`);
    if (!res.ok) {
      throw new Error(`Failed to load project for ${videoStem}: ${res.statusText}`);
    }
    return res.json();
  },

  /**
   * Fetch salient keyframe storyboard for a video
   */
  async getKeyframeStoryboard(videoStem: string): Promise<KeyframeStoryboardData> {
    try {
      const res = await fetch(`${BASE_URL}/api/keyframe-storyboard/${encodeURIComponent(videoStem)}`);
      if (res.ok) {
        return await res.json();
      }
    } catch (err) {
      console.warn("Primary /api/keyframe-storyboard fetch failed, attempting fallback:", err);
    }

    // Graceful fallback: check if project data already has keyframe_storyboard or sampled frames
    try {
      const proj = await this.getVideoProject(videoStem);
      if (proj?.keyframe_storyboard && proj.keyframe_storyboard.keyframes?.length > 0) {
        return proj.keyframe_storyboard;
      }

      // Synthesize fallback keyframes from sampled_frames
      const sampleFrames =
        proj?.media_urls?.sampled_frames ||
        proj?.stage1?.outputs?.video?.frames?.sample_frames ||
        [];
      const dur =
        proj?.stage1?.source_video?.duration_seconds ||
        proj?.stage2?.video_properties?.duration_seconds ||
        40.0;

      if (sampleFrames.length > 0) {
        return {
          video_stem: videoStem,
          total_frames_analyzed: sampleFrames.length,
          salient_keyframes_count: sampleFrames.length,
          fps: 1.0,
          duration_seconds: dur,
          peak_motion_timestamp: 0.0,
          peak_motion_value: 0.0,
          average_sharpness: 75.0,
          scenes_detected: 1,
          keyframes: sampleFrames.map((f: string, idx: number) => {
            const t = Math.round((idx / Math.max(1, sampleFrames.length)) * dur);
            const mins = Math.floor(t / 60);
            const secs = t % 60;
            return {
              id: idx + 1,
              frame_index: idx,
              frame_file: f.split("/").pop() || `frame_${idx + 1}.jpg`,
              image_path: f,
              media_url: this.getMediaUrl(f),
              timestamp_seconds: t,
              timestamp_formatted: `${mins < 10 ? "0" : ""}${mins}:${secs < 10 ? "0" : ""}${secs}`,
              sharpness: 75.0,
              motion_delta: 0.0,
              hist_diff: 0.0,
              brightness: 128.0,
              person_count: 0,
              vehicle_count: 0,
              total_objects: 0,
              detected_classes: [],
              salience_score: 0.75,
              salience_percent: 75,
              tags: idx === 0 ? ["Initial Frame"] : ["Sampled Keyframe"],
            };
          }),
        };
      }
    } catch (fallbackErr) {
      console.error("Fallback storyboard synthesis failed:", fallbackErr);
    }

    throw new Error(`Failed to load keyframe storyboard for ${videoStem}: Not Found`);
  },

  /**
   * Upload video file directly to the backend
   */
  async uploadVideo(
    file: File,
    onProgress?: (percent: number) => void
  ): Promise<{ filename: string; stem: string; message: string }> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${BASE_URL}/api/upload`);

      if (xhr.upload && onProgress) {
        xhr.upload.onprogress = (event) => {
          if (event.lengthComputable) {
            const pct = Math.round((event.loaded / event.total) * 100);
            onProgress(pct);
          }
        };
      }

      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(JSON.parse(xhr.responseText));
          } catch {
            resolve({ filename: file.name, stem: file.name.replace(/\.[^/.]+$/, ""), message: "Success" });
          }
        } else {
          reject(new Error(`Upload failed with HTTP ${xhr.status}: ${xhr.statusText}`));
        }
      };

      xhr.onerror = () => reject(new Error("Network error during file upload"));

      const formData = new FormData();
      formData.append("file", file);
      xhr.send(formData);
    });
  },

  /**
   * Trigger pipeline execution
   */
  async runPipeline(formData: FormData): Promise<{ job_id: string; message: string }> {
    const res = await fetch(`${BASE_URL}/api/run`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Pipeline execution failed: ${res.statusText}`);
    }
    return res.json();
  },

  /**
   * Cancel running pipeline job
   */
  async cancelJob(jobId: string): Promise<any> {
    const res = await fetch(`${BASE_URL}/api/cancel/${encodeURIComponent(jobId)}`, {
      method: "POST",
    });
    if (!res.ok) {
      throw new Error(`Failed to cancel job ${jobId}`);
    }
    return res.json();
  },

  /**
   * Get job status and log count
   */
  async getJob(jobId: string): Promise<any> {
    const res = await fetch(`${BASE_URL}/api/job/${encodeURIComponent(jobId)}`);
    if (!res.ok) {
      throw new Error(`Failed to get job info: ${res.statusText}`);
    }
    return res.json();
  },

  /**
   * Get any active or latest job for a video stem
   */
  async getActiveJob(videoStem: string): Promise<any> {
    const res = await fetch(`${BASE_URL}/api/active-job/${encodeURIComponent(videoStem)}`);
    if (!res.ok) {
      return { has_job: false };
    }
    return res.json();
  },

  /**
   * Connect to SSE log stream with automatic keepalive recovery,
   * exponential reconnect handling, and polling fallback
   */
  connectLogStream(
    jobId: string,
    onMessage: (data: { log?: string; status?: string; progress?: number }) => void,
    onDone: (status: string) => void,
    onError: (err: any) => void
  ): EventSource {
    const evtSource = new EventSource(`${BASE_URL}/api/stream/${encodeURIComponent(jobId)}`);
    let isFinished = false;
    let pollFallbackTimer: ReturnType<typeof setInterval> | null = null;

    const stopAll = (terminalStatus: string) => {
      if (isFinished) return;
      isFinished = true;
      if (pollFallbackTimer) {
        clearInterval(pollFallbackTimer);
        pollFallbackTimer = null;
      }
      try {
        evtSource.close();
      } catch {
        // ignore
      }
      onDone(terminalStatus);
    };

    const checkJobStatusFallback = async () => {
      if (isFinished) return;
      try {
        const job = await api.getJob(jobId);
        if (job && ["completed", "failed", "cancelled"].includes(job.status)) {
          stopAll(job.status);
        }
      } catch {
        // ignore fallback errors
      }
    };

    evtSource.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        onMessage(payload);
        if (
          payload.done ||
          (payload.status && ["completed", "failed", "cancelled"].includes(payload.status) && !payload.log)
        ) {
          stopAll(payload.status || "completed");
        }
      } catch {
        onMessage({ log: event.data, status: "running" });
      }
    };

    evtSource.onerror = async (err) => {
      if (isFinished) return;

      // Check if job finished while socket was disconnected/reconnecting
      await checkJobStatusFallback();
      if (isFinished) return;

      // If browser is in CONNECTING state, EventSource will automatically reconnect.
      // Do NOT kill the connection.
      if (evtSource.readyState === EventSource.CONNECTING) {
        if (!pollFallbackTimer) {
          pollFallbackTimer = setInterval(checkJobStatusFallback, 3000);
        }
        return;
      }

      // If fully CLOSED without clean completion, activate poll fallback so UI never gets stuck
      if (!pollFallbackTimer) {
        pollFallbackTimer = setInterval(checkJobStatusFallback, 3000);
      }
      onError(err);
    };

    return evtSource;
  },

  /**
   * Record incident triage decision
   */
  async saveTriageDecision(triageRecord: TriageRecord): Promise<any> {
    const res = await fetch(`${BASE_URL}/api/incident/triage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(triageRecord),
    });
    if (!res.ok) {
      throw new Error(`Failed to save triage action: ${res.statusText}`);
    }
    return res.json();
  },

  /**
   * Helper for media asset URLs
   */
  getMediaUrl(path: string | undefined): string {
    if (!path) return "";
    if (path.startsWith("http://") || path.startsWith("https://")) return path;
    if (path.startsWith("/api/")) return `${BASE_URL}${path}`;
    const cleanPath = path.startsWith("/") ? path.slice(1) : path;
    return `${BASE_URL}/api/media/${cleanPath}`;
  },

  /**
   * Get raw video stream URL
   */
  getVideoStreamUrl(stem: string | undefined): string {
    if (!stem) return "";
    return `${BASE_URL}/api/video/stream/${encodeURIComponent(stem)}`;
  },

  /**
   * Get YOLO detections video stream URL
   */
  getYoloVideoStreamUrl(stem: string | undefined): string {
    if (!stem) return "";
    return `${BASE_URL}/api/video/yolo-stream/${encodeURIComponent(stem)}`;
  },

  /**
   * Get enhanced video stream URL
   */
  getEnhancedVideoStreamUrl(stem: string | undefined): string {
    if (!stem) return "";
    return `${BASE_URL}/api/video/enhanced-stream/${encodeURIComponent(stem)}`;
  },

  /**
   * Get audio stream URL
   */
  getAudioStreamUrl(stem: string | undefined, source?: "raw" | "enhanced"): string {
    if (!stem) return "";
    const query = source ? `?source=${source}` : "";
    return `${BASE_URL}/api/audio/stream/${encodeURIComponent(stem)}${query}`;
  },

  /**
   * Get audio spectrogram image URL
   */
  getSpectrogramUrl(stem: string | undefined, source?: "raw" | "enhanced"): string {
    if (!stem) return "";
    const query = source ? `?source=${source}` : "";
    return `${BASE_URL}/api/audio/spectrogram/${encodeURIComponent(stem)}${query}`;
  },
};
