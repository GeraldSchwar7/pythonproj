import math
import random

from PIL import Image


EMISSION_RATE = 18.0
PARTICLE_LIFETIME = 2.5
MAX_REFERENCE_SIZE = 512
MAX_PARTICLE_SIZE = 1024
FALLBACK_SOURCE_SIZE = (64, 64)


def get_particle_image(file_path, image_cache):
    if not file_path:
        return None
    image = image_cache.get(file_path)
    if image is not None:
        if hasattr(image_cache, "move_to_end"):
            image_cache.move_to_end(file_path)
        return image
    with Image.open(file_path) as source:
        image = source.convert("RGBA")
    image.thumbnail(
        (MAX_REFERENCE_SIZE, MAX_REFERENCE_SIZE),
        Image.Resampling.LANCZOS,
    )
    image_cache[file_path] = image
    if hasattr(image_cache, "move_to_end"):
        while len(image_cache) > 8:
            image_cache.popitem(last=False)
    return image


def particle_source_geometry(
    clip,
    project_time,
    resolution,
    preview_scale,
    image_cache,
):
    image = get_particle_image(clip.file_path, image_cache)
    source_width, source_height = (
        image.size if image is not None else FALLBACK_SOURCE_SIZE
    )
    scale = clip.evaluate_property("scale", project_time, 1.0)
    center_x = resolution[0] / 2 + (
        clip.evaluate_property("x", project_time, 0.0) * preview_scale
    )
    center_y = resolution[1] / 2 + (
        clip.evaluate_property("y", project_time, 0.0) * preview_scale
    )
    width = max(
        8.0,
        min(MAX_PARTICLE_SIZE, source_width * scale) * preview_scale,
    )
    height = max(
        8.0,
        min(MAX_PARTICLE_SIZE, source_height * scale) * preview_scale,
    )
    angle = math.radians(
        clip.evaluate_property("angle", project_time, -90.0)
    )
    ray_length = max(48.0, min(120.0, max(width, height)))
    ray_end = (
        center_x + math.cos(angle) * ray_length,
        center_y + math.sin(angle) * ray_length,
    )
    return (
        (
            center_x - width / 2,
            center_y - height / 2,
            center_x + width / 2,
            center_y + height / 2,
        ),
        (center_x, center_y),
        ray_end,
    )


def render_particle_overlay(
    clip,
    project_time,
    resolution,
    preview_scale=1.0,
    image_cache=None,
    canvas=None,
):
    if not clip.contains_time(project_time):
        return None
    image_cache = image_cache if image_cache is not None else {}
    source = get_particle_image(clip.file_path, image_cache)
    if source is None:
        return None

    width, height = resolution
    owns_canvas = canvas is None
    if owns_canvas:
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    elapsed = clip.local_time(project_time)
    last_particle = int(elapsed * EMISSION_RATE)
    first_particle = max(
        0,
        int((elapsed - PARTICLE_LIFETIME) * EMISSION_RATE) + 1,
    )
    opacity = clip.evaluate_property("opacity", project_time, 0.9)
    sprite_cache = {}

    # A fixed emission rate and lifetime cap per-frame work while keeping seeks deterministic.
    for particle_index in range(first_particle, last_particle + 1):
        birth_time = particle_index / EMISSION_RATE
        age = elapsed - birth_time
        if age < 0 or age >= PARTICLE_LIFETIME:
            continue

        birth_project_time = (
            clip.start_time
            - clip.source_start_time
            + birth_time
        )
        emitter_x = width / 2 + (
            clip.evaluate_property("x", birth_project_time, 0.0)
            * preview_scale
        )
        emitter_y = height / 2 + (
            clip.evaluate_property("y", birth_project_time, 0.0)
            * preview_scale
        )
        base_scale = clip.evaluate_property(
            "scale",
            birth_project_time,
            1.0,
        )
        emitter_width = min(
            source.width * base_scale,
            MAX_PARTICLE_SIZE,
        )
        emitter_height = min(
            source.height * base_scale,
            MAX_PARTICLE_SIZE,
        )
        angle = math.radians(
            clip.evaluate_property(
                "angle",
                birth_project_time,
                -90.0,
            )
        )
        speed = clip.evaluate_property(
            "speed",
            birth_project_time,
            160.0,
        )
        gravity = clip.evaluate_property(
            "gravity",
            birth_project_time,
            80.0,
        )
        size_variation = clip.evaluate_property(
            "size_variation",
            birth_project_time,
            0.25,
        )
        scattering = math.radians(
            clip.evaluate_property(
                "scattering",
                birth_project_time,
                0.0,
            )
        )
        speed_variance = clip.evaluate_property(
            "speed_variance",
            birth_project_time,
            0.0,
        )
        particle_random = random.Random(
            (clip.seed << 32) ^ particle_index
        )
        spawn_x = particle_random.uniform(-emitter_width / 2, emitter_width / 2)
        spawn_y = particle_random.uniform(-emitter_height / 2, emitter_height / 2)
        size_factor = particle_random.uniform(
            max(0.05, 1.0 - size_variation),
            1.0 + size_variation,
        )
        angle_offset = (
            particle_random.uniform(-scattering, scattering)
            if scattering
            else 0.0
        )
        speed_factor = (
            particle_random.uniform(
                max(0.0, 1.0 - speed_variance),
                1.0 + speed_variance,
            )
            if speed_variance
            else 1.0
        )
        particle_angle = angle + angle_offset
        particle_speed = speed * speed_factor
        particle_x = (
            emitter_x + (
                spawn_x + math.cos(particle_angle) * particle_speed * age
            ) * preview_scale
        )
        particle_y = (
            emitter_y
            + (
                spawn_y
                + math.sin(particle_angle) * particle_speed * age
                + 0.5 * gravity * age * age
            )
            * preview_scale
        )
        particle_scale = base_scale * preview_scale * size_factor
        particle_width = max(
            1,
            min(MAX_PARTICLE_SIZE, round(source.width * particle_scale)),
        )
        particle_height = max(
            1,
            min(MAX_PARTICLE_SIZE, round(source.height * particle_scale)),
        )
        fade_in = min(1.0, age / 0.08)
        fade_out = min(1.0, (PARTICLE_LIFETIME - age) / 0.35)
        alpha = max(0, min(255, round(255 * opacity * fade_in * fade_out)))
        cache_key = (particle_width, particle_height, alpha)
        sprite = sprite_cache.get(cache_key)
        if sprite is None:
            sprite = source.resize(
                (particle_width, particle_height),
                Image.Resampling.LANCZOS,
            )
            if alpha < 255:
                sprite.putalpha(
                    sprite.getchannel("A").point(
                        lambda value: value * alpha // 255
                    )
                )
            sprite_cache[cache_key] = sprite

        _alpha_composite_clipped(
            canvas,
            sprite,
            round(particle_x - particle_width / 2),
            round(particle_y - particle_height / 2),
        )
    return canvas


def _alpha_composite_clipped(canvas, image, left, top):
    right = left + image.width
    bottom = top + image.height
    clipped_left = max(0, left)
    clipped_top = max(0, top)
    clipped_right = min(canvas.width, right)
    clipped_bottom = min(canvas.height, bottom)
    if clipped_left >= clipped_right or clipped_top >= clipped_bottom:
        return
    source = image.crop(
        (
            clipped_left - left,
            clipped_top - top,
            clipped_right - left,
            clipped_bottom - top,
        )
    )
    canvas.alpha_composite(source, (clipped_left, clipped_top))
