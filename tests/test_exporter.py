import io
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import exporter
from layer import Layer
from media_clip import MediaClip
from particle_clip import ParticleClip


class FakeInput:
    def __init__(self, output_path):
        self.output_path = output_path
        self.data = bytearray()

    def write(self, data):
        self.data.extend(data)
        return len(data)

    def close(self):
        with open(self.output_path, "wb") as output:
            output.write(b"test export")


class FakeFFmpegProcess:
    def __init__(self, command, **_kwargs):
        self.command = command
        self.stdin = FakeInput(command[-1])
        self.stderr = io.BytesIO()
        self.returncode = None

    def wait(self):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = -1


class ExporterTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)

    def _image_layer(self):
        image_path = os.path.join(self.temp_directory.name, "source.png")
        Image.new("RGB", (4, 4), (255, 0, 0)).save(image_path)
        layer = Layer("Image")
        layer.add_clip(MediaClip(image_path, duration=1))
        return layer

    def test_render_frame_composites_layer_effects_at_project_time(self):
        layer = self._image_layer()
        layer.opacity = 0.5
        layer.set_keyframe("x", 0, 0)
        layer.set_keyframe("x", 1, 2)

        frame = exporter._render_frame(
            [layer],
            0.5,
            (4, 4),
            {},
            {},
            {},
            {},
        )

        self.assertEqual(frame.shape, (4, 4, 3))
        self.assertTrue(np.allclose(frame[2, 2], (0, 0, 128), atol=1))

    def test_render_frame_composites_particles_over_layer_media(self):
        image_path = os.path.join(self.temp_directory.name, "particle.png")
        Image.new("RGBA", (1, 1), (0, 0, 255, 255)).save(image_path)
        layer = self._image_layer()
        layer.clips[0].duration = 1.0
        layer.add_clip(
            ParticleClip(
                image_path,
                duration=1.0,
                x=0.0,
                y=0.0,
                scale=1.0,
                angle=0.0,
                opacity=1.0,
                speed=0.0,
                gravity=0.0,
                size_variation=0.0,
                seed=1,
            )
        )

        frame = exporter._render_frame(
            [layer],
            0.5,
            (8, 8),
            {},
            {},
            {},
            {},
        )

        self.assertTrue(np.any(frame[:, :, 0] > 0))
        self.assertTrue(np.any(frame[:, :, 2] > 0))

    def test_layer_hsv_effect_is_applied_to_particle_emitters(self):
        image_path = os.path.join(self.temp_directory.name, "particle.png")
        Image.new("RGBA", (1, 1), (0, 0, 255, 255)).save(image_path)
        layer = Layer("Effects")
        layer.hue_shift = 120.0
        layer.add_clip(
            ParticleClip(
                image_path,
                duration=1.0,
                x=0.0,
                y=0.0,
                angle=0.0,
                opacity=1.0,
                speed=0.0,
                gravity=0.0,
                size_variation=0.0,
                seed=1,
            )
        )

        frame = exporter._render_frame(
            [layer],
            0.5,
            (8, 8),
            {},
            {},
            {},
            {},
        )

        self.assertTrue(np.any(frame[:, :, 2] > 0))
        self.assertFalse(np.any(frame[:, :, 0] > 0))

    def test_export_writes_frames_and_reports_progress(self):
        layer = self._image_layer()
        destination = os.path.join(self.temp_directory.name, "output.mp4")
        progress = []
        processes = []

        def make_process(command, **kwargs):
            process = FakeFFmpegProcess(command, **kwargs)
            processes.append(process)
            return process

        with patch.object(exporter.imageio_ffmpeg, "get_ffmpeg_exe", return_value="ffmpeg"):
            with patch.object(
                exporter.subprocess,
                "Popen",
                side_effect=make_process,
            ):
                frame_count = exporter.export_video(
                    [layer],
                    (4, 4),
                    destination,
                    fps=2,
                    on_progress=lambda complete, total: progress.append(
                        (complete, total)
                    ),
                )

        self.assertEqual(frame_count, 2)
        self.assertEqual(len(processes[0].stdin.data), 4 * 4 * 3 * 2)
        self.assertEqual(progress, [(1, 2), (2, 2)])
        self.assertIn("libx264", processes[0].command)
        self.assertIn("high", processes[0].command)
        self.assertTrue(os.path.isfile(destination))

    def test_quality_and_bitrate_settings_build_encoder_options(self):
        with patch.object(exporter.imageio_ffmpeg, "get_ffmpeg_exe", return_value="ffmpeg"):
            quality_command = exporter._build_video_command(
                "output.mp4",
                (1920, 1080),
                30,
                "H.264 (MP4)",
                "libx264",
                "high",
                "quality",
                75,
                8000,
            )
            bitrate_command = exporter._build_video_command(
                "output.mp4",
                (1920, 1080),
                30,
                "H.264 (MP4)",
                "libx264",
                "high",
                "bitrate",
                75,
                5000,
            )

        self.assertEqual(quality_command[quality_command.index("-crf") + 1], "13")
        self.assertEqual(
            bitrate_command[bitrate_command.index("-b:v") + 1],
            "5000k",
        )

    def test_export_frame_writes_composited_png_at_playhead(self):
        layer = self._image_layer()
        destination = os.path.join(self.temp_directory.name, "frame.png")

        exporter.export_frame_image(
            [layer],
            0.5,
            (4, 4),
            destination,
            "PNG",
        )

        with Image.open(destination) as frame:
            self.assertEqual(frame.size, (4, 4))
            self.assertEqual(frame.getpixel((2, 2)), (255, 0, 0))

    def test_cancelled_export_does_not_leave_partial_output(self):
        layer = self._image_layer()
        destination = os.path.join(self.temp_directory.name, "cancelled.mp4")
        cancel_event = threading.Event()
        cancel_event.set()

        with patch.object(exporter.imageio_ffmpeg, "get_ffmpeg_exe", return_value="ffmpeg"):
            with patch.object(
                exporter.subprocess,
                "Popen",
                side_effect=FakeFFmpegProcess,
            ):
                with self.assertRaises(exporter.ExportCancelled):
                    exporter.export_video(
                        [layer],
                        (4, 4),
                        destination,
                        fps=2,
                        cancel_event=cancel_event,
                    )

        self.assertFalse(os.path.exists(destination))
        self.assertEqual(os.listdir(self.temp_directory.name), ["source.png"])


if __name__ == "__main__":
    unittest.main()
