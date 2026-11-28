import unittest
from types import SimpleNamespace

from keyframes import KeyframeTrack
from layer import Layer
from display_panel import DisplayPanel
from timeline_panel import TimelinePanel


class KeyframeTrackTests(unittest.TestCase):
    def test_numeric_values_interpolate_and_clamp_to_endpoints(self):
        track = KeyframeTrack()
        track.set_keyframe(4, 8)
        track.set_keyframe(2, 4)

        self.assertEqual(track.evaluate(0), 4)
        self.assertEqual(track.evaluate(3), 6.0)
        self.assertEqual(track.evaluate(8), 8)

    def test_vector_values_interpolate(self):
        track = KeyframeTrack()
        track.set_keyframe(0, [0, 10])
        track.set_keyframe(2, [10, 20])

        self.assertEqual(track.evaluate(1), [5.0, 15.0])

    def test_step_interpolation_preserves_discrete_values(self):
        track = KeyframeTrack()
        track.set_keyframe(0, False, interpolation="step")
        track.set_keyframe(1, True, interpolation="step")

        self.assertFalse(track.evaluate(0.5))
        self.assertTrue(track.evaluate(1))

    def test_setting_same_time_replaces_and_removal_reports_result(self):
        track = KeyframeTrack()
        track.set_keyframe(1, 2)
        track.set_keyframe(1, 5)

        self.assertEqual(len(track.keyframes), 1)
        self.assertEqual(track.evaluate(1), 5)
        self.assertTrue(track.remove_keyframe(1))
        self.assertFalse(track.remove_keyframe(1))
        self.assertEqual(track.evaluate(0, default=3), 3)

    def test_track_serialization_round_trip(self):
        track = KeyframeTrack()
        track.set_keyframe(0.5, {"position": [1, 2]}, interpolation="step")

        restored = KeyframeTrack.from_dict(track.to_dict())

        self.assertEqual(restored.keyframes, track.keyframes)

    def test_layer_evaluates_a_property_through_its_track(self):
        layer = Layer("Animated")
        layer.opacity = 0.4
        layer.set_keyframe("opacity", 0, 0.2)
        layer.set_keyframe("opacity", 2, 1.0)

        self.assertAlmostEqual(layer.evaluate_property("opacity", 1), 0.6)
        self.assertEqual(layer.evaluate_property("scale", 1), 1.0)

    def test_viewport_property_lookup_uses_the_playhead_time(self):
        display = DisplayPanel.__new__(DisplayPanel)
        display.viewport_time = 1.0
        layer = Layer("Animated")
        layer.opacity = 0.2
        layer.set_keyframe("opacity", 0, 0.0)
        layer.set_keyframe("opacity", 2, 1.0)

        self.assertEqual(display._layer_property(layer, "opacity"), 0.5)

    def test_timeline_state_restores_hsv_values_and_keyframes(self):
        layer = Layer("Animated")
        layer.hue_shift = 20
        layer.saturation = 1.4
        layer.value = 0.8
        layer.set_keyframe("hue_shift", 0, 10)
        panel = SimpleNamespace(
            timeline_duration=10,
            layers=[layer],
            selected_layer=layer,
            selected_clip=None,
            on_timeline_changed=None,
            redraw=lambda: None,
        )
        state = TimelinePanel._capture_timeline_state(panel)

        layer.hue_shift = 90
        layer.saturation = 0.3
        layer.value = 1.7
        layer.set_keyframe("hue_shift", 2, 80)
        TimelinePanel._restore_timeline_state(panel, state)

        self.assertEqual(layer.hue_shift, 20)
        self.assertEqual(layer.saturation, 1.4)
        self.assertEqual(layer.value, 0.8)
        self.assertEqual(
            layer.keyframe_tracks["hue_shift"].keyframes,
            [{"time": 0.0, "value": 10, "interpolation": "linear"}],
        )

    def test_linear_interpolation_rejects_incompatible_values(self):
        track = KeyframeTrack()
        track.set_keyframe(0, "left")

        with self.assertRaisesRegex(ValueError, "Linear interpolation"):
            track.set_keyframe(1, "right")
        self.assertEqual(track.evaluate(0.5), "left")

    def test_invalid_keyframe_time_and_interpolation_are_rejected(self):
        track = KeyframeTrack()
        with self.assertRaises(ValueError):
            track.set_keyframe(-1, 0)
        with self.assertRaises(ValueError):
            track.set_keyframe(0, 0, interpolation="cubic")


if __name__ == "__main__":
    unittest.main()
