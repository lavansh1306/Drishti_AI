export interface VideoItem {
  stem: string;
  file_name: string;
  file_size_mb?: number;
  size_mb?: number;
  duration_sec: number;
  width: number;
  height: number;
  fps: number;
  has_audio: boolean;
  sample_rate?: number;
  channels?: number;
  channel_layout?: string;
  audio_codec?: string;
  video_codec?: string;
  has_stage1?: boolean;
  has_stage2?: boolean;
  has_stage3?: boolean;
  has_stage4?: boolean;
  has_enhancement?: boolean;
  [key: string]: any;
}

export interface QualityDefect {
  code: string;
  label: string;
  severity: "critical" | "warning" | "info" | string;
  remedy?: string;
}

export interface VideoQualityMetrics {
  score?: number;
  resolution?: string;
  fps?: number;
  sharpness?: number;
  noise_level?: number;
  contrast?: number;
  bitrate_kbps?: number;
  defects: QualityDefect[];
  remedies?: string[];
  [key: string]: any;
}

export interface AudioQualityMetrics {
  score?: number;
  has_audio?: boolean;
  has_conversation?: boolean;
  is_music_only?: boolean;
  acoustic_content?: "conversation" | "background_music" | "ambient" | "silent" | string;
  content_label?: string;
  recommendation_reason?: string;
  sample_rate?: number;
  channels?: number;
  snr_db?: number;
  volume_rms?: number;
  volume_rms_db?: number;
  clipping_ratio?: number;
  has_hum?: boolean;
  defects: QualityDefect[];
  remedies?: string[];
  is_good?: boolean;
  [key: string]: any;
}

export interface QualityCheckResponse {
  overall_score: number;
  video_score: number;
  audio_score: number;
  system_decision: "PROCEED_AS_IS" | "NEEDS_ENHANCEMENT" | "POOR_QUALITY" | string;
  recommended_mode: string;
  has_enhancement?: boolean;
  video_quality: VideoQualityMetrics;
  audio_quality: AudioQualityMetrics;
  video_info?: VideoItem;
  preprocessing_values?: any;
  stage1?: any;
  media_urls?: {
    raw_video?: string;
    normalized_video?: string;
    enhanced_audio?: string;
    spectrogram?: string;
    keyframes?: string[];
    sampled_frames?: string[];
    [key: string]: any;
  };
  keyframe_storyboard?: KeyframeStoryboardData;
  [key: string]: any;
}

export interface IncidentItem {
  id?: string | number;
  timestamp_seconds: number;
  timestamp_str?: string;
  title?: string;
  incident_title?: string;
  severity: "critical" | "warning" | "low" | string;
  description: string;
  snapshot_path?: string;
  screenshot_url?: string;
  anomaly_type?: string;
  confidence?: number;
  anomaly_score?: number;
  flagged?: boolean;
  triage_status?: "pending" | "acknowledged" | "dispatched" | "false_positive";
  triage_notes?: string;
  [key: string]: any;
}

export interface AudioTranscriptSegment {
  start: number;
  end: number;
  text: string;
  no_speech_prob?: number;
}

export interface AudioEventItem {
  label: string;
  confidence: number;
  timestamp?: number;
}

export interface AudioSceneShortcut {
  transcription?: AudioTranscriptSegment[];
  transcript?: string;
  summary?: string;
  conversation_summary?: string;
  what_happened_summary?: string;
  conversation_description?: string;
  acoustic_scene_type?: string;
  category?: string;
  has_conversation?: boolean;
  music_notes?: string | null;
  key_dialogue_quotes?: string[];
  asr_engine?: string;
  whisper_language?: string;
  metrics?: {
    snr_db?: number;
    spectral_centroid_hz?: number;
    dominant_frequency_hz?: number;
    rms_level?: number;
    peak_amplitude?: number;
    noise_floor?: number;
    dynamic_range_db?: number;
    active_sound_ratio_pct?: number;
    clipping_rate_pct?: number;
    spectral_rolloff_hz?: number;
    [key: string]: any;
  };
  events?: AudioEventItem[];
  spectrogram_url?: string;
  energy_envelope?: number[];
  waveform_data?: any;
  [key: string]: any;
}

export interface FrameObjectDetection {
  class: string;
  confidence: number;
  bbox: [number, number, number, number];
}

export interface FrameObjectItem {
  frame_index?: number;
  timestamp_seconds?: number;
  semantic_scene_analysis?: {
    detections?: FrameObjectDetection[];
    total_objects?: number;
    person_count?: number;
    car_count?: number;
    vehicle_count?: number;
    detected_classes?: string[];
    scene_context?: string;
    [key: string]: any;
  };
  [key: string]: any;
}

export interface VideoProjectData {
  video_stem: string;
  has_enhancement?: boolean;
  video_info?: VideoItem;
  stage1?: {
    source_video?: {
      duration_seconds?: number;
      width?: number;
      height?: number;
      fps?: number;
    };
    normalized_video_path?: string;
    enhanced_audio_path?: string;
    applied_filters?: string[];
    keyframes?: string[];
    [key: string]: any;
  };
  stage2?: {
    video_properties?: {
      duration_seconds?: number;
      width?: number;
      height?: number;
    };
    keyframes?: Array<{ timestamp: number; path: string }>;
    object_summary?: {
      person_count?: number;
      vehicle_count?: number;
      unique_labels?: string[];
      total_detections?: number;
    };
    scene_description_summary?: {
      dominant_visual_scene?: string;
      dominant_acoustic_scene?: string;
      synthesized_scene_narrative?: string;
      num_frames_evaluated?: number;
      peak_object_count?: number;
      max_person_count?: number;
      max_car_count?: number;
      max_vehicle_count?: number;
      [key: string]: any;
    };
    semantic_scene_analysis?: {
      dominant_scene_type?: string;
      max_person_count?: number;
      max_car_count?: number;
      max_vehicle_count?: number;
      avg_person_count?: number;
      avg_car_count?: number;
      avg_vehicle_count?: number;
      peak_object_count?: number;
      detected_object_breakdown_max?: Record<string, number>;
      [key: string]: any;
    };
    frame_object_analysis?: FrameObjectItem[];
    audio_scene?: AudioSceneShortcut;
    audio_scene_analysis?: any;
    yolo_detections?: Record<string, any>;
    [key: string]: any;
  };
  audio_scene?: AudioSceneShortcut;
  stage3?: {
    local_vlm?: {
      summary?: string;
      report_markdown?: string;
      markdown_report?: string;
      metadata?: { flagged_incidents?: IncidentItem[]; [key: string]: any };
      [key: string]: any;
    };
    gemini?: {
      summary?: string;
      report_markdown?: string;
      markdown_report?: string;
      metadata?: { flagged_incidents?: IncidentItem[]; [key: string]: any };
      [key: string]: any;
    };
    latest?: {
      summary?: string;
      report_markdown?: string;
      markdown_report?: string;
      metadata?: { flagged_incidents?: IncidentItem[]; [key: string]: any };
      [key: string]: any;
    };
    [key: string]: any;
  };
  stage4?: {
    report_markdown?: string;
    unified_anomalies?: IncidentItem[];
    anomalies?: IncidentItem[];
    [key: string]: any;
  };
  unified_anomalies?: IncidentItem[];
  triage_log?: Record<string, any>;
  preprocessing_values?: any;
  keyframe_storyboard?: KeyframeStoryboardData;
  media_urls?: {
    raw_video?: string;
    normalized_video?: string;
    enhanced_audio?: string;
    spectrogram?: string;
    keyframes?: string[];
    sampled_frames?: string[];
    [key: string]: any;
  };
}

export interface KeyframeStoryboardItem {
  id: number;
  frame_index: number;
  frame_file: string;
  image_path: string;
  media_url: string;
  timestamp_seconds: number;
  timestamp_formatted: string;
  sharpness: number;
  motion_delta: number;
  hist_diff: number;
  brightness: number;
  person_count: number;
  vehicle_count: number;
  total_objects: number;
  detected_classes: string[];
  scene_context?: string;
  salience_score: number;
  salience_percent: number;
  tags: string[];
  is_peak_motion?: boolean;
  is_scene_transition?: boolean;
}

export interface KeyframeStoryboardData {
  video_stem: string;
  total_frames_analyzed: number;
  salient_keyframes_count: number;
  fps: number;
  duration_seconds: number;
  peak_motion_timestamp: number;
  peak_motion_value: number;
  average_sharpness: number;
  scenes_detected: number;
  keyframes: KeyframeStoryboardItem[];
}

export interface PipelineRunOptions {
  video_stem: string;
  run_stage1: boolean;
  run_stage2: boolean;
  run_stage3: boolean;
  run_stage4: boolean;
  preprocess_mode: string;
  vlm_provider: "local_vlm" | "gemini";
  enable_denoise: boolean;
  enable_stabilize: boolean;
  enable_tone_map: boolean;
  enable_audio_bandpass: boolean;
}

export interface TriageRecord {
  video_stem: string;
  incident_id: string | number;
  status: "acknowledged" | "dispatched" | "false_positive";
  notes?: string;
  dispatched_unit?: string;
  priority?: string;
}
