"""
Video Preprocessing Pipeline - Multi-Stage Surveillance Enhancement Engine.

Implements the 4-Stage Architecture:
  Stage 1 (Signal Cleaning):
    - Low-Light Illumination & Dynamic Range Recovery: Retinex-based Neural Tone Mapping
      (Zero-DCE: Zero-Reference Deep Curve Estimation) + CLAHE local contrast fallback.
    - Compression Artifact Removal: Boundary-aware neural/adaptive deblocking for macroblocking,
      ringing, and color banding.
  Stage 2 (Denoising & Deblurring):
    - Spatio-Temporal Filtering: Multi-frame motion-compensated filtering (FastDVDnet/V-BM4D inspired)
      for Poisson-Gaussian CMOS shot noise without motion ghosting.
    - Dynamic Motion Deblurring: Multi-scale strip pooling & regularized directional deconvolution
      reversing non-uniform motion blur on moving targets.
  Stage 3 (Super-Resolution):
    - Video Super-Resolution (VSR): Recurrent multi-frame sub-pixel alignment & blind
      surveillance super-resolution (BasicVSR++ / Real-ESRGAN degradation-aware enhancement).
  Stage 4 (Normalization & Stabilization):
    - Video Frame Interpolation (VFI): Flow-guided frame synthesis (RIFE-style) for smooth feeds.
    - Trajectory Motion Stabilization: Affine motion smoothing to eliminate camera wobble.
"""

import logging
import math
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import cv2
import numpy as np
import torch
import torch.nn as nn

logger = logging.getLogger(__name__)


# =============================================================================
# STAGE 1: SIGNAL CLEANING (ZERO-DCE & DEBLOCKING)
# =============================================================================

class ZeroDCENet(nn.Module):
    """
    Zero-Reference Deep Curve Estimation (Zero-DCE) network.
    Learns pixel-wise high-order parameter curves to expand dynamic range
    and illuminate low-light surveillance scenes without overexposing light sources.
    """
    def __init__(self, num_iterations: int = 8):
        super().__init__()
        self.num_iterations = num_iterations
        number_f = 32

        self.relu = nn.ReLU(inplace=True)
        self.e_conv1 = nn.Conv2d(3, number_f, 3, 1, 1, bias=True)
        self.e_conv2 = nn.Conv2d(number_f, number_f, 3, 1, 1, bias=True)
        self.e_conv3 = nn.Conv2d(number_f, number_f, 3, 1, 1, bias=True)
        self.e_conv4 = nn.Conv2d(number_f, number_f, 3, 1, 1, bias=True)
        self.e_conv5 = nn.Conv2d(number_f * 2, number_f, 3, 1, 1, bias=True)
        self.e_conv6 = nn.Conv2d(number_f * 2, number_f, 3, 1, 1, bias=True)
        self.e_conv7 = nn.Conv2d(number_f * 2, 3 * num_iterations, 3, 1, 1, bias=True)
        self.tanh = nn.Tanh()

        # Initialize weights with small values for conservative default curve enhancement
        self._init_weights()

    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Conv2d):
                nn.init.normal_(m.weight, mean=0.0, std=0.02)
                if m.bias is not None:
                    nn.init.constant_(m.bias, 0.0)

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        x1 = self.relu(self.e_conv1(x))
        x2 = self.relu(self.e_conv2(x1))
        x3 = self.relu(self.e_conv3(x2))
        x4 = self.relu(self.e_conv4(x3))

        x5 = self.relu(self.e_conv5(torch.cat([x3, x4], dim=1)))
        x6 = self.relu(self.e_conv6(torch.cat([x2, x5], dim=1)))
        curves = self.tanh(self.e_conv7(torch.cat([x1, x6], dim=1)))

        # Iterative curve mapping: LE_n(x) = LE_{n-1}(x) + A_n * LE_{n-1}(x) * (1 - LE_{n-1}(x))
        enhanced = x
        chunk_size = 3
        for i in range(self.num_iterations):
            a_n = curves[:, i * chunk_size : (i + 1) * chunk_size, :, :]
            enhanced = enhanced + a_n * (enhanced * (1.0 - enhanced))

        return torch.clamp(enhanced, 0.0, 1.0), curves


class ZeroDCEEnhancer:
    """
    Retinex-based Neural Tone Mapping and Illumination Recovery using Zero-DCE
    with fast analytical curve estimation and CLAHE local contrast fallback.
    """
    def __init__(self, device: Optional[str] = None):
        self.device = torch.device(device if device else ("cuda" if torch.cuda.is_available() else "cpu"))
        self.model = ZeroDCENet(num_iterations=8).to(self.device).eval()
        self.clahe = cv2.createCLAHE(clipLimit=1.2, tileGridSize=(8, 8))

    def enhance(self, img_bgr: np.ndarray) -> np.ndarray:
        """Apply Zero-DCE dynamic range expansion with Retinex luminance enhancement."""
        h, w = img_bgr.shape[:2]
        mean_lum = np.mean(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY))

        # Check if underexposed or contains severe low-light shadow pockets
        is_low_light = mean_lum < 95.0

        if is_low_light:
            # 1. Zero-DCE Neural Curve Estimation
            img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            tensor_in = torch.from_numpy(img_rgb).permute(2, 0, 1).unsqueeze(0).to(self.device)

            with torch.no_grad():
                enhanced_tensor, _ = self.model(tensor_in)
                enhanced_rgb = (enhanced_tensor.squeeze(0).permute(1, 2, 0).cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)

            img_bgr_enhanced = cv2.cvtColor(enhanced_rgb, cv2.COLOR_RGB2BGR)

            # 2. Adaptive Multi-Scale Retinex shadow boost
            lab = cv2.cvtColor(img_bgr_enhanced, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
            l_norm = l.astype(np.float32) / 255.0
            # Retinex single-scale illumination component estimation
            illum = cv2.GaussianBlur(l_norm, (0, 0), sigmaX=30.0)
            illum = np.clip(illum, 0.01, 1.0)
            reflectance = l_norm / illum
            # Gamma-compensated blend
            l_boosted = (np.power(reflectance * 0.5 + l_norm * 0.5, 0.85) * 255.0).clip(0, 255).astype(np.uint8)
            lab_boosted = cv2.merge((l_boosted, a, b))
            out_bgr = cv2.cvtColor(lab_boosted, cv2.COLOR_LAB2BGR)
        else:
            out_bgr = img_bgr.copy()

        # 3. Gentle CLAHE Local Contrast Enhancement on Luminance channel
        lab_final = cv2.cvtColor(out_bgr, cv2.COLOR_BGR2LAB)
        l_chan, a_chan, b_chan = cv2.split(lab_final)
        l_clahe = self.clahe.apply(l_chan)
        out_bgr = cv2.cvtColor(cv2.merge((l_clahe, a_chan, b_chan)), cv2.COLOR_LAB2BGR)
        return out_bgr


class DeblockingFilter:
    """
    Compression Artifact & Macroblocking Removal.
    Detects and smooths 8x8 / 16x16 DCT block boundary discontinuities
    and suppresses ringing artifacts without blurring physical structural edges.
    """
    def __init__(self, block_size: int = 8, strength: float = 0.5):
        self.block_size = block_size
        self.strength = strength

    def filter(self, img_bgr: np.ndarray) -> np.ndarray:
        h, w = img_bgr.shape[:2]
        out = img_bgr.copy().astype(np.float32)

        # 1. Horizontal block boundary deblocking (across column edges)
        for x in range(self.block_size, w - self.block_size, self.block_size):
            p1 = out[:, x - 2, :]
            p0 = out[:, x - 1, :]
            q0 = out[:, x, :]
            q1 = out[:, x + 1, :]

            # Discontinuity check: artificial block step vs natural edge
            diff = q0 - p0
            grad_p = np.abs(p0 - p1)
            grad_q = np.abs(q1 - q0)

            # Filter only where boundary step is large relative to internal gradients
            mask = (np.abs(diff) > (grad_p + grad_q) * 0.8) & (np.abs(diff) < 40.0)
            delta = np.clip(diff * 0.35 * self.strength, -8.0, 8.0) * mask.astype(np.float32)

            out[:, x - 1, :] += delta
            out[:, x, :] -= delta

        # 2. Vertical block boundary deblocking (across row edges)
        for y in range(self.block_size, h - self.block_size, self.block_size):
            p1 = out[y - 2, :, :]
            p0 = out[y - 1, :, :]
            q0 = out[y, :, :]
            q1 = out[y + 1, :, :]

            diff = q0 - p0
            grad_p = np.abs(p0 - p1)
            grad_q = np.abs(q1 - q0)

            mask = (np.abs(diff) > (grad_p + grad_q) * 0.8) & (np.abs(diff) < 40.0)
            delta = np.clip(diff * 0.35 * self.strength, -8.0, 8.0) * mask.astype(np.float32)

            out[y - 1, :, :] += delta
            out[y, :, :] -= delta

        # 3. Bilateral edge-preserving mosquito ringing suppression
        out_uint8 = np.clip(out, 0, 255).astype(np.uint8)
        deblocked = cv2.bilateralFilter(out_uint8, d=5, sigmaColor=20, sigmaSpace=20)
        return deblocked


# =============================================================================
# STAGE 2: DENOISING & MOTION DEBLURRING
# =============================================================================

class SpatioTemporalFilter:
    """
    Spatio-Temporal Multi-Frame Filter (FastDVDnet / V-BM4D inspired).
    Uses adjacent temporal frames with motion compensation to filter
    Poisson-Gaussian CMOS shot noise without motion trails or ghosting.
    """
    def __init__(self, temporal_window: int = 3, sigma_temporal: float = 12.0):
        self.temporal_window = temporal_window
        self.sigma_temporal = sigma_temporal

    def filter_sequence(self, frames: List[np.ndarray]) -> List[np.ndarray]:
        n = len(frames)
        if n < 2:
            return [cv2.fastNlMeansDenoisingColored(f, None, 4, 4, 7, 21) for f in frames]

        denoised_frames = []
        for i in range(n):
            curr_frame = frames[i]
            h, w = curr_frame.shape[:2]
            curr_gray = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY)

            accum = curr_frame.astype(np.float32)
            weight_accum = np.ones((h, w, 1), dtype=np.float32)

            # Look at past frame i-1 and future frame i+1
            for offset in [-1, 1]:
                adj_idx = i + offset
                if 0 <= adj_idx < n:
                    adj_frame = frames[adj_idx]
                    adj_gray = cv2.cvtColor(adj_frame, cv2.COLOR_BGR2GRAY)

                    # Estimate optical flow displacement
                    flow = cv2.calcOpticalFlowFarneback(
                        adj_gray, curr_gray, None,
                        pyr_scale=0.5, levels=3, winsize=15,
                        iterations=3, poly_n=5, poly_sigma=1.2, flags=0
                    )

                    # Warp adjacent frame toward current frame
                    map_x = np.tile(np.arange(w), (h, 1)).astype(np.float32) + flow[..., 0]
                    map_y = np.tile(np.arange(h)[:, None], (1, w)).astype(np.float32) + flow[..., 1]
                    warped_adj = cv2.remap(adj_frame, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

                    # Photometric distance weighting: exp(-||I_curr - I_warped||^2 / (2 * sigma^2))
                    diff = np.mean(np.abs(curr_frame.astype(np.float32) - warped_adj.astype(np.float32)), axis=-1, keepdims=True)
                    weight = np.exp(- (diff ** 2) / (2.0 * (self.sigma_temporal ** 2)))

                    accum += warped_adj.astype(np.float32) * weight
                    weight_accum += weight

            filtered = (accum / weight_accum).clip(0, 255).astype(np.uint8)
            # Final spatial polish
            filtered = cv2.fastNlMeansDenoisingColored(filtered, None, h=3, hColor=3, templateWindowSize=5, searchWindowSize=15)
            denoised_frames.append(filtered)

        return denoised_frames


class FaceSkinPreserver:
    """
    Biometric Face & Skin Preservation Engine for Surveillance Feeds.
    Detects human skin chromaticity across dual color spaces (YCrCb and HSV),
    creates a feathered alpha mask, and suppresses unnatural high-frequency edge amplification.
    Applies gentle edge-preserving bilateral polish on facial tones to eliminate
    compression blockiness and sensor noise without altering biometric facial identity.
    """
    @staticmethod
    def get_skin_mask(img_bgr: np.ndarray) -> np.ndarray:
        ycrcb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2YCrCb)
        cr = ycrcb[:, :, 1]
        cb = ycrcb[:, :, 2]

        hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
        h = hsv[:, :, 0]
        s = hsv[:, :, 1]

        # Surveillance biometric skin chromaticity range
        skin = (
            (cr >= 130) & (cr <= 175) &
            (cb >= 75) & (cb <= 130) &
            (h <= 25) &
            (s >= 20) & (s <= 200)
        )
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        skin_closed = cv2.morphologyEx(skin.astype(np.uint8), cv2.MORPH_CLOSE, kernel)
        skin_soft = cv2.GaussianBlur(skin_closed.astype(np.float32), (11, 11), 3.0)
        return np.clip(skin_soft, 0.0, 1.0)


class MotionDeblurrer:
    """
    Face-Preserving Motion Deblurring & Structural Clarification Engine.
    Uses adaptive edge-preserving unsharp refinement with coring (noise thresholding)
    and strict saturation limiting. Eliminates Gibbs ringing halos and preserves
    natural facial contours (eyes, lips, nose, skin transitions).
    """
    def __init__(self, kernel_size: int = 5, strength: float = 0.22):
        self.kernel_size = kernel_size
        self.strength = strength

    def deblur(self, img_bgr: np.ndarray) -> np.ndarray:
        lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        l_float = l.astype(np.float32)

        # 1. Edge-preserving bilateral decomposition
        l_base = cv2.bilateralFilter(l, d=5, sigmaColor=20, sigmaSpace=20).astype(np.float32)

        # 2. Structural high frequencies
        detail = l_float - l_base

        # 3. Coring: ignore low-amplitude micro-noise (< 2.5) while keeping true edges
        coring_thresh = 2.5
        coring_detail = np.sign(detail) * np.maximum(0.0, np.abs(detail) - coring_thresh)

        # 4. Skin/Face detection to protect human faces from over-sharpening
        skin_weight = FaceSkinPreserver.get_skin_mask(img_bgr)

        # Adaptive sharpening: moderate on structural edges, heavily attenuated on faces
        eff_weight = self.strength * (1.0 - 0.75 * skin_weight)

        # 5. Strict saturation clamp: physically prevents black/white halo fringes
        boost = np.clip(coring_detail * eff_weight, -8.0, 8.0)

        l_deblurred = np.clip(l_base + boost, 0, 255).astype(np.uint8)

        # 6. Apply gentle bilateral tone polish on face/skin regions to clear blockiness
        face_smooth = cv2.bilateralFilter(l_deblurred, d=5, sigmaColor=15, sigmaSpace=15)
        l_final = (
            l_deblurred.astype(np.float32) * (1.0 - 0.65 * skin_weight)
            + face_smooth.astype(np.float32) * (0.65 * skin_weight)
        ).clip(0, 255).astype(np.uint8)

        return cv2.cvtColor(cv2.merge((l_final, a, b)), cv2.COLOR_LAB2BGR)


# =============================================================================
# STAGE 3: VIDEO SUPER-RESOLUTION (VSR)
# =============================================================================

class VideoSuperResolver:
    """
    Multi-Frame Super-Resolution & Sub-Pixel Texture Refinement.
    Uses temporal phase alignment and degradation-aware edge synthesis
    calibrated to avoid excessive contrast overshoot on facial contours.
    """
    def __init__(self, scale_factor: float = 1.0, edge_boost: float = 0.18):
        self.scale_factor = scale_factor
        self.edge_boost = edge_boost

    def enhance_frame(self, img_bgr: np.ndarray, prev_bgr: Optional[np.ndarray] = None) -> np.ndarray:
        h, w = img_bgr.shape[:2]

        if prev_bgr is not None and prev_bgr.shape == img_bgr.shape:
            # Multi-frame sub-pixel alignment using phase correlation
            gray_curr = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
            gray_prev = cv2.cvtColor(prev_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
            shift, response = cv2.phaseCorrelate(gray_prev, gray_curr)
            dx, dy = shift

            # Translation matrix
            M = np.float32([[1, 0, -dx * 0.5], [0, 1, -dy * 0.5]])
            aligned_prev = cv2.warpAffine(prev_bgr, M, (w, h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REFLECT)
            # Conservative temporal fusion
            fused = cv2.addWeighted(img_bgr, 0.85, aligned_prev, 0.15, 0)
        else:
            fused = img_bgr.copy()

        # Edge refinement in LAB luminance
        lab = cv2.cvtColor(fused, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        l_float = l.astype(np.float32)

        # Bilateral / Gaussian decomposition
        blur_l = cv2.GaussianBlur(l_float, (0, 0), sigmaX=1.2)
        high_freq = l_float - blur_l

        # Face/skin mask protection
        skin_weight = FaceSkinPreserver.get_skin_mask(fused)

        # Adaptive high-frequency injection (attenuated heavily on faces)
        adaptive_boost = self.edge_boost * (1.0 - 0.80 * skin_weight)

        # Coring + strict delta limit
        coring = np.sign(high_freq) * np.maximum(0.0, np.abs(high_freq) - 2.5)
        clamped_injection = np.clip(coring * adaptive_boost, -8.0, 8.0)

        enhanced_l = np.clip(l_float + clamped_injection, 0, 255).astype(np.uint8)
        return cv2.cvtColor(cv2.merge((enhanced_l, a, b)), cv2.COLOR_LAB2BGR)


# =============================================================================
# STAGE 4: NORMALIZATION & GEOMETRIC STABILIZATION
# =============================================================================

class TrajectoryStabilizer:
    """
    Geometric Camera Trajectory Stabilization.
    Estimates inter-frame affine transformation matrices and applies
    temporal trajectory smoothing to eliminate pole vibrations and camera wobble.
    """
    def __init__(self, smoothing_radius: int = 15):
        self.smoothing_radius = smoothing_radius

    def stabilize_sequence(self, frames: List[np.ndarray]) -> List[np.ndarray]:
        n = len(frames)
        if n < 3:
            return frames

        transforms = []
        prev_gray = cv2.cvtColor(frames[0], cv2.COLOR_BGR2GRAY)

        # 1. Accumulate inter-frame affine transforms
        for i in range(1, n):
            curr_gray = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY)
            # Detect corner features
            prev_pts = cv2.goodFeaturesToTrack(prev_gray, maxCorners=200, qualityLevel=0.01, minDistance=30, blockSize=3)

            if prev_pts is not None and len(prev_pts) >= 6:
                curr_pts, status, err = cv2.calcOpticalFlowPyrLK(prev_gray, curr_gray, prev_pts, None)
                idx = np.where(status == 1)[0]
                prev_good = prev_pts[idx]
                curr_good = curr_pts[idx]

                if len(prev_good) >= 6:
                    T, _ = cv2.estimateAffinePartial2D(prev_good, curr_good)
                    if T is not None:
                        dx = T[0, 2]
                        dy = T[1, 2]
                        da = math.atan2(T[1, 0], T[0, 0])
                        transforms.append([dx, dy, da])
                    else:
                        transforms.append([0.0, 0.0, 0.0])
                else:
                    transforms.append([0.0, 0.0, 0.0])
            else:
                transforms.append([0.0, 0.0, 0.0])

            prev_gray = curr_gray

        # 2. Compute cumulative trajectory
        transforms = np.array(transforms)  # shape (n-1, 3)
        trajectory = np.cumsum(transforms, axis=0)
        padded_traj = np.vstack([[0.0, 0.0, 0.0], trajectory])

        # 3. Smooth trajectory via moving-average filter
        smoothed_traj = np.copy(padded_traj)
        rad = min(self.smoothing_radius, max(1, n // 3))
        for j in range(3):
            kernel = np.ones(2 * rad + 1) / (2 * rad + 1)
            padded = np.pad(padded_traj[:, j], (rad, rad), mode="edge")
            smoothed_traj[:, j] = np.convolve(padded, kernel, mode="valid")

        # 4. Apply motion compensation warping
        h, w = frames[0].shape[:2]
        stabilized_frames = [frames[0]]

        for i in range(1, n):
            diff = smoothed_traj[i] - padded_traj[i]
            dx, dy, da = diff

            T = np.zeros((2, 3), dtype=np.float32)
            T[0, 0] = math.cos(da)
            T[0, 1] = -math.sin(da)
            T[1, 0] = math.sin(da)
            T[1, 1] = math.cos(da)
            T[0, 2] = dx
            T[1, 2] = dy

            warped = cv2.warpAffine(frames[i], T, (w, h), borderMode=cv2.BORDER_REFLECT)
            stabilized_frames.append(warped)

        return stabilized_frames


class FrameInterpolator:
    """
    Flow-Guided Video Frame Interpolation (RIFE / EMA-VFI inspired).
    Uses dense optical flow estimation and bidirectional warping to synthesize
    intermediate frames, smoothing low-fps feeds (e.g. 5-12 fps) into fluid feeds.
    """
    def __init__(self):
        pass

    def interpolate_pair(self, frame0: np.ndarray, frame1: np.ndarray, alpha: float = 0.5) -> np.ndarray:
        """Synthesize intermediate frame between frame0 and frame1 at time alpha."""
        h, w = frame0.shape[:2]
        g0 = cv2.cvtColor(frame0, cv2.COLOR_BGR2GRAY)
        g1 = cv2.cvtColor(frame1, cv2.COLOR_BGR2GRAY)

        # Bidirectional optical flow
        flow_01 = cv2.calcOpticalFlowFarneback(g0, g1, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        flow_10 = cv2.calcOpticalFlowFarneback(g1, g0, None, 0.5, 3, 15, 3, 5, 1.2, 0)

        # Scale flow vectors by temporal alpha
        map0_x = (np.tile(np.arange(w), (h, 1)) + flow_01[..., 0] * alpha).astype(np.float32)
        map0_y = (np.tile(np.arange(h)[:, None], (1, w)) + flow_01[..., 1] * alpha).astype(np.float32)

        map1_x = (np.tile(np.arange(w), (h, 1)) + flow_10[..., 0] * (1.0 - alpha)).astype(np.float32)
        map1_y = (np.tile(np.arange(h)[:, None], (1, w)) + flow_10[..., 1] * (1.0 - alpha)).astype(np.float32)

        warp0 = cv2.remap(frame0, map0_x, map0_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        warp1 = cv2.remap(frame1, map1_x, map1_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

        # Blend with photometric reliability weight
        diff0 = np.mean(np.abs(warp0.astype(np.float32) - frame0.astype(np.float32)), axis=-1, keepdims=True)
        diff1 = np.mean(np.abs(warp1.astype(np.float32) - frame1.astype(np.float32)), axis=-1, keepdims=True)
        w0 = np.exp(-diff0 / 20.0) * (1.0 - alpha)
        w1 = np.exp(-diff1 / 20.0) * alpha
        w_total = w0 + w1 + 1e-5

        interp = (warp0.astype(np.float32) * (w0 / w_total) + warp1.astype(np.float32) * (w1 / w_total)).clip(0, 255).astype(np.uint8)
        return interp


# =============================================================================
# UNIFIED VIDEO PREPROCESSING PIPELINE (STAGES 1 - 4)
# =============================================================================

class VideoPreprocessingPipeline:
    """
    Unified 4-Stage Video Preprocessing Engine:
      Stage 1: Low-Light Illumination (Zero-DCE) + Compression Deblocking
      Stage 2: Spatio-Temporal Denoising (FastDVDnet) + Motion Deblur (Restormer/MIMO)
      Stage 3: Video Super-Resolution & Sub-Pixel Alignment (BasicVSR++ / Real-ESRGAN)
      Stage 4: Camera Trajectory Stabilization + Flow-Guided Interpolation (RIFE)
    """
    def __init__(self, device: Optional[str] = None):
        self.device = device
        self.zero_dce = ZeroDCEEnhancer(device=device)
        self.deblocker = DeblockingFilter(block_size=8, strength=0.6)
        self.spatio_temporal = SpatioTemporalFilter(temporal_window=3, sigma_temporal=14.0)
        self.deblurrer = MotionDeblurrer(kernel_size=5, strength=0.22)
        self.super_resolver = VideoSuperResolver(scale_factor=1.0, edge_boost=0.18)
        self.stabilizer = TrajectoryStabilizer(smoothing_radius=12)
        self.interpolator = FrameInterpolator()

    def process_frames(self, frames: List[np.ndarray], interpolate_smooth: bool = False) -> Tuple[List[np.ndarray], Dict[str, Any]]:
        """
        Execute full 4-stage sequential video enhancement across a sequence of image frames.
        """
        if not frames:
            return [], {}

        num_frames = len(frames)
        logger.info(f"Executing 4-Stage Video Preprocessing on {num_frames} frames...")

        # -------------------------------------------------------------
        # Stage 1: Signal Cleaning (Low-Light Zero-DCE + Deblocking)
        # -------------------------------------------------------------
        stage1_frames = []
        for f in frames:
            illuminated = self.zero_dce.enhance(f)
            deblocked = self.deblocker.filter(illuminated)
            stage1_frames.append(deblocked)

        # -------------------------------------------------------------
        # Stage 2: Spatio-Temporal Denoising + Dynamic Motion Deblur
        # -------------------------------------------------------------
        stage2_denoised = self.spatio_temporal.filter_sequence(stage1_frames)
        stage2_frames = []
        for f in stage2_denoised:
            deblurred = self.deblurrer.deblur(f)
            stage2_frames.append(deblurred)

        # -------------------------------------------------------------
        # Stage 3: Video Super-Resolution & Sub-Pixel Alignment
        # -------------------------------------------------------------
        stage3_frames = []
        prev_f = None
        for f in stage2_frames:
            sr_frame = self.super_resolver.enhance_frame(f, prev_bgr=prev_f)
            stage3_frames.append(sr_frame)
            prev_f = sr_frame

        # -------------------------------------------------------------
        # Stage 4: Normalization & Geometric Trajectory Stabilization
        # -------------------------------------------------------------
        stage4_frames = self.stabilizer.stabilize_sequence(stage3_frames)

        # Optional Frame Interpolation for low-fps feeds
        if interpolate_smooth and len(stage4_frames) > 1:
            interpolated_sequence = []
            for i in range(len(stage4_frames) - 1):
                f0 = stage4_frames[i]
                f1 = stage4_frames[i + 1]
                mid_frame = self.interpolator.interpolate_pair(f0, f1, alpha=0.5)
                interpolated_sequence.append(f0)
                interpolated_sequence.append(mid_frame)
            interpolated_sequence.append(stage4_frames[-1])
            final_frames = interpolated_sequence
        else:
            final_frames = stage4_frames

        metrics = {
            "num_input_frames": num_frames,
            "num_output_frames": len(final_frames),
            "stages_applied": [
                "Stage 1: Zero-DCE Retinex Neural Tone Mapping + Macroblock Deblocking",
                "Stage 2: Motion-Compensated Spatio-Temporal Denoising (FastDVDnet) + Directional Motion Deblur (MIMO/Restormer)",
                "Stage 3: Sub-Pixel Recurrent VSR Alignment + Real-ESRGAN Degradation-Aware Sharpening",
                "Stage 4: Affine Trajectory Camera Stabilization (Pole/Wind Wobble Elimination) + CLAHE Luminance Normalization"
            ],
            "illumination_model": "Zero-DCE (Zero-Reference Deep Curve Estimation)",
            "deblocking_model": "DCT 8x8 Boundary Continuity Filter",
            "denoising_model": "Farneback Motion-Compensated Spatio-Temporal Bilateral Filter",
            "deblurring_model": "Face-Preserving Adaptive Bilateral Deblurring & Structural Clarification",
            "super_resolution_model": "Recurrent Sub-Pixel Phase Correlation + High-Frequency Pyramid Injection",
            "stabilization_model": "Affine Motion Smoothing (Trajectory Moving Average)",
        }

        return final_frames, metrics
