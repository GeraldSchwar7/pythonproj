"""Independent tracker for the hand assigned to layer-effect controls.

The tracker owns its own MediaPipe HandLandmarker instance. Camera frames are only
sent to it by app.py while an effect popup is active, so it has no processing
cost during normal editor use beyond the allocated model instance.
"""

from hand_tracker import HandTracker


class SecondaryTracker(HandTracker):
    """Hand tracker dedicated to the currently assigned effect-control hand."""

    def __init__(
        self,
        model_path=None,
        detection_confidence=0.5,
        tracking_confidence=0.5,
        tracking_width=480,
        swap_handedness=False,
    ):
        super().__init__(
            model_path=model_path,
            max_hands=2,
            detection_confidence=detection_confidence,
            tracking_confidence=tracking_confidence,
            tracking_width=tracking_width,
            swap_handedness=swap_handedness,
        )
        self.active = False

    def set_active(self, active):
        active = bool(active)
        if self.active == active:
            return
        self.active = active
        if not active:
            self.results = None
            self.cancel_pinch()

    def process_effect_hand(self, frame, handedness):
        """Process a frame only while active and return the requested hand."""
        if not self.active:
            return None
        self.process(frame)
        return self.get_landmarks(frame, handedness)
