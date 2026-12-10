import tkinter as tk
from collections import OrderedDict

from tkinter import ttk

import cv2
import numpy as np

from PIL import (
    Image,
    ImageTk
)

from settings import (
    PANEL,
    PANEL_LIGHT,
    PANEL_HOVER,
    BORDER,
    TEXT,
    TEXT_DIM,
    ACCENT,
    ACCENT_SOFT,
    CANVAS_BG,
    FONT,
    flat_button
)
from particle_rendering import (
    particle_source_geometry,
    render_particle_overlay,
)


# ============================================================
# DISPLAY PANEL
# ============================================================

def apply_hsv_adjustment(image, hue_shift=0.0, saturation=1.0, value=1.0):
    if hue_shift == 0 and saturation == 1 and value == 1:
        return image

    alpha = image.getchannel("A") if "A" in image.getbands() else None
    rgb = np.asarray(image.convert("RGB"))
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    if hue_shift:
        hue = hsv[:, :, 0].astype(np.int16)
        hue = (hue + int(round(hue_shift / 2.0))) % 180
        hsv[:, :, 0] = hue.astype(np.uint8)
    if saturation != 1:
        hsv[:, :, 1] = np.clip(
            np.rint(hsv[:, :, 1].astype(np.float32) * saturation),
            0,
            255,
        ).astype(np.uint8)
    if value != 1:
        hsv[:, :, 2] = np.clip(
            np.rint(hsv[:, :, 2].astype(np.float32) * value),
            0,
            255,
        ).astype(np.uint8)

    adjusted = Image.fromarray(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB))
    if alpha is not None:
        adjusted.putalpha(alpha)
    return adjusted


_LAYER_PROPERTY_DEFAULTS = {
    "visible": True,
    "x": 0,
    "y": 0,
    "scale": 1.0,
    "opacity": 1.0,
    "hue_shift": 0.0,
    "saturation": 1.0,
    "value": 1.0,
}


class DisplayPanel(tk.Frame):

    def __init__(
        self,
        parent,
        viewport_resolution=(1920, 1080),
    ):

        super().__init__(
            parent,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1
        )

        self.viewport_resolution = viewport_resolution

        # ==================================================
        # VIEWPORT RENDER SCHEDULING
        # ==================================================

        self.pending_viewport_time = 0.0

        self.viewport_render_job = None

        # About 30 FPS.
        self.viewport_frame_delay = 33

        self._video_captures = {}
        self._video_decoder_frames = {}
        self._video_frame_cache = {}
        self._still_image_cache = OrderedDict()
        self._still_photo_cache = OrderedDict()
        self._particle_image_cache = OrderedDict()
        self.transform_handler = None
        self.selected_particle_clip = None

        # ==================================================
        # CAMERA WINDOW
        # ==================================================

        self.camera_window = None

        self.camera_window_display = None

        self.camera_display = None

        # ==================================================
        # BUILD UI
        # ==================================================

        self._create_header()

        self._create_tabs()

    # ======================================================
    # HEADER
    # ======================================================

    def _create_header(self):

        title_bar = tk.Frame(
            self,
            bg=PANEL
        )

        title_bar.pack(
            fill="x",
            padx=13,
            pady=(10, 7)
        )

        tk.Label(
            title_bar,
            text="PREVIEW",
            bg=PANEL,
            fg=TEXT,
            font=(
                FONT,
                10,
                "bold"
            )
        ).pack(
            side="left"
        )

        tk.Label(
            title_bar,
            text="SOURCE  /  COMPOSITION",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 7, "bold")
        ).pack(side="left", padx=10)

        self.viewport_resolution_label = tk.Label(
            title_bar,
            text="{} x {}".format(*self.viewport_resolution),
            bg=PANEL_LIGHT,
            fg=TEXT_DIM,
            font=(FONT, 7, "bold"),
            padx=7,
            pady=3,
        )
        self.viewport_resolution_label.pack(side="right", padx=(0, 7))

        tk.Label(
            title_bar,
            text="MONITOR",
            bg=ACCENT_SOFT,
            fg=ACCENT,
            font=(FONT, 7, "bold"),
            padx=7,
            pady=3
        ).pack(side="right")

    # ======================================================
    # TABS
    # ======================================================

    def _create_tabs(self):

        self.notebook = (
            ttk.Notebook(
                self
            )
        )

        self.notebook.pack(
            fill="both",
            expand=True,
            padx=5,
            pady=(0, 5)
        )

        self.camera_tab = tk.Frame(
            self.notebook,
            bg=PANEL
        )

        self.viewport_tab = tk.Frame(
            self.notebook,
            bg=PANEL
        )

        self.notebook.add(
            self.camera_tab,
            text="Camera View"
        )

        self.notebook.add(
            self.viewport_tab,
            text="Viewport"
        )

        self._create_camera_tab()

        self._create_viewport_tab()

    # ======================================================
    # CAMERA TAB
    # ======================================================

    def _create_camera_tab(self):

        controls = tk.Frame(
            self.camera_tab,
            bg=PANEL
        )

        controls.pack(
            fill="x",
            padx=5,
            pady=5
        )

        self.pop_out_button = flat_button(
            controls, "↗  Pop Out", self.pop_out_camera
        )

        self.pop_out_button.pack(
            side="right"
        )

        self.camera_container = (
            tk.Frame(
                self.camera_tab,
                bg=CANVAS_BG
            )
        )

        self.camera_container.pack(
            fill="both",
            expand=True,
            padx=5,
            pady=(0, 5)
        )

        self.camera_display = (
            tk.Label(
                self.camera_container,
                bg=CANVAS_BG
            )
        )

        self.camera_display.pack(
            fill="both",
            expand=True
        )

    # ======================================================
    # VIEWPORT TAB
    # ======================================================

    def _create_viewport_tab(self):

        self.viewport_container = tk.Frame(
            self.viewport_tab,
            bg=CANVAS_BG,
        )

        self.viewport_container.pack(
            fill="both",
            expand=True,
            padx=5,
            pady=5,
        )

        self.viewport_canvas = (
            tk.Canvas(
                self.viewport_container,
                bg=CANVAS_BG,
                highlightthickness=0
            )
        )

        self.viewport_container.bind(
            "<Configure>",
            lambda event:
                self.render_viewport()
        )

        self.viewport_layers = []

        # Keep rendered Tkinter images alive.
        self.viewport_photos = []

        # Current project time.
        self.viewport_time = 0.0

    # ======================================================
    # VIEWPORT LAYERS
    # ======================================================

    def set_viewport_layers(
        self,
        layers
    ):

        self.viewport_layers = (
            layers
        )

        self.render_viewport()

    def set_transform_handler(self, handler):
        self.transform_handler = handler

    def contains_hand_drag_target_at_screen(self, screen_x, screen_y):
        if self.transform_handler is None:
            return False

        canvas = self.viewport_canvas
        local_x = float(screen_x) - canvas.winfo_rootx()
        local_y = float(screen_y) - canvas.winfo_rooty()
        if not (
            0 <= local_x < canvas.winfo_width()
            and 0 <= local_y < canvas.winfo_height()
        ):
            return False
        return self.transform_handler.contains_drag_target(local_x, local_y)

    def set_selected_particle_clip(self, clip, render=True):
        self.selected_particle_clip = clip
        if render:
            self.render_viewport()

    # ======================================================
    # VIEWPORT TIME
    # ======================================================

    def set_viewport_time(
        self,
        project_time
    ):
        self.pending_viewport_time = max(
            0.0,
            float(project_time)
        )

        if (self.viewport_render_job is not None):
            return

        self.viewport_render_job = (
            self.after(
                self.viewport_frame_delay,
                self._render_pending_viewport
            )
        )

    def _render_pending_viewport(self):

        # Allow another render to be scheduled.
        self.viewport_render_job = None

        # Render the newest requested time.
        self.viewport_time = self.pending_viewport_time

        self.render_viewport()

    # ======================================================
    # GET VIDEO FRAME
    # ======================================================

    def _get_video_frame(
        self,
        clip,
        viewport_width,
        viewport_height,
        layer_scale,
        layer_opacity,
        hue_shift,
        saturation,
        value,
    ):

        capture = (
            self._video_captures.get(
                clip.file_path
            )
        )

        opened_capture = (
            capture is not None
            and capture.isOpened()
        )

        if (
            not opened_capture
        ):

            capture = (
                cv2.VideoCapture(
                    clip.file_path
                )
            )

            self._video_captures[
                clip.file_path
            ] = capture

            self._video_decoder_frames.pop(
                clip.file_path,
                None
            )
            self._video_frame_cache.pop(
                clip.file_path,
                None
            )

        if not capture.isOpened():
            capture.release()
            self._video_captures.pop(
                clip.file_path,
                None
            )

            return None

        # Determine position inside this clip.
        local_time = clip.local_time(
            self.viewport_time
        )

        # Prevent seeking beyond the source.
        local_time = min(
            local_time,

            max(
                0.0,
                clip.source_duration
                - 0.001
            )
        )

        fps = clip.fps if clip.fps > 0 else 30.0
        frame_index = int(local_time * fps)

        if clip.frame_count > 0:
            frame_index = min(
                frame_index,
                clip.frame_count - 1
            )

        cache_key = (
            frame_index,
            viewport_width,
            viewport_height,
            layer_scale,
            layer_opacity,
            hue_shift,
            saturation,
            value,
        )
        cached_frame = self._video_frame_cache.get(
            clip.file_path
        )
        if cached_frame is not None and cached_frame[0] == cache_key:
            return cached_frame[1]

        last_frame_index = self._video_decoder_frames.get(
            clip.file_path
        )

        sequential = (
            last_frame_index is not None
            and 0 < frame_index - last_frame_index <= 2
        )

        if not sequential:
            seek_succeeded = capture.set(
                cv2.CAP_PROP_POS_FRAMES,
                frame_index
            )

            if not seek_succeeded:
                self._video_decoder_frames.pop(
                    clip.file_path,
                    None
                )
                return None

            last_frame_index = frame_index - 1

        while last_frame_index < frame_index:
            success, frame = capture.read()

            if not success or frame is None:
                self._video_decoder_frames.pop(
                    clip.file_path,
                    None
                )
                self._video_frame_cache.pop(
                    clip.file_path,
                    None
                )
                return None

            last_frame_index += 1

        self._video_decoder_frames[clip.file_path] = frame_index

        frame_height, frame_width = frame.shape[:2]
        fit_scale = min(
            viewport_width / frame_width,
            viewport_height / frame_height
        ) * layer_scale
        new_size = (
            max(1, int(frame_width * fit_scale)),
            max(1, int(frame_height * fit_scale))
        )
        if new_size != (frame_width, frame_height):
            interpolation = (
                cv2.INTER_AREA
                if new_size[0] < frame_width
                or new_size[1] < frame_height
                else cv2.INTER_LINEAR
            )
            frame = cv2.resize(
                frame,
                new_size,
                interpolation=interpolation
            )

        # Resize the decoded BGR frame before color conversion to avoid
        # allocating and resampling a full-resolution RGBA image each frame.
        frame = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )
        image = apply_hsv_adjustment(
            Image.fromarray(frame),
            hue_shift,
            saturation,
            value,
        )
        if layer_opacity < 1.0:
            image.putalpha(
                int(255 * layer_opacity)
            )

        self._video_frame_cache[clip.file_path] = (
            cache_key,
            image
        )

        return image

    def destroy(self):
        if self.viewport_render_job is not None:
            try:
                self.after_cancel(self.viewport_render_job)
            except tk.TclError:
                pass
            self.viewport_render_job = None

        for capture in self._video_captures.values():
            capture.release()

        self._video_captures.clear()
        self._video_decoder_frames.clear()
        self._video_frame_cache.clear()
        self._still_image_cache.clear()
        self._still_photo_cache.clear()
        self.viewport_photos.clear()

        if self.camera_window is not None:
            try:
                if self.camera_window.winfo_exists():
                    self.camera_window.destroy()
            except tk.TclError:
                pass
            self.camera_window = None
            self.camera_window_display = None

        super().destroy()

    def _layer_property(self, layer, property_name):
        default = getattr(
            layer,
            property_name,
            _LAYER_PROPERTY_DEFAULTS[property_name],
        )
        evaluator = getattr(layer, "evaluate_property", None)
        if evaluator is None:
            return default
        return evaluator(property_name, self.viewport_time, default)

    def _get_still_photo(
        self,
        clip,
        layer,
        viewport_width,
        viewport_height
    ):
        image = self._still_image_cache.get(clip.file_path)
        if image is None:
            try:
                with Image.open(clip.file_path) as source:
                    image = source.convert("RGBA")
            except (OSError, ValueError):
                return None

            self._still_image_cache[clip.file_path] = image
            while len(self._still_image_cache) > 8:
                self._still_image_cache.popitem(last=False)
        else:
            self._still_image_cache.move_to_end(clip.file_path)

        image_width, image_height = image.size
        scale = min(
            viewport_width / image_width,
            viewport_height / image_height
        ) * self._layer_property(layer, "scale")
        new_size = (
            max(1, int(image_width * scale)),
            max(1, int(image_height * scale))
        )
        hue_shift = self._layer_property(layer, "hue_shift")
        saturation = self._layer_property(layer, "saturation")
        value = self._layer_property(layer, "value")
        opacity = self._layer_property(layer, "opacity")
        cache_key = (
            clip.file_path,
            new_size,
            opacity,
            hue_shift,
            saturation,
            value,
        )

        photo = self._still_photo_cache.get(cache_key)
        if photo is not None:
            self._still_photo_cache.move_to_end(cache_key)
            return photo

        image = image.resize(new_size, Image.Resampling.LANCZOS)
        image = apply_hsv_adjustment(
            image,
            hue_shift,
            saturation,
            value,
        )
        if opacity < 1.0:
            alpha = image.getchannel("A").point(
                lambda value: int(value * opacity)
            )
            image.putalpha(alpha)

        photo = ImageTk.PhotoImage(image)
        self._still_photo_cache[cache_key] = photo
        while len(self._still_photo_cache) > 16:
            self._still_photo_cache.popitem(last=False)

        return photo

    # ======================================================
    # RENDER VIEWPORT
    # ======================================================

    def render_viewport(self):

        if not hasattr(
            self,
            "viewport_canvas"
        ):

            return

        container_width = self.viewport_container.winfo_width()
        container_height = self.viewport_container.winfo_height()

        if (
            container_width <= 1
            or container_height <= 1
        ):
            return

        resolution_width, resolution_height = self.viewport_resolution
        preview_scale = min(
            container_width / resolution_width,
            container_height / resolution_height,
        )
        width = max(1, int(resolution_width * preview_scale))
        height = max(1, int(resolution_height * preview_scale))
        self.viewport_canvas.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            width=width,
            height=height,
        )
        self.viewport_canvas.delete("all")
        self.viewport_photos.clear()

        # ==================================================
        # FIND ACTIVE MEDIA
        # ==================================================

        active_layers = []

        # Reverse so lower layers are
        # rendered before upper layers.

        for layer in reversed(
            self.viewport_layers
        ):

            if not self._layer_property(layer, "visible"):
                continue

            clip = (
                layer.get_clip_at_time(
                    self.viewport_time
                )
            )

            if clip is not None:

                active_layers.append(
                    (
                        layer,
                        clip
                    )
                )
            active_layers.extend(
                (layer, particle_clip)
                for particle_clip in layer.get_particle_clips_at_time(
                    self.viewport_time
                )
            )

        # ==================================================
        # NOTHING AT CURRENT TIME
        # ==================================================

        if not active_layers:

            self.viewport_canvas.create_text(
                width / 2,
                height / 2,

                text=(
                    "Move the timeline playhead "
                    "over a media clip\n"
                    "to show it in the viewport."
                ),

                fill=TEXT_DIM,

                font=(
                    "Segoe UI",
                    12
                ),

                justify="center"
            )

            self._draw_viewport_bounds(width, height)
            if getattr(self, "transform_handler", None) is not None:
                self.transform_handler.set_geometry(
                    preview_scale,
                    [],
                    self._selected_particle_geometry(
                        width,
                        height,
                        preview_scale,
                    ),
                )
            return

        # ==================================================
        # RENDER ACTIVE LAYERS
        # ==================================================

        layer_bounds = []
        particle_canvas = None
        particle_layer = None

        def flush_particle_canvas():
            nonlocal particle_canvas, particle_layer
            if particle_canvas is None:
                return
            bounds = particle_canvas.getchannel("A").getbbox()
            if bounds is not None:
                particle_image = apply_hsv_adjustment(
                    particle_canvas.crop(bounds),
                    self._layer_property(particle_layer, "hue_shift"),
                    self._layer_property(particle_layer, "saturation"),
                    self._layer_property(particle_layer, "value"),
                )
                layer_opacity = max(
                    0.0,
                    min(
                        1.0,
                        self._layer_property(particle_layer, "opacity"),
                    ),
                )
                if layer_opacity < 1.0:
                    alpha = particle_image.getchannel("A").point(
                        lambda value: int(value * layer_opacity)
                    )
                    particle_image.putalpha(alpha)
                particle_photo = ImageTk.PhotoImage(
                    particle_image
                )
                self.viewport_photos.append(particle_photo)
                self.viewport_canvas.create_image(
                    bounds[0],
                    bounds[1],
                    image=particle_photo,
                    anchor="nw",
                )
            particle_canvas = None
            particle_layer = None

        for (
            layer,
            clip
        ) in active_layers:

            try:
                if clip.media_type == "particles":
                    if not clip.file_path:
                        continue
                    if particle_layer is not layer:
                        flush_particle_canvas()
                        particle_layer = layer
                        particle_canvas = Image.new(
                            "RGBA",
                            (width, height),
                            (0, 0, 0, 0),
                        )
                    render_particle_overlay(
                        clip,
                        self.viewport_time,
                        (width, height),
                        preview_scale=preview_scale,
                        image_cache=self._particle_image_cache,
                        canvas=particle_canvas,
                    )
                    continue

                flush_particle_canvas()
                layer_scale = self._layer_property(layer, "scale")
                layer_opacity = self._layer_property(layer, "opacity")
                hue_shift = self._layer_property(layer, "hue_shift")
                saturation = self._layer_property(layer, "saturation")
                value = self._layer_property(layer, "value")

                # ------------------------------------------
                # VIDEO
                # ------------------------------------------

                if clip.media_type == "video":

                    image = (
                        self._get_video_frame(
                            clip,
                            width,
                            height,
                            layer_scale,
                            layer_opacity,
                            hue_shift,
                            saturation,
                            value,
                        )
                    )

                    if image is None:
                        continue

                    photo = ImageTk.PhotoImage(image)

                else:
                    photo = self._get_still_photo(
                        clip,
                        layer,
                        width,
                        height
                    )
                    if photo is None:
                        continue

                self.viewport_photos.append(
                    photo
                )

                # ------------------------------------------
                # POSITION
                # ------------------------------------------

                center_x = (
                    width / 2
                    + self._layer_property(layer, "x") * preview_scale
                )
                center_y = (
                    height / 2
                    + self._layer_property(layer, "y") * preview_scale
                )
                self.viewport_canvas.create_image(
                    center_x,
                    center_y,
                    image=photo,
                    anchor="center",
                )
                image_width = photo.width()
                image_height = photo.height()
                layer_bounds.append(
                    (
                        layer,
                        (
                            center_x - image_width / 2,
                            center_y - image_height / 2,
                            center_x + image_width / 2,
                            center_y + image_height / 2,
                        ),
                    )
                )

            except Exception as error:

                print(
                    "Could not render "
                    "viewport clip:",
                    error
                )

        flush_particle_canvas()

        self._draw_viewport_bounds(width, height)
        if getattr(self, "transform_handler", None) is not None:
            self.transform_handler.set_geometry(
                preview_scale,
                layer_bounds,
                self._selected_particle_geometry(
                    width,
                    height,
                    preview_scale,
                ),
            )

    def _selected_particle_geometry(self, width, height, preview_scale):
        clip = self.selected_particle_clip
        if clip is None:
            return []
        try:
            bounds, center, ray_end = particle_source_geometry(
                clip,
                self.viewport_time,
                (width, height),
                preview_scale,
                self._particle_image_cache,
            )
        except (OSError, ValueError):
            return []
        return [(clip, bounds, center, ray_end)]

    def _draw_viewport_bounds(self, width, height):
        self.viewport_canvas.create_rectangle(
            0,
            0,
            width - 1,
            height - 1,
            outline=BORDER,
            width=1,
        )

    # ======================================================
    # POP OUT CAMERA
    # ======================================================

    def pop_out_camera(self):

        if (
            self.camera_window
            is not None
            and
            self.camera_window.winfo_exists()
        ):

            self.camera_window.lift()

            self.camera_window.focus_force()

            return

        # Hide embedded camera.
        self.camera_container.pack_forget()

        self.pop_out_button.configure(
            state="disabled"
        )

        # ==================================================
        # WINDOW
        # ==================================================

        self.camera_window = (
            tk.Toplevel(
                self
            )
        )

        self.camera_window.title(
            "Project Monday - Camera View"
        )

        self.camera_window.geometry(
            "800x600"
        )

        self.camera_window.minsize(
            400,
            300
        )

        self.camera_window.configure(
            bg=PANEL
        )

        self.camera_window.protocol(
            "WM_DELETE_WINDOW",
            self.add_camera_back
        )

        # ==================================================
        # WINDOW CONTROLS
        # ==================================================

        controls = tk.Frame(
            self.camera_window,
            bg=PANEL
        )

        controls.pack(
            fill="x"
        )

        tk.Label(
            controls,
            text="Camera View",
            bg=PANEL,
            fg=TEXT,
            font=(
                "Segoe UI",
                11,
                "bold"
            )
        ).pack(
            side="left",
            padx=10,
            pady=7
        )

        tk.Button(
            controls,
            text="Add Back to Main Window",
            command=self.add_camera_back,
            bg=PANEL_LIGHT,
            fg=TEXT,
            activebackground=PANEL_HOVER,
            activeforeground=TEXT,
            relief="flat"
        ).pack(
            side="right",
            padx=10,
            pady=5
        )

        # ==================================================
        # CAMERA DISPLAY
        # ==================================================

        self.camera_window_display = (
            tk.Label(
                self.camera_window,
                bg="black"
            )
        )

        self.camera_window_display.pack(
            fill="both",
            expand=True,
            padx=5,
            pady=(0, 5)
        )

    # ======================================================
    # ADD CAMERA BACK
    # ======================================================

    def add_camera_back(self):

        if (
            self.camera_window
            is not None
        ):

            try:

                if (
                    self.camera_window
                    .winfo_exists()
                ):

                    self.camera_window.destroy()

            except tk.TclError:

                pass

        self.camera_window = None

        self.camera_window_display = None

        # Restore embedded camera.
        if (
            self.camera_container
            .winfo_manager()
            == ""
        ):

            self.camera_container.pack(
                fill="both",
                expand=True,
                padx=5,
                pady=(0, 5)
            )

        self.pop_out_button.configure(
            state="normal"
        )

    # ======================================================
    # LIVE CAMERA FRAME
    # ======================================================

    def display_frame(
        self,
        frame
    ):

        target = (
            self._get_camera_target()
        )

        if target is None:
            return

        frame = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        width = target.winfo_width()

        height = target.winfo_height()

        if (
            width <= 1
            or height <= 1
        ):

            return

        frame_height, frame_width = (
            frame.shape[:2]
        )

        # Preserve camera aspect ratio.
        scale = min(
            width
            / frame_width,

            height
            / frame_height
        )

        new_width = max(
            1,
            int(
                frame_width
                * scale
            )
        )

        new_height = max(
            1,
            int(
                frame_height
                * scale
            )
        )

        frame = cv2.resize(
            frame,
            (
                new_width,
                new_height
            )
        )

        image = Image.fromarray(
            frame
        )

        photo = ImageTk.PhotoImage(
            image=image
        )

        # Keep reference alive.
        target.image = photo

        target.configure(
            image=photo
        )

    # ======================================================
    # CAMERA TARGET
    # ======================================================

    def _get_camera_target(self):

        if (
            self.camera_window
            is not None
        ):

            try:

                if (
                    self.camera_window
                    .winfo_exists()
                ):

                    return (
                        self.camera_window_display
                    )

            except tk.TclError:

                self.camera_window = None

                self.camera_window_display = None

        return self.camera_display