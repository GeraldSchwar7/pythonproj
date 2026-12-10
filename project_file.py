import copy
import json
import math
import os
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from keyframes import KeyframeTrack
from particle_clip import PARTICLE_ADDED_DEFAULTS, PARTICLE_PROPERTIES


PROJECT_FORMAT = "project-monday"
PROJECT_VERSION = 1
MANIFEST_NAME = "project.json"


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _validate_state(state):
    if not isinstance(state, dict):
        raise ValueError("Project state must be an object.")

    assets = state.get("assets")
    layers = state.get("layers")
    timeline = state.get("timeline")
    if not isinstance(assets, list) or not isinstance(layers, list):
        raise ValueError("Project assets and layers must be lists.")
    if not isinstance(timeline, dict):
        raise ValueError("Project timeline settings are missing.")

    for path in assets:
        if not isinstance(path, str) or not path:
            raise ValueError("Project contains an invalid media-library path.")

    for layer in layers:
        if not isinstance(layer, dict) or not isinstance(layer.get("name"), str):
            raise ValueError("Project contains an invalid layer.")
        if not isinstance(layer.get("visible"), bool):
            raise ValueError("Project contains an invalid layer visibility value.")
        for key in ("x", "y", "scale", "opacity"):
            if not _is_number(layer.get(key)):
                raise ValueError("Project layer has an invalid {} value.".format(key))
        hue_shift = layer.get("hue_shift", 0.0)
        saturation = layer.get("saturation", 1.0)
        value = layer.get("value", 1.0)
        if not _is_number(hue_shift) or not -180 <= hue_shift <= 180:
            raise ValueError("Project layer has an invalid hue adjustment.")
        if not _is_number(saturation) or not 0 <= saturation <= 2:
            raise ValueError("Project layer has an invalid saturation adjustment.")
        if not _is_number(value) or not 0 <= value <= 2:
            raise ValueError("Project layer has an invalid value adjustment.")

        keyframe_tracks = layer.get("keyframes", {})
        if not isinstance(keyframe_tracks, dict):
            raise ValueError("Project layer keyframe tracks must be an object.")
        for property_name, track_data in keyframe_tracks.items():
            if not isinstance(property_name, str) or not property_name:
                raise ValueError("Project contains an invalid keyframe property.")
            KeyframeTrack.from_dict(track_data)

        clips = layer.get("clips")
        if not isinstance(clips, list):
            raise ValueError("Project layer clips must be a list.")
        for clip in clips:
            if not isinstance(clip, dict):
                raise ValueError("Project contains an invalid clip.")
            clip_type = clip.get("type", "media")
            if clip_type not in ("media", "particles"):
                raise ValueError("Project contains an unsupported clip type.")
            file_path = clip.get("file_path")
            if not isinstance(file_path, str) or (
                clip_type != "particles" and not file_path
            ):
                raise ValueError("Project clip has an invalid media path.")
            for key in ("start_time", "duration", "source_start_time"):
                if not _is_number(clip.get(key)) or clip[key] < 0:
                    raise ValueError(
                        "Project clip has an invalid {} value.".format(key)
                    )
            if clip["duration"] < 0.05:
                raise ValueError("Project clip duration must be at least 0.05.")
            if clip_type == "particles":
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
                for property_name in PARTICLE_PROPERTIES:
                    value = clip.get(
                        property_name,
                        PARTICLE_ADDED_DEFAULTS.get(property_name),
                    )
                    if not _is_number(value):
                        raise ValueError(
                            "Project particle clip has an invalid {} value.".format(
                                property_name
                            )
                        )
                    if property_name in ranges:
                        minimum, maximum = ranges[property_name]
                        if not minimum <= value <= maximum:
                            raise ValueError(
                                "Project particle clip has an invalid {} value.".format(
                                    property_name
                                )
                            )
                particle_keyframes = clip.get("keyframes", {})
                if not isinstance(particle_keyframes, dict):
                    raise ValueError(
                        "Project particle keyframe tracks must be an object."
                    )
                for property_name, track_data in particle_keyframes.items():
                    if property_name not in PARTICLE_PROPERTIES:
                        raise ValueError(
                            "Project contains an invalid particle property."
                        )
                    KeyframeTrack.from_dict(track_data)
                seed = clip.get("seed")
                if (
                    not isinstance(seed, int)
                    or isinstance(seed, bool)
                    or seed < 0
                ):
                    raise ValueError("Project particle clip has an invalid seed.")

    for key in ("duration", "current_time", "pixels_per_second"):
        if not _is_number(timeline.get(key)):
            raise ValueError(
                "Project timeline has an invalid {} value.".format(key)
            )
    if timeline["duration"] <= 0 or timeline["pixels_per_second"] <= 0:
        raise ValueError("Project timeline dimensions must be positive.")
    if not 0 <= timeline["current_time"] <= timeline["duration"]:
        raise ValueError(
            "Project playhead time must be within the timeline duration."
        )

    resolution = timeline.get("viewport_resolution")
    if (
        not isinstance(resolution, (list, tuple))
        or len(resolution) != 2
        or any(
            not isinstance(value, int)
            or isinstance(value, bool)
            or value <= 0
            for value in resolution
        )
    ):
        raise ValueError("Project viewport resolution is invalid.")


def save_project_file(project_path, state, bundled_media_root):
    _validate_state(state)
    project_path = os.path.abspath(os.fspath(project_path))
    project_directory = os.path.dirname(project_path)
    media_root = Path(bundled_media_root).resolve()
    project_copy = copy.deepcopy(state)
    archive_media = {}
    references = {}
    project_file_key = os.path.normcase(
        os.fspath(Path(project_path).resolve())
    )

    def create_reference(media_path):
        absolute_path = Path(media_path).resolve()
        if not absolute_path.is_file():
            raise FileNotFoundError(
                "Project media file does not exist: {}".format(media_path)
            )

        absolute_string = os.fspath(absolute_path)
        key = os.path.normcase(absolute_string)
        if key == project_file_key:
            raise ValueError("A project file cannot also be used as source media.")
        if key in references:
            return references[key]

        try:
            absolute_path.relative_to(media_root)
        except ValueError:
            try:
                stored_path = os.path.relpath(absolute_string, project_directory)
            except ValueError:
                stored_path = absolute_string
            reference = {"storage": "linked", "path": stored_path}
        else:
            member_name = "media/{}{}".format(
                len(archive_media) + 1,
                absolute_path.suffix.lower(),
            )
            archive_media[member_name] = absolute_path
            reference = {"storage": "bundled", "member": member_name}

        references[key] = reference
        return reference

    project_copy["assets"] = [
        create_reference(path) for path in project_copy["assets"]
    ]
    for layer in project_copy["layers"]:
        for clip in layer["clips"]:
            if clip["file_path"]:
                clip["file_path"] = create_reference(clip["file_path"])

    manifest = {
        "format": PROJECT_FORMAT,
        "version": PROJECT_VERSION,
        "state": project_copy,
    }

    os.makedirs(project_directory, exist_ok=True)
    file_descriptor, temporary_path = tempfile.mkstemp(
        prefix=".project-monday-",
        suffix=".tmp",
        dir=project_directory,
    )
    os.close(file_descriptor)
    try:
        with zipfile.ZipFile(
            temporary_path,
            "w",
            compression=zipfile.ZIP_DEFLATED,
        ) as project_archive:
            project_archive.writestr(
                MANIFEST_NAME,
                json.dumps(manifest, indent=2, ensure_ascii=False),
            )
            for member_name, media_path in archive_media.items():
                project_archive.write(media_path, arcname=member_name)
        os.replace(temporary_path, project_path)
    finally:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)


def _validate_media_reference(reference):
    if not isinstance(reference, dict):
        raise ValueError("Project contains an invalid media reference.")
    storage = reference.get("storage")
    if storage == "linked":
        if not isinstance(reference.get("path"), str) or not reference["path"]:
            raise ValueError("Project contains an invalid linked-media path.")
        return
    if storage == "bundled":
        member = reference.get("member")
        if not isinstance(member, str):
            raise ValueError("Project contains an invalid bundled-media path.")
        member_path = PurePosixPath(member)
        if (
            len(member_path.parts) != 2
            or member_path.parts[0] != "media"
            or member_path.name in ("", ".", "..")
        ):
            raise ValueError("Project contains an unsafe bundled-media path.")
        return
    raise ValueError("Project contains an unsupported media storage type.")


def load_project_file(project_path, bundled_media_root):
    project_path = os.path.abspath(os.fspath(project_path))
    project_directory = os.path.dirname(project_path)
    linked_paths = {}
    bundled_payloads = {}
    missing_paths = []

    try:
        project_archive = zipfile.ZipFile(project_path, "r")
    except zipfile.BadZipFile as error:
        raise ValueError("This is not a valid Project Monday file.") from error

    with project_archive:
        try:
            manifest = json.loads(project_archive.read(MANIFEST_NAME).decode("utf-8"))
        except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Project manifest is missing or invalid.") from error

        if not isinstance(manifest, dict):
            raise ValueError("Project manifest must be an object.")
        if manifest.get("format") != PROJECT_FORMAT:
            raise ValueError("This file is not a Project Monday project.")
        if manifest.get("version") != PROJECT_VERSION:
            raise ValueError(
                "Unsupported project version: {}".format(manifest.get("version"))
            )

        state = manifest.get("state")
        if not isinstance(state, dict):
            raise ValueError("Project state is missing.")
        assets = state.get("assets")
        layers = state.get("layers")
        if not isinstance(assets, list) or not isinstance(layers, list):
            raise ValueError("Project assets and layers must be lists.")

        def resolve_reference(reference):
            _validate_media_reference(reference)
            if reference["storage"] == "linked":
                stored_path = reference["path"]
                media_path = (
                    stored_path
                    if os.path.isabs(stored_path)
                    else os.path.join(project_directory, stored_path)
                )
                media_path = os.path.normpath(media_path)
                if not os.path.isfile(media_path):
                    missing_paths.append(media_path)
                linked_paths[stored_path] = media_path
                return {"storage": "linked", "path": stored_path}

            member_name = reference["member"]
            if member_name not in project_archive.namelist():
                raise ValueError(
                    "Bundled project media is missing: {}".format(member_name)
                )
            if member_name not in bundled_payloads:
                bundled_payloads[member_name] = project_archive.read(member_name)
            return {"storage": "bundled", "member": member_name}

        state = copy.deepcopy(state)
        state["assets"] = [
            resolve_reference(reference) for reference in state["assets"]
        ]
        for layer in state["layers"]:
            if not isinstance(layer, dict) or not isinstance(layer.get("clips"), list):
                raise ValueError("Project contains an invalid layer.")
            for clip in layer["clips"]:
                if not isinstance(clip, dict):
                    raise ValueError("Project contains an invalid clip.")
                if clip.get("file_path"):
                    clip["file_path"] = resolve_reference(clip["file_path"])

    if missing_paths:
        unique_missing = sorted(set(missing_paths))
        raise FileNotFoundError(
            "Project media could not be found:\n{}".format(
                "\n".join(unique_missing)
            )
        )

    if bundled_payloads:
        media_root = os.fspath(bundled_media_root)
        os.makedirs(media_root, exist_ok=True)
        restore_directory = tempfile.mkdtemp(
            prefix="project-",
            dir=media_root,
        )
        restored_paths = {}
        for member_name, payload in bundled_payloads.items():
            file_name = PurePosixPath(member_name).name
            restored_path = os.path.join(restore_directory, file_name)
            with open(restored_path, "wb") as restored_file:
                restored_file.write(payload)
            restored_paths[member_name] = restored_path
    else:
        restored_paths = {}

    def restore_reference(reference):
        if reference["storage"] == "linked":
            reference["path"] = linked_paths[reference["path"]]
            return reference["path"]
        return restored_paths[reference["member"]]

    state["assets"] = [
        restore_reference(reference) for reference in state["assets"]
    ]
    for layer in state["layers"]:
        for clip in layer["clips"]:
            if clip.get("file_path"):
                clip["file_path"] = restore_reference(clip["file_path"])

    _validate_state(state)
    return state
