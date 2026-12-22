"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { QualityCheckResponse, VideoItem, VideoProjectData } from "@/types";

interface SpatialOverlayState {
  showBBoxes: boolean;
  showLabels: boolean;
  showVectors: boolean;
}

interface VideoContextType {
  videos: VideoItem[];
  selectedVideoStem: string | null;
  selectedVideo: VideoItem | null;
  qualityData: QualityCheckResponse | null;
  projectData: VideoProjectData | null;
  isEnhancementApplied: boolean;
  currentStep: number;
  unlockedStep: number;
  activeProvider: "local_vlm" | "gemini";
  spatialOverlay: SpatialOverlayState;
  isQualityLoading: boolean;
  isProjectLoading: boolean;
  activeModal: "pipeline" | "image" | "dispatch" | "feedback" | "qa_details" | null;
  modalData: any;
  selectVideo: (stem: string | null) => Promise<void>;
  refreshVideos: () => Promise<void>;
  refreshQuality: (forceFresh?: boolean) => Promise<void>;
  refreshProject: () => Promise<void>;
  setWorkflowStep: (step: number) => void;
  setActiveProvider: (prov: "local_vlm" | "gemini") => void;
  toggleSpatialOverlay: (key: keyof SpatialOverlayState) => void;
  openModal: (modal: "pipeline" | "image" | "dispatch" | "feedback" | "qa_details", data?: any) => void;
  closeModal: () => void;
}

const VideoContext = createContext<VideoContextType | undefined>(undefined);

export function VideoProvider({ children }: { children: React.ReactNode }) {
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [selectedVideoStem, setSelectedVideoStem] = useState<string | null>(null);
  const [qualityData, setQualityData] = useState<QualityCheckResponse | null>(null);
  const [projectData, setProjectData] = useState<VideoProjectData | null>(null);
  const [currentStep, setCurrentStep] = useState<number>(1);
  const [unlockedStep, setUnlockedStep] = useState<number>(1);
  const [activeProvider, setActiveProvider] = useState<"local_vlm" | "gemini">("local_vlm");
  const [spatialOverlay, setSpatialOverlay] = useState<SpatialOverlayState>({
    showBBoxes: true,
    showLabels: true,
    showVectors: false,
  });
  const [isQualityLoading, setIsQualityLoading] = useState(false);
  const [isProjectLoading, setIsProjectLoading] = useState(false);
  const [activeModal, setActiveModal] = useState<"pipeline" | "image" | "dispatch" | "feedback" | "qa_details" | null>(null);
  const [modalData, setModalData] = useState<Record<string, any> | null>(null);

  const currentStemRef = React.useRef<string | null>(null);

  const selectedVideo = videos.find((v) => v.stem === selectedVideoStem) || null;

  const isEnhancementApplied = React.useMemo(() => {
    if (!selectedVideoStem) return false;

    if (selectedVideo?.has_enhancement !== undefined) {
      return Boolean(selectedVideo.has_enhancement);
    }
    if (projectData?.has_enhancement !== undefined) {
      return Boolean(projectData.has_enhancement);
    }
    const s1 = projectData?.stage1;
    if (s1) {
      const pm = s1.processing_metrics || {};
      const enh = s1.enhancements || {};
      const vTrig = Boolean(pm.video_enhancement_triggered);
      const aTrig = Boolean(pm.audio_enhancement_triggered);
      const hasV = Boolean(enh.video_enhancement && enh.video_enhancement.enhanced !== false);
      const hasA = Boolean(enh.audio_enhancement && enh.audio_enhancement.enhanced !== false);
      const mode = pm.selected_preprocess_mode;
      return Boolean((vTrig || aTrig || hasV || hasA) && mode !== "skip");
    }
    if (qualityData?.has_enhancement !== undefined) {
      return Boolean(qualityData.has_enhancement);
    }
    if (qualityData?.preprocessing_values?.is_executed) {
      return Boolean(qualityData.preprocessing_values.has_enhancement);
    }
    return false;
  }, [selectedVideoStem, selectedVideo, projectData, qualityData]);

  const refreshVideos = useCallback(async () => {
    try {
      const list = await api.getVideos();
      setVideos(list);
    } catch (err) {
      console.error("Failed to load videos:", err);
    }
  }, []);

  const refreshQuality = useCallback(
    async (forceFresh = false) => {
      if (!selectedVideoStem) return;
      setIsQualityLoading(true);
      try {
        const qData = await api.getQualityCheck(selectedVideoStem, forceFresh);
        setQualityData(qData);
      } catch (err) {
        console.error("Failed to load quality metrics:", err);
      } finally {
        setIsQualityLoading(false);
      }
    },
    [selectedVideoStem]
  );

  const refreshProject = useCallback(async () => {
    if (!selectedVideoStem) return;
    setIsProjectLoading(true);
    try {
      const pData = await api.getVideoProject(selectedVideoStem);
      setProjectData(pData);

      const hasStage4 = Boolean(
        pData.stage4 || (pData as any).unified_anomalies || (pData as any).stage4_anomalies
      );
      const hasStage3 = Boolean(
        pData.stage3 && (pData.stage3.gemini || pData.stage3.local_vlm || pData.stage3.latest)
      );
      const hasStage2 = Boolean(pData.stage2);
      const hasStage1 = Boolean(pData.stage1);

      if (hasStage4) {
        setUnlockedStep(4);
      } else if (hasStage3 || hasStage2) {
        setUnlockedStep(3);
      } else if (hasStage1) {
        setUnlockedStep(2);
      } else {
        setUnlockedStep(1);
      }
    } catch (err) {
      console.error("Failed to load project data:", err);
      setProjectData(null);
    } finally {
      setIsProjectLoading(false);
    }
  }, [selectedVideoStem]);

  const selectVideo = useCallback(
    async (stem: string | null) => {
      currentStemRef.current = stem;
      setSelectedVideoStem(stem);
      setQualityData(null);
      setProjectData(null);

      if (!stem) {
        setUnlockedStep(1);
        setCurrentStep(1);
        return;
      }

      // Optimistically update unlockedStep based on cached video list if known
      const existing = videos.find((v) => v.stem === stem);
      if (existing) {
        if (existing.has_stage4) {
          setUnlockedStep(4);
        } else if (existing.has_stage3 || existing.has_stage2) {
          setUnlockedStep(3);
        } else if (existing.has_stage1) {
          setUnlockedStep(2);
        }
      }

      setIsQualityLoading(true);
      setIsProjectLoading(true);

      // Fetch project data and quality assessment concurrently without blocking
      const projectPromise = api
        .getVideoProject(stem)
        .then((pData) => {
          if (currentStemRef.current === stem) {
            setProjectData(pData);
            const hasStage4 = Boolean(
              pData.stage4 || (pData as any).unified_anomalies || (pData as any).stage4_anomalies
            );
            if (hasStage4) {
              setUnlockedStep(4);
            } else if (pData.stage3 || pData.stage2) {
              setUnlockedStep(3);
            } else if (pData.stage1) {
              setUnlockedStep(2);
            } else {
              setUnlockedStep(2); // allow moving to step 2 once selected
            }
          }
        })
        .catch((err) => {
          console.warn("Project metadata not found:", err);
          if (currentStemRef.current === stem) {
            setProjectData(null);
          }
        })
        .finally(() => {
          if (currentStemRef.current === stem) {
            setIsProjectLoading(false);
          }
        });

      const qualityPromise = api
        .getQualityCheck(stem)
        .then((qData) => {
          if (currentStemRef.current === stem) {
            setQualityData(qData);
          }
        })
        .catch((err) => {
          console.warn("Quality check not ready:", err);
          if (currentStemRef.current === stem) {
            setQualityData(null);
          }
        })
        .finally(() => {
          if (currentStemRef.current === stem) {
            setIsQualityLoading(false);
          }
        });

      await Promise.allSettled([projectPromise, qualityPromise]);
    },
    [videos]
  );

  const setWorkflowStep = useCallback(
    (step: number) => {
      if (step < 1 || step > 4) return;
      if (step > 1 && !selectedVideoStem) {
        alert("Please select or upload a video in Step 1 first.");
        return;
      }
      setCurrentStep(step);
    },
    [selectedVideoStem]
  );

  const toggleSpatialOverlay = useCallback((key: keyof SpatialOverlayState) => {
    setSpatialOverlay((prev) => ({ ...prev, [key]: !prev[key] }));
  }, []);

  const openModal = useCallback((modal: "pipeline" | "image" | "dispatch" | "feedback" | "qa_details", data?: any) => {
    setModalData(data || null);
    setActiveModal(modal);
  }, []);

  const closeModal = useCallback(() => {
    setActiveModal(null);
    setModalData(null);
  }, []);

  useEffect(() => {
    let ignore = false;
    api.getVideos()
      .then((list) => {
        if (!ignore) setVideos(list);
      })
      .catch((err) => console.error("Initial videos load failed:", err));
    return () => {
      ignore = true;
    };
  }, []);

  return (
    <VideoContext.Provider
      value={{
        videos,
        selectedVideoStem,
        selectedVideo,
        qualityData,
        projectData,
        isEnhancementApplied,
        currentStep,
        unlockedStep,
        activeProvider,
        spatialOverlay,
        isQualityLoading,
        isProjectLoading,
        activeModal,
        modalData,
        selectVideo,
        refreshVideos,
        refreshQuality,
        refreshProject,
        setWorkflowStep,
        setActiveProvider,
        toggleSpatialOverlay,
        openModal,
        closeModal,
      }}
    >
      {children}
    </VideoContext.Provider>
  );
}

export function useVideo() {
  const context = useContext(VideoContext);
  if (!context) {
    throw new Error("useVideo must be used within a VideoProvider");
  }
  return context;
}
