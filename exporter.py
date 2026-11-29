import math
import os
import subprocess
import tempfile

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image

from display_panel import apply_hsv_adjustment
from particle_rendering import render_particle_overlay


class ExportCancelled(Exception):
    pass


VIDEO_CODECS = {
    "H.264 (MP4)": {
        "extension": ".mp4",
        "encoders": ("libx264", "h264_nvenc", "h264_qsv", "h264_amf"),
        "profiles": ("baseline", "main", "high"),
        "pixel_format": "yuv420p",
    },
    "HEVC (MP4)": {
        "extension": ".mp4",
        "encoders": ("libx265", "hevc_nvenc", "hevc_qsv", "hevc_amf"),
        "profiles": ("main", "main10"),
        "pixel_format": "yuv420p",
    },
    "VP9 (WebM)": {
        "extension": ".webm",
        "encoders": ("libvpx-vp9",),
        "profiles": ("0", "2"),
        "pixel_format": "yuv420p",
    },
    "MPEG-4 Part 2 (MP4)": {
        "extension": ".mp4",
        "encoders": ("mpeg4",),
        "profiles": ("simple", "main", "advanced_simple"),
        "pixel_format": "yuv420p",
    },
}


def available_video_encoders():
    executable = imageio_ffmpeg.get_ffmpeg_exe()
    result = subprocess.run(
        [executable, "-hide_banner", "-encoders"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        text=True,
    )
    if result.returncode:
        raise OSError("Could not list FFmpeg video encoders: " + result.stdout)

    return {
        fields[1]
        for line in result.stdout.splitlines()
        if (fields := line.split()) and len(fields) > 1 and fields[0].startswith("V")
    }


def _validate_resolution(resolution):
    width, height = resolution
    if width <= 0 or height <= 0:
        raise ValueError("Export resolution must be positive.")
    return width, height


def _new_frame_renderer():
    return {}, {}, {}, {}


def _layer_property(layer, property_name, project_time, default):
    evaluator = getattr(layer, "evaluate_property", None)
    if evaluator is None:
        return getattr(layer, property_name, default)
    return evaluator(property_name, project_time, default)


def _read_video_frame(
    clip,
    project_time,
    captures,
    decoder_frames,
    frame_cache,
):
    path = clip.file_path
    local_time = min(
        clip.local_time(project_time),
        max(0.0, clip.source_duration - 0.001),
    )
    fps = clip.fps if clip.fps > 0 else 30.0
    frame_index = int(local_time * fps)
    if clip.frame_count > 0:
        frame_index = min(frame_index, clip.frame_count - 1)

    cached = frame_cache.get(path)
    if cached is not None and cached[0] == frame_index:
        return cached[1]

    capture = captures.get(path)
    if capture is None:
        capture = cv2.VideoCapture(path)
        if not capture.isOpened():
            capture.release()
            raise OSError("Could not open video clip: {}".format(path))
        captures[path] = capture

    previous_index = decoder_frames.get(path)
    if previous_index != frame_index - 1:
        if not capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index):
            raise OSError("Could not seek video clip: {}".format(path))

    success, frame = capture.read()
    if not success or frame is None:
        raise OSError(
            "Could not read frame {} from video clip: {}".format(
                frame_index,
                path,
            )
        )

    decoder_frames[path] = frame_index
    frame_cache[path] = (frame_index, frame)
    return frame


def _render_frame(
    layers,
    project_time,
    resolution,
    captures,
    decoder_frames,
    video_frame_cache,
    image_cache,
    particle_image_cache=None,
):
    width, height = resolution
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 255))
    particle_image_cache = (
        image_cache if particle_image_cache is None else particle_image_cache
    )

    for layer in reversed(layers):
        if not _layer_property(layer, "visible", project_time, True):
            continue

        clip = layer.get_clip_at_time(project_time)
        if clip is not None:
            _composite_media_clip(
                canvas,
                layer,
                clip,
                project_time,
                resolution,
                captures,
                decoder_frames,
                video_frame_cache,
                image_cache,
            )

        particle_clips = layer.get_particle_clips_at_time(project_time)
        if particle_clips:
            particle_canvas = Image.new(
                "RGBA",
                (width, height),
                (0, 0, 0, 0),
            )
            for particle_clip in particle_clips:
                render_particle_overlay(
                    particle_clip,
                    project_time,
                    resolution,
                    image_cache=particle_image_cache,
                    canvas=particle_canvas,
                )
            bounds = particle_canvas.getchannel("A").getbbox()
            if bounds is not None:
                particle_image = apply_hsv_adjustment(
                    particle_canvas.crop(bounds),
                    _layer_property(layer, "hue_shift", project_time, 0.0),
                    _layer_property(layer, "saturation", project_time, 1.0),
                    _layer_property(layer, "value", project_time, 1.0),
                )
                layer_opacity = max(
                    0.0,
                    min(
                        1.0,
                        _layer_property(layer, "opacity", project_time, 1.0),
                    ),
                )
                if layer_opacity < 1.0:
                    alpha = particle_image.getchannel("A").point(
                        lambda value: int(value * layer_opacity)
                    )
                    particle_image.putalpha(alpha)
                canvas.alpha_composite(
                    particle_image,
                    (bounds[0], bounds[1]),
                )

    return cv2.cvtColor(np.asarray(canvas.convert("RGB")), cv2.COLOR_RGB2BGR)


def _composite_media_clip(
    canvas,
    layer,
    clip,
    project_time,
    resolution,
    captures,
    decoder_frames,
    video_frame_cache,
    image_cache,
):
    width, height = resolution
    if clip.media_type == "video":
        frame = _read_video_frame(
            clip,
            project_time,
            captures,
            decoder_frames,
            video_frame_cache,
        )
        frame_height, frame_width = frame.shape[:2]
        image = Image.fromarray(
            cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        ).convert("RGBA")
    else:
        image = image_cache.get(clip.file_path)
        if image is None:
            with Image.open(clip.file_path) as source:
                image = source.convert("RGBA")
            image_cache[clip.file_path] = image
        frame_width, frame_height = image.size

    scale = min(width / frame_width, height / frame_height)
    scale *= _layer_property(layer, "scale", project_time, 1.0)
    image_size = (
        max(1, int(frame_width * scale)),
        max(1, int(frame_height * scale)),
    )
    if image.size != image_size:
        image = image.resize(image_size, Image.Resampling.LANCZOS)

    image = apply_hsv_adjustment(
        image,
        _layer_property(layer, "hue_shift", project_time, 0.0),
        _layer_property(layer, "saturation", project_time, 1.0),
        _layer_property(layer, "value", project_time, 1.0),
    )
    opacity = max(
        0.0,
        min(
            1.0,
            _layer_property(layer, "opacity", project_time, 1.0),
        ),
    )
    if opacity < 1.0:
        alpha = image.getchannel("A").point(
            lambda channel: int(channel * opacity)
        )
        image.putalpha(alpha)

    center_x = width / 2 + _layer_property(
        layer,
        "x",
        project_time,
        0,
    )
    center_y = height / 2 + _layer_property(
        layer,
        "y",
        project_time,
        0,
    )
    destination = (
        round(center_x - image.width / 2),
        round(center_y - image.height / 2),
    )
    canvas.alpha_composite(image, dest=destination)


def export_video(
    layers,
    resolution,
    destination,
    fps=30,
    codec="H.264 (MP4)",
    encoder="libx264",
    profile="high",
    rate_control="quality",
    quality=75,
    bitrate_kbps=8000,
    on_progress=None,
    cancel_event=None,
):
    width, height = _validate_resolution(resolution)
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("Export frame rate must be positive and finite.")
    if not 1 <= quality <= 100:
        raise ValueError("Export quality must be between 1 and 100.")
    if rate_control not in ("quality", "bitrate"):
        raise ValueError("Rate control must be 'quality' or 'bitrate'.")
    if not 100 <= bitrate_kbps <= 50000:
        raise ValueError("Bitrate must be between 100 and 50000 kbps.")

    codec_options = VIDEO_CODECS.get(codec)
    if codec_options is None:
        raise ValueError("Unsupported export codec: {}".format(codec))
    if encoder not in codec_options["encoders"]:
        raise ValueError(
            "{} is not a supported encoder for {}.".format(encoder, codec)
        )
    if profile not in codec_options["profiles"]:
        raise ValueError(
            "{} is not a supported profile for {}.".format(profile, codec)
        )
    if width % 2 or height % 2:
        raise ValueError("Video export width and height must be even numbers.")

    extension = codec_options["extension"]
    destination = os.path.abspath(destination)
    if os.path.splitext(destination)[1].lower() != extension:
        raise ValueError("{} exports must use the {} extension.".format(codec, extension))

    duration = max(
        (clip.end_time for layer in layers for clip in layer.clips),
        default=0.0,
    )
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Add at least one clip before exporting.")

    frame_count = max(1, math.ceil(duration * fps))
    destination_directory = os.path.dirname(destination)
    file_descriptor, temporary_path = tempfile.mkstemp(
        prefix=".project-monday-",
        suffix=extension,
        dir=destination_directory,
    )
    os.close(file_descriptor)
    os.remove(temporary_path)

    captures, decoder_frames, video_frame_cache, image_cache = (
        _new_frame_renderer()
    )
    particle_image_cache = {}
    error_output = tempfile.TemporaryFile()
    process = None
    completed = False

    try:
        command = _build_video_command(
            temporary_path,
            (width, height),
            fps,
            codec,
            encoder,
            profile,
            rate_control,
            quality,
            bitrate_kbps,
        )
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=error_output,
        )

        progress_interval = max(1, int(fps / 2))
        for frame_index in range(frame_count):
            if cancel_event is not None and cancel_event.is_set():
                raise ExportCancelled()

            frame = _render_frame(
                layers,
                frame_index / fps,
                (width, height),
                captures,
                decoder_frames,
                video_frame_cache,
                image_cache,
                particle_image_cache,
            )
            try:
                process.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError) as error:
                raise OSError(_ffmpeg_error(error_output, error)) from error

            frames_written = frame_index + 1
            if on_progress is not None and (
                frames_written % progress_interval == 0
                or frames_written == frame_count
            ):
                on_progress(frames_written, frame_count)

        process.stdin.close()
        return_code = process.wait()
        if return_code:
            raise OSError(_ffmpeg_error(error_output))
        if cancel_event is not None and cancel_event.is_set():
            raise ExportCancelled()

        os.replace(temporary_path, destination)
        completed = True
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait()
        error_output.close()
        for capture in captures.values():
            capture.release()
        if not completed and os.path.exists(temporary_path):
            os.remove(temporary_path)

    return frame_count


def _build_video_command(
    destination,
    resolution,
    fps,
    codec,
    encoder,
    profile,
    rate_control,
    quality,
    bitrate_kbps,
):
    codec_options = VIDEO_CODECS[codec]
    width, height = resolution
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-video_size",
        "{}x{}".format(width, height),
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        encoder,
        "-profile:v",
        profile,
        "-pix_fmt",
        (
            "yuv420p10le"
            if profile == "main10" or profile == "2"
            else codec_options["pixel_format"]
        ),
    ]

    if rate_control == "quality":
        if encoder in ("libx264", "libx265", "libvpx-vp9"):
            maximum_crf = 63 if encoder == "libvpx-vp9" else 51
            crf = round((100 - quality) * maximum_crf / 99)
            command.extend(["-crf", str(crf)])
            if encoder == "libvpx-vp9":
                command.extend(["-b:v", "0"])
        elif encoder.endswith("_nvenc"):
            command.extend(
                ["-rc", "vbr", "-cq", str(round((100 - quality) * 51 / 99))]
            )
        elif encoder.endswith("_qsv"):
            command.extend(
                [
                    "-global_quality",
                    str(round((100 - quality) * 51 / 99)),
                ]
            )
        elif encoder.endswith("_amf"):
            quantizer = round((100 - quality) * 51 / 99)
            command.extend(
                [
                    "-rc",
                    "cqp",
                    "-qp_i",
                    str(quantizer),
                    "-qp_p",
                    str(quantizer),
                    "-qp_b",
                    str(quantizer),
                ]
            )
        else:
            command.extend(["-q:v", str(max(1, round(31 * (101 - quality) / 100)))])
    else:
        if encoder.endswith("_nvenc"):
            command.extend(["-rc", "cbr"])
        elif encoder.endswith("_amf"):
            command.extend(["-rc", "cbr"])
        command.extend(
            [
                "-b:v",
                "{}k".format(bitrate_kbps),
                "-minrate",
                "{}k".format(bitrate_kbps),
                "-maxrate",
                "{}k".format(bitrate_kbps),
                "-bufsize",
                "{}k".format(bitrate_kbps * 2),
            ]
        )

    if codec_options["extension"] == ".webm":
        command.extend(["-f", "webm"])
    else:
        command.extend(["-movflags", "+faststart", "-f", "mp4"])
    command.append(destination)
    return command


def _ffmpeg_error(error_output, fallback=None):
    error_output.seek(0)
    detail = error_output.read().decode("utf-8", errors="replace").strip()
    if detail:
        return "FFmpeg video encoding failed: " + detail
    if fallback is not None:
        return "FFmpeg video encoding failed: {}".format(fallback)
    return "FFmpeg video encoding failed."


def export_frame_image(layers, project_time, resolution, destination, image_format):
    width, height = _validate_resolution(resolution)
    if not math.isfinite(project_time) or project_time < 0:
        raise ValueError("Frame time must be finite and non-negative.")
    image_format = image_format.upper()
    if image_format not in ("PNG", "JPEG"):
        raise ValueError("Still-frame format must be PNG or JPEG.")

    destination = os.path.abspath(destination)
    expected_extension = ".png" if image_format == "PNG" else ".jpg"
    if os.path.splitext(destination)[1].lower() not in (
        (expected_extension,) if image_format == "PNG" else (".jpg", ".jpeg")
    ):
        raise ValueError(
            "{} still frames must use a {} extension.".format(
                image_format,
                expected_extension,
            )
        )

    captures, decoder_frames, video_frame_cache, image_cache = _new_frame_renderer()
    particle_image_cache = {}
    file_descriptor, temporary_path = tempfile.mkstemp(
        prefix=".project-monday-frame-",
        suffix=expected_extension,
        dir=os.path.dirname(destination),
    )
    os.close(file_descriptor)
    completed = False
    try:
        frame = _render_frame(
            layers,
            project_time,
            (width, height),
            captures,
            decoder_frames,
            video_frame_cache,
            image_cache,
            particle_image_cache,
        )
        image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        image.save(temporary_path, format=image_format)
        os.replace(temporary_path, destination)
        completed = True
    finally:
        for capture in captures.values():
            capture.release()
        if not completed and os.path.exists(temporary_path):
            os.remove(temporary_path)
