"use client";

import React from "react";
import { PipelineModal } from "./PipelineModal";
import { ImageModal } from "./ImageModal";
import { DispatchModal } from "./DispatchModal";
import { FeedbackModal } from "./FeedbackModal";
import { QADetailsModal } from "./QADetailsModal";

export function ModalContainer() {
  return (
    <>
      <PipelineModal />
      <ImageModal />
      <DispatchModal />
      <FeedbackModal />
      <QADetailsModal />
    </>
  );
}
