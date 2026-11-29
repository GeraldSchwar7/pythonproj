# ============================================================
# LAYER MODEL
# ============================================================

from keyframes import KeyframeTrack


class Layer:

    def __init__(
        self,
        name
    ):

        self.name = name

        # Is this layer rendered?
        self.visible = True

        # ==================================================
        # VIEWPORT TRANSFORM
        # ==================================================

        self.x = 0
        self.y = 0

        self.scale = 1.0
        self.opacity = 1.0
        self.hue_shift = 0.0
        self.saturation = 1.0
        self.value = 1.0
        self.keyframe_tracks = {}

        # ==================================================
        # TIMELINE MEDIA
        # ==================================================

        self.clips = []

    # ======================================================
    # ADD CLIP
    # ======================================================

    def add_clip(
        self,
        clip
    ):

        self.clips.append(
            clip
        )

    # ======================================================
    # REMOVE CLIP
    # ======================================================

    def remove_clip(
        self,
        clip
    ):

        if clip in self.clips:

            self.clips.remove(
                clip
            )

    # ======================================================
    # GET ACTIVE CLIP
    # ======================================================

    def get_clip_at_time(
        self,
        project_time
    ):

        # Search backwards so that if clips overlap
        # on one layer, the most recently added clip
        # takes priority.

        for clip in reversed(
            self.clips
        ):

            if getattr(clip, "media_type", None) == "particles":
                continue

            if clip.contains_time(
                project_time
            ):

                return clip

        return None

    def get_particle_clips_at_time(self, project_time):
        return [
            clip
            for clip in self.clips
            if (
                getattr(clip, "media_type", None) == "particles"
                and clip.contains_time(project_time)
            )
        ]

    def set_keyframe(
        self,
        property_name,
        time,
        value,
        interpolation="linear",
    ):
        if not isinstance(property_name, str) or not property_name:
            raise ValueError("A keyframe property name must be non-empty.")
        track = self.keyframe_tracks.setdefault(
            property_name,
            KeyframeTrack(),
        )
        track.set_keyframe(time, value, interpolation)

    def remove_keyframe(self, property_name, time):
        track = self.keyframe_tracks.get(property_name)
        if track is None or not track.remove_keyframe(time):
            return False
        if not track.keyframes:
            del self.keyframe_tracks[property_name]
        return True

    def evaluate_property(self, property_name, time, default=None):
        current_value = getattr(self, property_name, default)
        track = self.keyframe_tracks.get(property_name)
        if track is None:
            return current_value
        return track.evaluate(time, current_value)