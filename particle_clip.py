import copy
import math
import os
import random

from keyframes import KeyframeTrack


PARTICLE_PROPERTIES = (
    "x",
    "y",
    "scale",
    "angle",
    "opacity",
    "speed",
    "gravity",
    "size_variation",
    "scattering",
    "speed_variance",
)

PARTICLE_ADDED_DEFAULTS = {
    "scattering": 0.0,
    "speed_variance": 0.0,
}


def _finite_number(value, name):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("{} must be a finite number.".format(name)) from error
    if not math.isfinite(value):
        raise ValueError("{} must be a finite number.".format(name))
    return value


class ParticleClip:
    media_type = "particles"

    def __init__(
        self,
        file_path="",
        start_time=0.0,
        duration=5.0,
        source_start_time=0.0,
        x=0.0,
        y=0.0,
        scale=1.0,
        angle=-90.0,
        opacity=0.9,
        speed=160.0,
        gravity=80.0,
        size_variation=0.25,
        seed=None,
        keyframe_tracks=None,
        scattering=0.0,
        speed_variance=0.0,
    ):
        self.file_path = file_path or ""
        if not isinstance(self.file_path, str):
            raise ValueError("Particle image path must be a string.")
        self.start_time = max(0.0, _finite_number(start_time, "Start time"))
        self.duration = max(0.05, _finite_number(duration, "Duration"))
        self.source_start_time = max(
            0.0,
            _finite_number(source_start_time, "Source start time"),
        )
        self.x = _finite_number(x, "X position")
        self.y = _finite_number(y, "Y position")
        self.scale = self._bounded(scale, "Scale", 0.05, 10.0)
        self.angle = self._bounded(angle, "Angle", -180.0, 180.0)
        self.opacity = self._bounded(opacity, "Opacity", 0.0, 1.0)
        self.speed = self._bounded(speed, "Speed", 0.0, 1000.0)
        self.gravity = self._bounded(gravity, "Gravity", 0.0, 1000.0)
        self.size_variation = self._bounded(
            size_variation,
            "Size variation",
            0.0,
            1.0,
        )
        self.scattering = self._bounded(
            scattering,
            "Scattering",
            0.0,
            180.0,
        )
        self.speed_variance = self._bounded(
            speed_variance,
            "Speed variance",
            0.0,
            1.0,
        )
        self.seed = (
            random.randrange(0, 2 ** 31)
            if seed is None
            else int(seed)
        )
        self.keyframe_tracks = keyframe_tracks or {}

    @staticmethod
    def _bounded(value, name, minimum, maximum):
        value = _finite_number(value, name)
        if not minimum <= value <= maximum:
            raise ValueError(
                "{} must be between {} and {}.".format(
                    name,
                    minimum,
                    maximum,
                )
            )
        return value

    @property
    def end_time(self):
        return self.start_time + self.duration

    @property
    def name(self):
        image_name = os.path.basename(self.file_path)
        return "Particles: {}".format(image_name) if image_name else "Particles"

    def contains_time(self, project_time):
        return self.start_time <= project_time < self.end_time

    def local_time(self, project_time):
        return max(
            0.0,
            self.source_start_time + project_time - self.start_time,
        )

    def evaluate_property(self, property_name, time, default=None):
        current_value = getattr(self, property_name, default)
        track = self.keyframe_tracks.get(property_name)
        if track is None:
            return current_value
        return track.evaluate(time, current_value)

    def set_keyframe(self, property_name, time, value, interpolation="linear"):
        if property_name not in PARTICLE_PROPERTIES:
            raise ValueError("Unsupported particle property: {}".format(property_name))
        value = self._validate_property(property_name, value)
        track = self.keyframe_tracks.setdefault(property_name, KeyframeTrack())
        track.set_keyframe(time, value, interpolation)

    def remove_keyframe(self, property_name, time):
        track = self.keyframe_tracks.get(property_name)
        if track is None or not track.remove_keyframe(time):
            return False
        if not track.keyframes:
            del self.keyframe_tracks[property_name]
        return True

    def set_property_at_time(self, property_name, time, value):
        value = self._validate_property(property_name, value)
        track = self.keyframe_tracks.get(property_name)
        if track is not None and track.keyframes:
            existing = track.get_keyframe(time)
            interpolation = (
                existing["interpolation"]
                if existing is not None
                else "linear"
            )
            self.set_keyframe(property_name, time, value, interpolation)
        else:
            setattr(self, property_name, value)

    def _validate_property(self, property_name, value):
        if property_name not in PARTICLE_PROPERTIES:
            raise ValueError("Unsupported particle property: {}".format(property_name))
        if property_name in ("x", "y"):
            return _finite_number(value, property_name)
        ranges = {
            "scale": (0.05, 10.0),
            "angle": (-180.0, 180.0),
            "opacity": (0.0, 1.0),
            "speed": (0.0, 1000.0),
            "gravity": (0.0, 1000.0),
            "size_variation": (0.0, 1.0),
            "scattering": (0.0, 180.0),
            "speed_variance": (0.0, 1.0),
        }
        minimum, maximum = ranges[property_name]
        return self._bounded(value, property_name, minimum, maximum)

    def history_state(self):
        return (
            self.file_path,
            tuple(getattr(self, name) for name in PARTICLE_PROPERTIES),
            self.seed,
            tuple(
                (name, track.to_dict())
                for name, track in sorted(self.keyframe_tracks.items())
            ),
        )

    def to_dict(self):
        state = {
            "type": self.media_type,
            "file_path": self.file_path,
            "start_time": self.start_time,
            "duration": self.duration,
            "source_start_time": self.source_start_time,
            "seed": self.seed,
            "keyframes": {
                name: track.to_dict()
                for name, track in self.keyframe_tracks.items()
            },
        }
        state.update(
            {name: getattr(self, name) for name in PARTICLE_PROPERTIES}
        )
        return state

    @classmethod
    def from_dict(cls, state):
        clip = cls(
            file_path=state["file_path"],
            start_time=state["start_time"],
            duration=state["duration"],
            source_start_time=state.get("source_start_time", 0.0),
            seed=state["seed"],
            **{
                name: (
                    state[name]
                    if name not in PARTICLE_ADDED_DEFAULTS
                    else state.get(name, PARTICLE_ADDED_DEFAULTS[name])
                )
                for name in PARTICLE_PROPERTIES
            },
        )
        clip.keyframe_tracks = {
            name: KeyframeTrack.from_dict(track_data)
            for name, track_data in state.get("keyframes", {}).items()
        }
        return clip

    def restore_history_state(self, state):
        self.file_path, values, self.seed, keyframe_tracks = state
        for name, value in zip(PARTICLE_PROPERTIES, values):
            setattr(self, name, value)
        self.keyframe_tracks = {
            name: KeyframeTrack.from_dict(track_data)
            for name, track_data in keyframe_tracks
        }

    def __copy__(self):
        duplicate = type(self)(
            file_path=self.file_path,
            start_time=self.start_time,
            duration=self.duration,
            source_start_time=self.source_start_time,
            x=self.x,
            y=self.y,
            scale=self.scale,
            angle=self.angle,
            opacity=self.opacity,
            speed=self.speed,
            gravity=self.gravity,
            size_variation=self.size_variation,
            seed=self.seed,
            scattering=self.scattering,
            speed_variance=self.speed_variance,
        )
        duplicate.keyframe_tracks = copy.deepcopy(self.keyframe_tracks)
        return duplicate
