import bisect
import copy
import math


class KeyframeTrack:
    INTERPOLATIONS = {"linear", "step"}

    def __init__(self):
        self._keyframes = []

    @property
    def keyframes(self):
        return copy.deepcopy(self._keyframes)

    def set_keyframe(self, time, value, interpolation="linear"):
        time = self._validate_time(time)
        if (
            not isinstance(interpolation, str)
            or interpolation not in self.INTERPOLATIONS
        ):
            raise ValueError(
                "Unsupported keyframe interpolation: {}".format(interpolation)
            )
        self._validate_value(value)

        times = [keyframe["time"] for keyframe in self._keyframes]
        index = bisect.bisect_left(times, time)
        keyframe = {
            "time": time,
            "value": copy.deepcopy(value),
            "interpolation": interpolation,
        }
        updated_keyframes = self._keyframes.copy()
        if index < len(times) and times[index] == time:
            updated_keyframes[index] = keyframe
        else:
            updated_keyframes.insert(index, keyframe)

        for left, right in zip(updated_keyframes, updated_keyframes[1:]):
            if left["interpolation"] == "linear":
                self._interpolate(left["value"], right["value"], 0.0)
        self._keyframes = updated_keyframes

    def remove_keyframe(self, time):
        time = self._validate_time(time)
        times = [keyframe["time"] for keyframe in self._keyframes]
        index = bisect.bisect_left(times, time)
        if index >= len(times) or times[index] != time:
            return False
        del self._keyframes[index]
        return True

    def get_keyframe(self, time):
        time = self._validate_time(time)
        times = [keyframe["time"] for keyframe in self._keyframes]
        index = bisect.bisect_left(times, time)
        if index >= len(times) or times[index] != time:
            return None
        return copy.deepcopy(self._keyframes[index])

    def has_keyframe(self, time):
        return self.get_keyframe(time) is not None

    def evaluate(self, time, default=None):
        time = self._validate_time(time)
        if not self._keyframes:
            return copy.deepcopy(default)

        times = [keyframe["time"] for keyframe in self._keyframes]
        right_index = bisect.bisect_right(times, time)
        if right_index == 0:
            return copy.deepcopy(self._keyframes[0]["value"])
        if right_index == len(self._keyframes):
            return copy.deepcopy(self._keyframes[-1]["value"])

        left = self._keyframes[right_index - 1]
        right = self._keyframes[right_index]
        if left["interpolation"] == "step":
            return copy.deepcopy(left["value"])

        interval = right["time"] - left["time"]
        fraction = (time - left["time"]) / interval
        return self._interpolate(left["value"], right["value"], fraction)

    def to_dict(self):
        return {"keyframes": self.keyframes}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or not isinstance(
            data.get("keyframes"), list
        ):
            raise ValueError("A keyframe track must contain a keyframes list.")

        track = cls()
        previous_time = -1.0
        for keyframe in data["keyframes"]:
            if not isinstance(keyframe, dict):
                raise ValueError("A keyframe must be an object.")
            time = cls._validate_time(keyframe.get("time"))
            if time <= previous_time:
                raise ValueError("Keyframes must be sorted by unique times.")
            track.set_keyframe(
                time,
                keyframe.get("value"),
                keyframe.get("interpolation", "linear"),
            )
            previous_time = time
        return track

    @staticmethod
    def _validate_time(time):
        if isinstance(time, bool) or not isinstance(time, (int, float)):
            raise TypeError("Keyframe time must be a number.")
        try:
            time = float(time)
        except OverflowError as error:
            raise ValueError("Keyframe time must be finite.") from error
        if not math.isfinite(time) or time < 0:
            raise ValueError("Keyframe time must be finite and non-negative.")
        return time

    @classmethod
    def _validate_value(cls, value):
        if value is None or isinstance(value, (str, bool)):
            return
        if isinstance(value, (int, float)):
            try:
                finite = math.isfinite(float(value))
            except OverflowError as error:
                raise ValueError("Numeric keyframe values must be finite.") from error
            if not finite:
                raise ValueError("Numeric keyframe values must be finite.")
            return
        if isinstance(value, (list, tuple)):
            for item in value:
                cls._validate_value(item)
            return
        if isinstance(value, dict):
            if any(not isinstance(key, str) for key in value):
                raise TypeError("Keyframe object keys must be strings.")
            for item in value.values():
                cls._validate_value(item)
            return
        raise TypeError("Keyframe values must be JSON-compatible.")

    @classmethod
    def _interpolate(cls, left, right, fraction):
        if (
            isinstance(left, (int, float))
            and not isinstance(left, bool)
            and isinstance(right, (int, float))
            and not isinstance(right, bool)
        ):
            return left + (right - left) * fraction

        if (
            isinstance(left, (list, tuple))
            and isinstance(right, type(left))
            and len(left) == len(right)
        ):
            values = [
                cls._interpolate(left_item, right_item, fraction)
                for left_item, right_item in zip(left, right)
            ]
            return tuple(values) if isinstance(left, tuple) else values

        raise ValueError(
            "Linear interpolation requires matching numeric values."
        )
