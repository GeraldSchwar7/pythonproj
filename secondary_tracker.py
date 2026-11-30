"""Independent MediaPipe tracker for the hand assigned to effect controls."""

import os
import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision


class SecondaryTracker:
    """Tracks only the hand role used by effect popups.

    The tracker is inactive during normal editor use. MediaPipe can inspect up to
    two candidates so the requested Left/Right hand can be selected reliably,
    but only the assigned effect hand is exposed to the rest of the application.
    """

    def __init__(
        self,
        model_path=None,
        detection_confidence=0.5,
        tracking_confidence=0.5,
        tracking_width=480,
        swap_handedness=False,
        handedness="Right",
    ):
        if model_path is None:
            model_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "models",
                "hand_landmarker.task",
            )
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                "\nHand Landmarker model was not found.\n"
                f"Expected location:\n{model_path}\n"
            )

        self.tracking_width = int(tracking_width)
        self.swap_handedness = bool(swap_handedness)
        self.handedness = self._normalize_handedness(handedness)
        self.active = False
        self.results = None
        self.start_time = time.monotonic()
        self.last_process_time = 0.0
        self.tracking_interval = 1 / 30

        options = vision.HandLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=model_path),
            running_mode=vision.RunningMode.VIDEO,
            # Two candidates are needed to reliably choose a requested hand.
            num_hands=2,
            min_hand_detection_confidence=detection_confidence,
            min_tracking_confidence=tracking_confidence,
        )
        self.landmarker = vision.HandLandmarker.create_from_options(options)

    @staticmethod
    def _normalize_handedness(handedness):
        value = str(handedness).strip().title()
        if value not in ("Left", "Right"):
            raise ValueError("Handedness must be 'Left' or 'Right'.")
        return value

    def set_handedness(self, handedness):
        handedness = self._normalize_handedness(handedness)
        if handedness == self.handedness:
            return
        self.handedness = handedness
        self.results = None
        self.last_process_time = 0.0

    def set_active(self, active):
        active = bool(active)
        if self.active == active:
            return
        self.active = active
        self.results = None
        self.last_process_time = 0.0

    def _hand_index(self):
        if self.results is None or not self.results.hand_landmarks:
            return None
        handedness_results = getattr(self.results, "handedness", None)
        if not handedness_results:
            return None

        requested = self.handedness.casefold()
        if self.swap_handedness:
            requested = {"left": "right", "right": "left"}[requested]

        for index, classifications in enumerate(handedness_results):
            if not classifications:
                continue
            classification = classifications[0]
            label = (
                getattr(classification, "category_name", None)
                or getattr(classification, "display_name", None)
                or getattr(classification, "label", None)
            )
            if isinstance(label, str) and label.casefold() == requested:
                return index
        return None

    def process(self, frame):
        if not self.active:
            return None
        current_time = time.monotonic()
        if current_time - self.last_process_time < self.tracking_interval:
            return self.results
        self.last_process_time = current_time

        height, width = frame.shape[:2]
        scale = self.tracking_width / width
        tracking_height = max(1, int(height * scale))
        small_frame = cv2.resize(
            frame,
            (self.tracking_width, tracking_height),
            interpolation=cv2.INTER_AREA,
        )
        rgb_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB).copy(order="C")
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        timestamp_ms = int((current_time - self.start_time) * 1000)
        self.results = self.landmarker.detect_for_video(mp_image, timestamp_ms)
        return self.results

    def get_landmarks(self, frame):
        hand_index = self._hand_index()
        if hand_index is None:
            return None
        height, width = frame.shape[:2]
        return {
            index: (int(landmark.x * width), int(landmark.y * height))
            for index, landmark in enumerate(self.results.hand_landmarks[hand_index])
        }

    def process_effect_hand(self, frame, handedness=None, shared_results=None):
        if handedness is not None:
            self.set_handedness(handedness)
        if not self.active:
            return None

        if shared_results is not None:
            # Reuse the primary two-hand MediaPipe pass. This keeps the tracker
            # role independent while avoiding a second native inference pass.
            self.results = shared_results
        else:
            self.process(frame)
        return self.get_landmarks(frame)

    def close(self):
        self.landmarker.close()
