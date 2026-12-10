"""Effect-control adapter that reuses the primary HandTracker result."""

from hand_tracker import HandTracker


class SecondaryTracker(HandTracker):
    """Expose the primary tracked hand to effect controls only when active.

    This class intentionally does not call HandTracker.__init__(), so it does
    not create a second MediaPipe detector. It inherits the landmark access
    behavior while borrowing the primary tracker's current result.
    """

    def __init__(self, primary_tracker):
        self.primary_tracker = primary_tracker
        self.active = False
        self.results = None

    def set_active(self, active):
        self.active = bool(active)
        if not self.active:
            self.results = None

    def process_effect_hand(self, frame):
        if not self.active:
            self.results = None
            return None
        self.results = self.primary_tracker.results
        return self.get_landmarks(frame)

    def close(self):
        # The primary tracker owns the MediaPipe landmarker.
        self.results = None
