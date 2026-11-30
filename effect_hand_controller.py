import math
import time


class HandLandmarkSmoother:
    def __init__(self, alpha=0.35):
        if not 0.0 < alpha <= 1.0:
            raise ValueError("Smoothing alpha must be between 0 and 1.")
        self.alpha = float(alpha)
        self._landmarks = None

    def reset(self):
        self._landmarks = None

    def update(self, landmarks):
        if not landmarks:
            self.reset()
            return None

        if (
            self._landmarks is None
            or self._landmarks.keys() != landmarks.keys()
        ):
            self._landmarks = {
                index: (float(point[0]), float(point[1]))
                for index, point in landmarks.items()
            }
        else:
            smoothed_landmarks = {}
            for index, point in landmarks.items():
                previous = self._landmarks[index]
                smoothed_landmarks[index] = (
                    previous[0] + self.alpha * (point[0] - previous[0]),
                    previous[1] + self.alpha * (point[1] - previous[1]),
                )
            self._landmarks = smoothed_landmarks
        return dict(self._landmarks)


class EffectHandController:
    PINCH_ROTATION_THRESHOLD = 0.14
    DISTANCE_VALUE_MIN = 0.14
    DISTANCE_VALUE_MAX = 0.75
    KEYFRAME_HOLD_DURATION = 0.6
    MAX_ROTATION_STEP = 20.0
    MIN_ROTATION_STEP = 0.4

    def __init__(self):
        self._previous_rotation = None
        self._fist_started_at = None
        self._keyframe_fired = False

    def reset(self):
        self._previous_rotation = None
        self._fist_started_at = None
        self._keyframe_fired = False

    def update(self, landmarks, current_time=None):
        if not self._has_required_landmarks(landmarks):
            self.reset()
            return {"active": False, "keyframe": False}

        current_time = (
            time.monotonic() if current_time is None else current_time
        )
        if self._is_fist(landmarks):
            self._previous_rotation = None
            if self._fist_started_at is None:
                self._fist_started_at = current_time
            keyframe = (
                not self._keyframe_fired
                and current_time - self._fist_started_at
                >= self.KEYFRAME_HOLD_DURATION
            )
            if keyframe:
                self._keyframe_fired = True
            return {"active": False, "keyframe": keyframe}

        self._fist_started_at = None
        self._keyframe_fired = False

        palm_size = self._distance(landmarks[0], landmarks[9])
        if palm_size <= 0:
            self.reset()
            return {"active": False, "keyframe": False}

        rotation = math.degrees(
            math.atan2(
                landmarks[17][1] - landmarks[5][1],
                landmarks[17][0] - landmarks[5][0],
            )
        )
        rotation_delta = 0.0
        if self._previous_rotation is not None:
            rotation_delta = (
                rotation - self._previous_rotation + 180.0
            ) % 360.0 - 180.0
            if abs(rotation_delta) < self.MIN_ROTATION_STEP:
                rotation_delta = 0.0
            else:
                rotation_delta = max(
                    -self.MAX_ROTATION_STEP,
                    min(self.MAX_ROTATION_STEP, rotation_delta),
                )
        self._previous_rotation = rotation

        pinch_ratio = self._distance(landmarks[4], landmarks[8]) / palm_size
        if pinch_ratio <= self.PINCH_ROTATION_THRESHOLD:
            return {
                "active": True,
                "keyframe": False,
                "mode": "rotation",
                "rotation_delta": rotation_delta,
            }

        normalized_value = (
            (pinch_ratio - self.DISTANCE_VALUE_MIN)
            / (self.DISTANCE_VALUE_MAX - self.DISTANCE_VALUE_MIN)
        )
        return {
            "active": True,
            "keyframe": False,
            "mode": "distance",
            "normalized_value": max(0.0, min(1.0, normalized_value)),
        }

    @staticmethod
    def _has_required_landmarks(landmarks):
        return (
            landmarks is not None
            and all(index in landmarks for index in (0, 4, 5, 8, 9, 17))
        )

    @staticmethod
    def _distance(point1, point2):
        return math.hypot(
            point2[0] - point1[0],
            point2[1] - point1[1],
        )

    @classmethod
    def _is_fist(cls, landmarks):
        for tip, pip, mcp in (
            (8, 6, 5),
            (12, 10, 9),
            (16, 14, 13),
            (20, 18, 17),
        ):
            if not all(index in landmarks for index in (tip, pip, mcp)):
                return False
            tip_distance = cls._distance(landmarks[0], landmarks[tip])
            pip_distance = cls._distance(landmarks[0], landmarks[pip])
            mcp_distance = cls._distance(landmarks[0], landmarks[mcp])
            if tip_distance > max(pip_distance, mcp_distance):
                return False
        return True
