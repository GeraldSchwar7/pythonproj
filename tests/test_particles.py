import copy
import os
import tempfile
import unittest
from types import SimpleNamespace

from PIL import Image

from layer import Layer
from particle_clip import ParticleClip
from particle_rendering import (
    particle_source_geometry,
    render_particle_overlay,
)


class ParticleClipTests(unittest.TestCase):
    def test_keyframes_round_trip_and_copy_independently(self):
        clip = ParticleClip(seed=23)
        clip.set_keyframe("speed", 0.0, 100.0)
        clip.set_keyframe("speed", 2.0, 300.0)
        clip.set_keyframe("size_variation", 0.0, 0.2)
        clip.set_keyframe("scattering", 0.0, 45.0)
        clip.set_keyframe("speed_variance", 0.0, 0.5)

        restored = ParticleClip.from_dict(clip.to_dict())
        duplicate = copy.copy(restored)
        duplicate.set_keyframe("speed", 1.0, 500.0)

        self.assertEqual(restored.evaluate_property("speed", 1.0), 200.0)
        self.assertEqual(restored.evaluate_property("scattering", 0.0), 45.0)
        self.assertEqual(restored.evaluate_property("speed_variance", 0.0), 0.5)
        self.assertEqual(restored.seed, 23)
        self.assertEqual(len(restored.keyframe_tracks["speed"].keyframes), 2)
        self.assertEqual(len(duplicate.keyframe_tracks["speed"].keyframes), 3)

    def test_legacy_particle_data_defaults_new_emission_properties(self):
        state = ParticleClip(seed=5).to_dict()
        state.pop("scattering")
        state.pop("speed_variance")

        restored = ParticleClip.from_dict(state)

        self.assertEqual(restored.scattering, 0.0)
        self.assertEqual(restored.speed_variance, 0.0)

    def test_layer_keeps_particle_effects_separate_from_primary_media(self):
        layer = Layer("Effects")
        base_clip = SimpleNamespace(
            media_type="image",
            contains_time=lambda _time: True,
        )
        particle_clip = ParticleClip(start_time=0.0, duration=2.0, seed=4)
        layer.add_clip(base_clip)
        layer.add_clip(particle_clip)

        self.assertIs(layer.get_clip_at_time(1.0), base_clip)
        self.assertEqual(layer.get_particle_clips_at_time(1.0), [particle_clip])
        self.assertEqual(layer.get_particle_clips_at_time(2.0), [])

    def test_particle_rendering_is_deterministic_for_seeking_and_source_has_ray(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            image_path = os.path.join(temporary_directory, "spark.png")
            Image.new("RGBA", (8, 8), (255, 255, 255, 255)).save(image_path)
            clip = ParticleClip(
                image_path,
                duration=3.0,
                angle=-90.0,
                speed=40.0,
                gravity=10.0,
                size_variation=0.2,
                scattering=45.0,
                speed_variance=0.5,
                seed=1,
            )
            image_cache = {}

            first = render_particle_overlay(
                clip,
                0.8,
                (64, 64),
                image_cache=image_cache,
            )
            repeat = render_particle_overlay(
                clip,
                0.8,
                (64, 64),
                image_cache=image_cache,
            )
            geometry = particle_source_geometry(
                clip,
                0.8,
                (64, 64),
                1.0,
                image_cache,
            )

        self.assertIsNotNone(first)
        self.assertEqual(first.tobytes(), repeat.tobytes())
        self.assertIsNotNone(first.getchannel("A").getbbox())
        self.assertEqual(geometry[2][0], 32.0)
        self.assertLess(geometry[2][1], geometry[1][1])

    def test_scattering_and_speed_variance_change_deterministic_motion(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            image_path = os.path.join(temporary_directory, "spark.png")
            Image.new("RGBA", (8, 8), (255, 255, 255, 255)).save(image_path)
            settings = {
                "file_path": image_path,
                "duration": 3.0,
                "angle": -90.0,
                "speed": 120.0,
                "gravity": 0.0,
                "size_variation": 0.0,
                "seed": 19,
            }
            baseline = render_particle_overlay(
                ParticleClip(**settings),
                0.8,
                (64, 64),
            )
            dispersed_clip = ParticleClip(
                **settings,
                scattering=75.0,
                speed_variance=0.7,
            )
            dispersed = render_particle_overlay(
                dispersed_clip,
                0.8,
                (64, 64),
            )
            repeated = render_particle_overlay(
                dispersed_clip,
                0.8,
                (64, 64),
            )

        self.assertNotEqual(baseline.tobytes(), dispersed.tobytes())
        self.assertEqual(dispersed.tobytes(), repeated.tobytes())

    def test_invalid_emitter_values_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Opacity"):
            ParticleClip(opacity=1.5)
        with self.assertRaisesRegex(ValueError, "Speed"):
            ParticleClip(speed=float("inf"))
        with self.assertRaisesRegex(ValueError, "Scattering"):
            ParticleClip(scattering=181.0)
        with self.assertRaisesRegex(ValueError, "Speed variance"):
            ParticleClip(speed_variance=1.1)


if __name__ == "__main__":
    unittest.main()
