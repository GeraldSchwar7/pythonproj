import os
import tempfile
import unittest

from project_file import load_project_file, save_project_file
from keyframes import KeyframeTrack
from particle_clip import ParticleClip


def _project_state(media_path):
    opacity_track = KeyframeTrack()
    opacity_track.set_keyframe(0.0, 0.25)
    opacity_track.set_keyframe(5.0, 0.9)
    return {
        "assets": [str(media_path)],
        "layers": [
            {
                "name": "Footage",
                "visible": True,
                "x": 12,
                "y": -4,
                "scale": 1.25,
                "opacity": 0.8,
                "hue_shift": 32.0,
                "saturation": 1.4,
                "value": 0.75,
                "keyframes": {"opacity": opacity_track.to_dict()},
                "clips": [
                    {
                        "file_path": str(media_path),
                        "start_time": 2.0,
                        "duration": 8.5,
                        "source_start_time": 1.25,
                    }
                ],
            }
        ],
        "timeline": {
            "duration": 30.0,
            "current_time": 3.5,
            "pixels_per_second": 82.0,
            "viewport_resolution": [1280, 720],
        },
    }


class ProjectFileTests(unittest.TestCase):
    def test_round_trip_preserves_linked_media_and_timeline_state(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            project_directory = os.path.join(temporary_directory, "edit")
            os.makedirs(project_directory)
            media_path = os.path.join(project_directory, "clip.mp4")
            with open(media_path, "wb") as media_file:
                media_file.write(b"linked source")
            project_path = os.path.join(project_directory, "test.monday")
            cache_path = os.path.join(temporary_directory, "cache")
            expected = _project_state(media_path)

            save_project_file(project_path, expected, cache_path)
            actual = load_project_file(project_path, cache_path)

            self.assertTrue(os.path.samefile(actual["assets"][0], media_path))
            self.assertEqual(actual["layers"][0]["name"], "Footage")
            self.assertEqual(actual["layers"][0]["x"], 12)
            self.assertEqual(actual["layers"][0]["hue_shift"], 32.0)
            self.assertEqual(actual["layers"][0]["saturation"], 1.4)
            self.assertEqual(actual["layers"][0]["value"], 0.75)
            self.assertEqual(
                actual["layers"][0]["keyframes"]["opacity"],
                expected["layers"][0]["keyframes"]["opacity"],
            )
            self.assertEqual(
                actual["layers"][0]["clips"][0]["source_start_time"],
                1.25,
            )
            self.assertEqual(actual["timeline"], expected["timeline"])

    def test_round_trip_bundles_generated_scene_images(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            cache_path = os.path.join(temporary_directory, "cache")
            os.makedirs(cache_path)
            image_path = os.path.join(cache_path, "foreground.png")
            with open(image_path, "wb") as image_file:
                image_file.write(b"generated scene image")
            project_path = os.path.join(temporary_directory, "edit.monday")

            save_project_file(
                project_path,
                _project_state(image_path),
                cache_path,
            )
            os.remove(image_path)
            actual = load_project_file(project_path, cache_path)

            restored_path = actual["layers"][0]["clips"][0]["file_path"]
            self.assertTrue(os.path.isfile(restored_path))
            self.assertNotEqual(restored_path, image_path)
            with open(restored_path, "rb") as restored_file:
                self.assertEqual(restored_file.read(), b"generated scene image")
            self.assertEqual(actual["assets"][0], restored_path)

    def test_missing_linked_media_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            media_path = os.path.join(temporary_directory, "clip.mp4")
            with open(media_path, "wb") as media_file:
                media_file.write(b"linked source")
            project_path = os.path.join(temporary_directory, "edit.monday")
            cache_path = os.path.join(temporary_directory, "cache")
            save_project_file(
                project_path,
                _project_state(media_path),
                cache_path,
            )
            os.remove(media_path)

            with self.assertRaisesRegex(FileNotFoundError, "clip.mp4"):
                load_project_file(project_path, cache_path)

    def test_round_trip_preserves_particle_clip_without_reference_image(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            media_path = os.path.join(temporary_directory, "clip.png")
            with open(media_path, "wb") as media_file:
                media_file.write(b"linked source")
            project_path = os.path.join(temporary_directory, "edit.monday")
            cache_path = os.path.join(temporary_directory, "cache")
            particle_clip = ParticleClip(
                start_time=1.5,
                duration=3.0,
                scattering=35.0,
                speed_variance=0.4,
                seed=42,
            )
            particle_clip.set_keyframe("opacity", 1.5, 0.4)
            particle_clip.set_keyframe("speed", 1.5, 180.0)
            particle_clip.set_keyframe("size_variation", 1.5, 0.3)
            particle_clip.set_keyframe("scattering", 1.5, 45.0)
            particle_clip.set_keyframe("speed_variance", 1.5, 0.6)
            expected = _project_state(media_path)
            expected["layers"][0]["clips"] = [particle_clip.to_dict()]

            save_project_file(project_path, expected, cache_path)
            actual = load_project_file(project_path, cache_path)
            restored_clip = actual["layers"][0]["clips"][0]

            self.assertEqual(restored_clip["type"], "particles")
            self.assertEqual(restored_clip["file_path"], "")
            self.assertEqual(restored_clip["seed"], 42)
            self.assertEqual(restored_clip["scattering"], 35.0)
            self.assertEqual(restored_clip["speed_variance"], 0.4)
            for property_name in (
                "speed",
                "size_variation",
                "scattering",
                "speed_variance",
            ):
                self.assertEqual(
                    restored_clip["keyframes"][property_name],
                    particle_clip.keyframe_tracks[property_name].to_dict(),
                )
            self.assertEqual(
                restored_clip["keyframes"]["opacity"],
                particle_clip.keyframe_tracks["opacity"].to_dict(),
            )

    def test_legacy_particle_project_defaults_scattering_and_speed_variance(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            media_path = os.path.join(temporary_directory, "clip.png")
            with open(media_path, "wb") as media_file:
                media_file.write(b"linked source")
            project_path = os.path.join(temporary_directory, "edit.monday")
            cache_path = os.path.join(temporary_directory, "cache")
            particle_state = ParticleClip(seed=42).to_dict()
            particle_state.pop("scattering")
            particle_state.pop("speed_variance")
            project_state = _project_state(media_path)
            project_state["layers"][0]["clips"] = [particle_state]

            save_project_file(project_path, project_state, cache_path)
            actual = load_project_file(project_path, cache_path)
            restored_clip = ParticleClip.from_dict(
                actual["layers"][0]["clips"][0]
            )

        self.assertEqual(restored_clip.scattering, 0.0)
        self.assertEqual(restored_clip.speed_variance, 0.0)


if __name__ == "__main__":
    unittest.main()
