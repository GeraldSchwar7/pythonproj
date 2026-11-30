import copy
import time
import tkinter as tk
from settings import (PANEL, PANEL_LIGHT, PANEL_DEEP, CANVAS_BG, BORDER, TEXT, TEXT_DIM,
                      TEXT_MUTED, ACCENT, ACCENT_SOFT, PLAYHEAD, TRACK_A, TRACK_B, VIDEO_CLIP,
                      IMAGE_CLIP, PARTICLE_CLIP, FONT, flat_button)
from media_clip import MediaClip
from particle_clip import ParticleClip
from layer import Layer
from keyframes import KeyframeTrack


LAYER_KEYFRAME_COLORS = {
    "hue_shift": "#ff6b9d",
    "saturation": "#ffd166",
    "value": "#56cfe1",
}
PARTICLE_KEYFRAME_COLORS = {
    "opacity": "#f8f9fa",
    "speed": "#ff9f1c",
    "gravity": "#9b5de5",
    "size_variation": "#00bbf9",
    "scattering": "#f15bb5",
    "speed_variance": "#00f5d4",
    "angle": "#fee440",
    "x": "#90be6d",
    "y": "#f94144",
    "scale": "#577590",
}


class TimelinePanel(tk.Frame):
    HISTORY_LIMIT = 100
    TRACK_HEIGHT = 64
    RULER_HEIGHT = 32
    TRACK_HEADER_HEIGHT = 26
    CLIP_TOP_PADDING = 28
    LAYER_NAME_X = 42
    LAYER_NAME_WIDTH = 150

    def __init__(self, parent, on_clip_added=None, on_time_changed=None,
                 on_timeline_changed=None, on_layer_selected=None,
                 on_status=None, on_hand_control_toggle=None,
                 on_calibrate=None, on_clip_selected=None,
                 on_particle_clip_edit=None,
                 on_layer_effects_edit=None):
        super().__init__(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)

        self.layers = [
            Layer("Background"),
            Layer("Midground"),
            Layer("Foreground"),
        ]
        self.selected_layer = self.layers[0]
        self.selected_clip = None
        self.selected_clip_layer = None

        # Active editor tool.
        self.current_tool = "Select"
        self.on_clip_added = on_clip_added
        self.on_time_changed = on_time_changed
        self.on_timeline_changed = on_timeline_changed
        self.on_layer_selected = on_layer_selected
        self.on_status = on_status
        self.on_hand_control_toggle = on_hand_control_toggle
        self.on_calibrate = on_calibrate
        self.on_clip_selected = on_clip_selected
        self.on_particle_clip_edit = on_particle_clip_edit
        self.on_layer_effects_edit = on_layer_effects_edit
        self.clipboard_clip = None
        self.last_mouse_timeline_position = None

        self._undo_stack = []
        self._redo_stack = []

        self.current_time = 0.0
        self.timeline_duration = 60.0
        self.pixels_per_second = 70.0
        self.is_playing = False
        self.playback_job = None
        self.playback_interval_ms = 33
        self._last_playback_tick = None

        self.dragged_clip = None
        self.dragged_clip_layer = None
        self.drag_offset_time = 0.0
        self.drag_original_start_time = None
        self.drag_original_layer = None
        self.drag_layer_keyframe_snapshots = None
        self.drag_clip_keyframe_snapshot = None
        self.is_dragging_clip = False
        self.is_dragging_playhead = False
        self.resizing_clip = None
        self.resize_edge = None
        self.resize_fixed_time = 0.0
        self.resize_original_start = 0.0
        self.resize_original_source_start = 0.0
        self.is_dragging_layer = False
        self.dragged_layer = None
        self.layer_order_changed = False

        # How close the mouse needs to be to the playhead
        # to grab it.
        self.playhead_grab_width = 8
        self.clip_resize_grab_width = 6

        header = tk.Frame(self, bg=PANEL)
        header.pack(fill="x", padx=12, pady=(9, 6))

        tk.Label(
            header,
            text="TIMELINE",
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 10, "bold")
        ).pack(side="left", padx=(0, 10))

        self.time_label = tk.Label(
            header,
            text="00:00.00",
            bg=PANEL_DEEP,
            fg=ACCENT,
            font=("Consolas", 11, "bold"),
            padx=10,
            pady=5,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        self.time_label.pack(side="left", padx=(0, 10))

        self.undo_button = flat_button(
            header,
            "Undo",
            self.undo
        )
        self.undo_button.pack(side="left", padx=(4, 2))
        self.play_button = flat_button(
            header,
            "Play",
            self.toggle_playback,
            accent=True
        )
        self.play_button.pack(side="left", padx=3)

        self.redo_button = flat_button(
            header,
            "Redo",
            self.redo
        )
        self.redo_button.pack(side="left", padx=3)

        self.hand_control_button = flat_button(
            header,
            "Pause Hand",
            self._toggle_hand_control
        )
        self.hand_control_button.pack(side="left", padx=(10, 3))
        flat_button(
            header,
            "Calibrate",
            self._open_hand_control_settings
        ).pack(side="left", padx=2)
        flat_button(
            header,
            "+",
            self.zoom_in,
            width=2
        ).pack(side="right", padx=(3, 0))
        flat_button(
            header,
            "−",
            self.zoom_out,
            width=2
        ).pack(side="right", padx=3)

        layer_toolbar = tk.Frame(self, bg=PANEL)
        layer_toolbar.pack(fill="x", padx=12, pady=(0, 7))

        tk.Label(
            layer_toolbar,
            text="TRACKS",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8, "bold")
        ).pack(side="left", padx=(2, 8))

        flat_button(layer_toolbar, "Add Layer", self.create_layer).pack(side="left", padx=2)
        flat_button(layer_toolbar, "Delete Layer", self.delete_selected_layer).pack(side="left", padx=2)

        body = tk.Frame(self, bg=PANEL)
        body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            body,
            bg=CANVAS_BG,
            highlightthickness=0
        )
        from tkinter import ttk
        self.h_scroll = ttk.Scrollbar(body, orient="horizontal", command=self.canvas.xview)
        self.v_scroll = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=self.h_scroll.set, yscrollcommand=self.v_scroll.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.v_scroll.grid(row=0, column=1, sticky="ns")
        self.h_scroll.grid(row=1, column=0, sticky="ew")

        self.canvas.bind("<Configure>", lambda event: self.redraw())
        self.canvas.bind("<ButtonPress-1>", self._mouse_pressed)
        self.canvas.bind("<B1-Motion>", self._mouse_dragged)
        self.canvas.bind("<ButtonRelease-1>", self._mouse_released)
        self.canvas.bind("<Motion>", self._mouse_moved)
        self.canvas.bind("<Double-Button-1>", self._handle_double_click)
        self.canvas.bind("<Shift-MouseWheel>", self._horizontal_wheel)
        self.canvas.bind("<MouseWheel>", self._vertical_wheel)
        self.canvas.bind("<Button-4>", self._vertical_wheel)
        self.canvas.bind("<Button-5>", self._vertical_wheel)

        self._history_state = self._capture_timeline_state()
        self._update_history_buttons()

    def set_layers(self, layers):
        self.layers = layers
        if self.selected_layer not in self.layers:
            self.selected_layer = self.layers[0] if self.layers else None
        self.redraw()

    def set_tool(self, tool_name):
        self.current_tool = tool_name

    def set_hand_control_paused(self, paused):
        self.hand_control_button.configure(
            text="Resume Hand" if paused else "Pause Hand"
        )

    def _toggle_hand_control(self):
        if self.on_hand_control_toggle is not None:
            self.on_hand_control_toggle()

    def _open_hand_control_settings(self):
        if self.on_calibrate is not None:
            self.on_calibrate()

    def select_layer(self, layer):
        if layer is None:
            if self.selected_layer is None:
                return
            self.selected_layer = None
            self.redraw()
            if self.on_layer_selected is not None:
                self.on_layer_selected(None)
            return

        if layer not in self.layers or layer is self.selected_layer:
            return

        self.selected_layer = layer
        self.redraw()
        if self.on_layer_selected is not None:
            self.on_layer_selected(layer)

    def create_layer(self):
        layer = Layer(f"Layer {len(self.layers) + 1}")
        self.layers.insert(0, layer)
        self.select_layer(layer)
        self._notify_timeline_changed()
        return layer

    def delete_selected_layer(self):
        if self.selected_layer is not None:
            self.delete_layer(self.selected_layer)

    def delete_layer(self, layer):
        if layer not in self.layers:
            return

        index = self.layers.index(layer)
        self.layers.remove(layer)
        if self.selected_clip_layer is layer:
            self.selected_clip = None
            self.selected_clip_layer = None
        if self.selected_layer is layer:
            self.selected_layer = (
                self.layers[min(index, len(self.layers) - 1)]
                if self.layers
                else None
            )
            if self.on_layer_selected is not None:
                self.on_layer_selected(self.selected_layer)

        self.redraw()
        self._notify_timeline_changed()

    def rename_selected_layer(self):
        layer = self.selected_layer
        if layer is None:
            return

        layer_index = self.layers.index(layer)
        row_y = self.RULER_HEIGHT + layer_index * self.TRACK_HEIGHT
        rename_entry = tk.Entry(
            self.canvas,
            bg=PANEL_LIGHT,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat"
        )
        rename_entry.insert(0, layer.name)
        window_id = self.canvas.create_window(
            self.LAYER_NAME_X + 4,
            row_y + 4,
            window=rename_entry,
            anchor="nw",
            width=self.LAYER_NAME_WIDTH - 8,
            height=self.TRACK_HEADER_HEIGHT - 6
        )
        rename_entry.focus_set()
        rename_entry.select_range(0, tk.END)
        rename_finished = False

        def finish_rename(event=None):
            nonlocal rename_finished
            if rename_finished:
                return

            rename_finished = True
            new_name = rename_entry.get().strip()
            if new_name:
                layer.name = new_name

            rename_entry.destroy()
            self.canvas.delete(window_id)
            self.redraw()
            if new_name:
                self._notify_timeline_changed()

        def cancel_rename(event=None):
            nonlocal rename_finished
            if rename_finished:
                return

            rename_finished = True
            rename_entry.destroy()
            self.canvas.delete(window_id)

        rename_entry.bind("<Return>", finish_rename)
        rename_entry.bind("<FocusOut>", finish_rename)
        rename_entry.bind("<Escape>", cancel_rename)

    def _rename_layer_from_canvas(self, event):
        timeline_x = self.canvas.canvasx(event.x)
        timeline_y = self.canvas.canvasy(event.y)
        layer_index = self._layer_name_index_at(
            timeline_x,
            timeline_y
        )
        if layer_index is None:
            return

        self.select_layer(self.layers[layer_index])
        self.rename_selected_layer()

    def _notify_timeline_changed(self):
        state = self._capture_timeline_state()
        if state != self._history_state:
            self._undo_stack.append(self._history_state)
            if len(self._undo_stack) > self.HISTORY_LIMIT:
                del self._undo_stack[0]
            self._redo_stack.clear()
            self._history_state = state
            self._update_history_buttons()

        if self.on_timeline_changed is not None:
            self.on_timeline_changed()

    def _capture_timeline_state(self):
        return (
            self.timeline_duration,
            tuple(
                (
                    layer,
                    layer.name,
                    layer.visible,
                    layer.x,
                    layer.y,
                    layer.scale,
                    layer.opacity,
                    layer.hue_shift,
                    layer.saturation,
                    layer.value,
                    tuple(
                        (name, track.to_dict())
                        for name, track in sorted(
                            getattr(layer, "keyframe_tracks", {}).items()
                        )
                    ),
                    tuple(
                        (
                            clip,
                            clip.start_time,
                            clip.duration,
                            clip.source_start_time,
                            (
                                clip.history_state()
                                if clip.media_type == "particles"
                                else None
                            ),
                        )
                        for clip in layer.clips
                    )
                )
                for layer in self.layers
            )
        )

    def _restore_timeline_state(self, state):
        self.timeline_duration, layer_states = state
        self.layers = []
        for (
            layer,
            name,
            visible,
            x,
            y,
            scale,
            opacity,
            hue_shift,
            saturation,
            value,
            keyframe_states,
            clip_states
        ) in layer_states:
            layer.name = name
            layer.visible = visible
            layer.x = x
            layer.y = y
            layer.scale = scale
            layer.opacity = opacity
            layer.hue_shift = hue_shift
            layer.saturation = saturation
            layer.value = value
            layer.keyframe_tracks = {
                name: KeyframeTrack.from_dict(track_data)
                for name, track_data in keyframe_states
            }
            layer.clips = []
            for (
                clip,
                start_time,
                duration,
                source_start_time,
                particle_state,
            ) in clip_states:
                clip.start_time = start_time
                clip.duration = duration
                clip.source_start_time = source_start_time
                if particle_state is not None:
                    clip.restore_history_state(particle_state)
                layer.clips.append(clip)
            self.layers.append(layer)

        if self.selected_layer not in self.layers:
            self.selected_layer = self.layers[0] if self.layers else None
        if self.selected_clip is not None:
            self.selected_clip_layer = next(
                (
                    layer for layer in self.layers
                    if self.selected_clip in layer.clips
                ),
                None
            )
            if self.selected_clip_layer is None:
                self.selected_clip = None

        self.redraw()
        if self.on_timeline_changed is not None:
            self.on_timeline_changed()

    def _update_history_buttons(self):
        self.undo_button.configure(
            state=tk.NORMAL if self._undo_stack else tk.DISABLED
        )
        self.redo_button.configure(
            state=tk.NORMAL if self._redo_stack else tk.DISABLED
        )

    def undo(self):
        if not self._undo_stack:
            return False

        self._redo_stack.append(self._capture_timeline_state())
        state = self._undo_stack.pop()
        self._history_state = state
        self._restore_timeline_state(state)
        self._update_history_buttons()
        return True

    def redo(self):
        if not self._redo_stack:
            return False

        self._undo_stack.append(self._capture_timeline_state())
        if len(self._undo_stack) > self.HISTORY_LIMIT:
            del self._undo_stack[0]
        state = self._redo_stack.pop()
        self._history_state = state
        self._restore_timeline_state(state)
        self._update_history_buttons()
        return True

    def _layer_index_at_y(self, timeline_y):
        if timeline_y < self.RULER_HEIGHT:
            return None

        layer_index = int(
            (timeline_y - self.RULER_HEIGHT) // self.TRACK_HEIGHT
        )
        return layer_index if 0 <= layer_index < len(self.layers) else None

    def _layer_name_index_at(self, timeline_x, timeline_y):
        layer_index = self._layer_index_at_y(timeline_y)
        if layer_index is None:
            return None

        name_box_items = self.canvas.find_withtag(
            f"layer-name-box-{layer_index}"
        )
        if not name_box_items:
            return None

        bounds = self.canvas.bbox(name_box_items[0])
        if bounds is None:
            return None

        x0, y0, x1, y1 = bounds
        if x0 <= timeline_x <= x1 and y0 <= timeline_y <= y1:
            return layer_index
        return None

    def _toggle_layer_visibility_at(self, timeline_x, timeline_y):
        layer_index = self._layer_index_at_y(timeline_y)
        if layer_index is None:
            return False

        row_y = self.RULER_HEIGHT + layer_index * self.TRACK_HEIGHT
        if not (24 <= timeline_x <= 38 and row_y + 2 <= timeline_y <= row_y + 15):
            return False

        layer = self.layers[layer_index]
        self.toggle_layer_visibility(layer)
        return True

    def drop_asset_at_screen(self, file_path, x_root, y_root):
        local_x = x_root - self.canvas.winfo_rootx()
        local_y = y_root - self.canvas.winfo_rooty()

        if not (0 <= local_x < self.canvas.winfo_width() and
                0 <= local_y < self.canvas.winfo_height()):
            return False

        timeline_x = self.canvas.canvasx(local_x)
        timeline_y = self.canvas.canvasy(local_y)

        if timeline_y < self.RULER_HEIGHT:
            return False

        layer_index = int((timeline_y - self.RULER_HEIGHT) // self.TRACK_HEIGHT)
        if not (0 <= layer_index < len(self.layers)):
            return False

        start_time = max(0.0, timeline_x / self.pixels_per_second)
        clip = MediaClip(file_path, start_time=start_time)
        layer = self.layers[layer_index]
        layer.add_clip(clip)
        self._select_clip(layer, clip)

        self.timeline_duration = max(self.timeline_duration, clip.end_time + 5.0)
        self.redraw()

        self._notify_timeline_changed()
        if self.on_clip_added is not None:
            self.on_clip_added(layer, clip)

        return True

    def delete_clip(self, clip):
        layer = next(
            (layer for layer in self.layers if clip in layer.clips),
            None
        )
        if layer is None:
            return

        layer.remove_clip(clip)
        if self.selected_clip is clip:
            self.selected_clip = None
            self.selected_clip_layer = None
            self._notify_clip_selected(None, None)
        self.redraw()
        self._notify_timeline_changed()

    @staticmethod
    def _clone_clip(clip):
        """Clone a clip without sharing mutable particle animation state."""
        if getattr(clip, "media_type", None) == "particles":
            return ParticleClip.from_dict(clip.to_dict())
        return copy.copy(clip)

    @staticmethod
    def _shift_particle_keyframes(clip, time_delta):
        """Shift every particle keyframe by a timeline delta."""
        if getattr(clip, "media_type", None) != "particles" or not time_delta:
            return
        shifted_tracks = {}
        for name, track in clip.keyframe_tracks.items():
            shifted = KeyframeTrack()
            for keyframe in track.keyframes:
                new_time = keyframe["time"] + time_delta
                if new_time < 0.0:
                    continue
                shifted.set_keyframe(
                    new_time,
                    keyframe["value"],
                    keyframe["interpolation"],
                )
            if shifted.keyframes:
                shifted_tracks[name] = shifted
        clip.keyframe_tracks = shifted_tracks

    @staticmethod
    def _partition_particle_keyframes(left_clip, right_clip, split_time):
        """Keep particle animation keys on the side of the split they belong to."""
        if getattr(left_clip, "media_type", None) != "particles":
            return
        source_tracks = {
            name: track.to_dict()
            for name, track in left_clip.keyframe_tracks.items()
        }
        left_clip.keyframe_tracks = {}
        right_clip.keyframe_tracks = {}
        for name, track_data in source_tracks.items():
            left_track = KeyframeTrack()
            right_track = KeyframeTrack()
            for keyframe in track_data.get("keyframes", []):
                target = left_track if keyframe["time"] < split_time else right_track
                target.set_keyframe(
                    keyframe["time"],
                    keyframe["value"],
                    keyframe["interpolation"],
                )
            if left_track.keyframes:
                left_clip.keyframe_tracks[name] = left_track
            if right_track.keyframes:
                right_clip.keyframe_tracks[name] = right_track

    def duplicate_clip(self, clip, start_time=None):
        if clip is None:
            return None

        layer = next(
            (layer for layer in self.layers if clip in layer.clips),
            None
        )
        if layer is None:
            return None

        duplicate = self._clone_clip(clip)
        original_start = float(clip.start_time)
        duplicate.start_time = max(
            0.0,
            clip.end_time if start_time is None else float(start_time)
        )
        self._shift_particle_keyframes(
            duplicate, duplicate.start_time - original_start
        )
        layer.add_clip(duplicate)
        self._select_clip(layer, duplicate)
        self.timeline_duration = max(
            self.timeline_duration,
            duplicate.end_time + 5.0
        )
        self.redraw()
        self._notify_timeline_changed()
        return duplicate

    def split_clip_at_playhead(self, clip=None):
        return self.split_clip_at_time(clip, self.current_time)

    def split_clip_at_time(self, clip, split_time):
        clip = clip or self.selected_clip
        if clip is None:
            return False

        layer = next(
            (layer for layer in self.layers if clip in layer.clips),
            None
        )
        if layer is None:
            return False

        split_time = float(split_time)
        left_duration = split_time - clip.start_time
        right_duration = clip.end_time - split_time
        if left_duration < 0.05 or right_duration < 0.05:
            return False

        original_end = clip.end_time
        source_start_time = getattr(clip, "source_start_time", 0.0)
        right_clip = self._clone_clip(clip)
        right_clip.start_time = split_time
        right_clip.duration = right_duration
        right_clip.source_start_time = (
            source_start_time + left_duration
        )
        clip.duration = left_duration
        self._partition_particle_keyframes(clip, right_clip, split_time)

        layer.clips.insert(layer.clips.index(clip) + 1, right_clip)
        self._select_clip(layer, right_clip)
        self.timeline_duration = max(
            self.timeline_duration,
            original_end
        )
        self.redraw()
        self._notify_timeline_changed()
        return right_clip

    def copy_clip_to_clipboard(self, clip):
        if clip is None or not any(
            clip in layer.clips for layer in self.layers
        ):
            return None

        self.clipboard_clip = self._clone_clip(clip)
        if self.on_status is not None:
            self.on_status(f"{clip.name} has been copied")
        return self.clipboard_clip

    def paste_clip_at_position(self, timeline_x, timeline_y):
        if self.clipboard_clip is None:
            if self.on_status is not None:
                self.on_status("Nothing has been copied yet")
            return None

        layer_index = self._layer_index_at_y(timeline_y)
        if layer_index is None:
            if self.on_status is not None:
                self.on_status("Click inside a timeline track to paste")
            return None

        pasted_clip = self._clone_clip(self.clipboard_clip)
        original_start = float(pasted_clip.start_time)
        pasted_clip.start_time = max(
            0.0,
            float(timeline_x) / self.pixels_per_second
        )
        self._shift_particle_keyframes(
            pasted_clip, pasted_clip.start_time - original_start
        )
        layer = self.layers[layer_index]
        layer.add_clip(pasted_clip)
        self._select_clip(layer, pasted_clip)
        self.timeline_duration = max(
            self.timeline_duration,
            pasted_clip.end_time + 5.0
        )
        self.redraw()
        self._notify_timeline_changed()
        if self.on_clip_added is not None:
            self.on_clip_added(layer, pasted_clip)
        if self.on_status is not None:
            self.on_status(f"{pasted_clip.name} pasted")
        return pasted_clip

    def _select_clip(self, layer, clip):
        if layer is not None:
            self.select_layer(layer)
        self.selected_clip = clip
        self.selected_clip_layer = layer
        self.redraw()
        self._notify_clip_selected(clip, layer)

    def _notify_clip_selected(self, clip, layer):
        callback = getattr(self, "on_clip_selected", None)
        if callback is not None:
            callback(clip, layer)

    def create_particle_clip(self, layer=None, start_time=None):
        layer = layer or self.selected_layer
        if layer not in self.layers:
            return None
        start_time = self.current_time if start_time is None else start_time
        clip = ParticleClip(start_time=start_time)
        layer.add_clip(clip)
        self.timeline_duration = max(
            self.timeline_duration,
            clip.end_time + 5.0,
        )
        self._select_clip(layer, clip)
        self._notify_timeline_changed()
        return clip

    def _handle_double_click(self, event):
        timeline_x = self.canvas.canvasx(event.x)
        timeline_y = self.canvas.canvasy(event.y)
        layer, clip = self._find_clip_at_position(timeline_x, timeline_y)
        if clip is not None:
            self._select_clip(layer, clip)
            if self.on_layer_effects_edit is not None:
                self.on_layer_effects_edit(clip, layer)
                return "break"

            # Fallback for integrations that do not provide the effects chooser.
            edit_callback = getattr(self, "on_particle_clip_edit", None)
            if clip.media_type == "particles" and edit_callback is not None:
                edit_callback(clip, layer)
                return "break"
        self._rename_layer_from_canvas(event)
        return None

    def _find_clip_at_position(self, timeline_x, timeline_y):
        if timeline_y < self.RULER_HEIGHT:
            return None, None

        layer_index = int((timeline_y - self.RULER_HEIGHT) // self.TRACK_HEIGHT)
        if not (0 <= layer_index < len(self.layers)):
            return None, None

        layer = self.layers[layer_index]
        clip_y0 = (
            self.RULER_HEIGHT
            + layer_index * self.TRACK_HEIGHT
            + self.CLIP_TOP_PADDING
        )
        clip_y1 = self.RULER_HEIGHT + (layer_index + 1) * self.TRACK_HEIGHT - 5

        if not (clip_y0 <= timeline_y <= clip_y1):
            return None, None

        for clip in reversed(layer.clips):
            x0 = clip.start_time * self.pixels_per_second
            x1 = clip.end_time * self.pixels_per_second
            if x0 <= timeline_x <= x1:
                return layer, clip

        return None, None

    def _find_clip_resize_edge(self, timeline_x, timeline_y):
        layer, clip = self._find_clip_at_position(timeline_x, timeline_y)
        if clip is None:
            return None, None, None

        left_x = clip.start_time * self.pixels_per_second
        right_x = clip.end_time * self.pixels_per_second
        left_distance = abs(timeline_x - left_x)
        right_distance = abs(timeline_x - right_x)
        grab_width = self.clip_resize_grab_width
        if clip.media_type == "image":
            grab_width += 3

        if min(left_distance, right_distance) > grab_width:
            return None, None, None

        edge = "left" if left_distance <= right_distance else "right"
        return layer, clip, edge

    def contains_hand_drag_target_at_screen(self, screen_x, screen_y):
        canvas_x = self.canvas.canvasx(
            screen_x - self.canvas.winfo_rootx()
        )
        canvas_y = self.canvas.canvasy(
            screen_y - self.canvas.winfo_rooty()
        )

        if self.current_tool == "Resize":
            _, clip, edge = self._find_clip_resize_edge(
                canvas_x,
                canvas_y,
            )
            return clip is not None and edge is not None

        if self.current_tool == "Move":
            _, clip = self._find_clip_at_position(canvas_x, canvas_y)
            return clip is not None

        return False

    def _layer_reorder_handle_at_position(self, timeline_x, timeline_y):
        if not (6 <= timeline_x <= 20) or timeline_y < self.RULER_HEIGHT:
            return None

        layer_index = int(
            (timeline_y - self.RULER_HEIGHT) // self.TRACK_HEIGHT
        )
        if not (0 <= layer_index < len(self.layers)):
            return None

        row_y = self.RULER_HEIGHT + layer_index * self.TRACK_HEIGHT
        if timeline_y > row_y + 15:
            return None

        return layer_index


    def _capture_clip_move_keyframes(self, layer, clip):
        """Snapshot keyframes before a clip drag so motion never compounds."""
        self.drag_original_start_time = float(clip.start_time)
        self.drag_original_layer = layer
        self.drag_layer_keyframe_snapshots = {
            item: {
                name: track.to_dict()
                for name, track in getattr(item, "keyframe_tracks", {}).items()
            }
            for item in self.layers
        }
        self.drag_clip_keyframe_snapshot = {
            name: track.to_dict()
            for name, track in getattr(clip, "keyframe_tracks", {}).items()
        }

    def _restore_drag_layer_keyframes(self):
        if self.drag_layer_keyframe_snapshots is None:
            return
        for layer, snapshot in self.drag_layer_keyframe_snapshots.items():
            layer.keyframe_tracks = {
                name: KeyframeTrack.from_dict(track_data)
                for name, track_data in snapshot.items()
            }

    def _minimum_clip_move_delta(self):
        """Return the earliest safe drag delta without collapsing keyframes at t=0."""
        clip = self.dragged_clip
        source_layer = self.drag_original_layer
        if clip is None or source_layer is None:
            return -float(self.drag_original_start_time or 0.0)

        times = []
        if clip.media_type == "particles":
            for track_data in (self.drag_clip_keyframe_snapshot or {}).values():
                times.extend(
                    keyframe["time"]
                    for keyframe in track_data.get("keyframes", [])
                )
        else:
            original_start = float(self.drag_original_start_time)
            original_end = original_start + clip.duration
            source_snapshot = (self.drag_layer_keyframe_snapshots or {}).get(
                source_layer, {}
            )
            for track_data in source_snapshot.values():
                times.extend(
                    keyframe["time"]
                    for keyframe in track_data.get("keyframes", [])
                    if original_start <= keyframe["time"] <= original_end
                )

        earliest = min(times) if times else float(self.drag_original_start_time)
        return -min(float(self.drag_original_start_time), earliest)

    @staticmethod
    def _track_has_collision(track, moving_keyframes, time_delta):
        if track is None:
            return False
        existing_times = {keyframe["time"] for keyframe in track.keyframes}
        return any(
            (keyframe["time"] + time_delta) in existing_times
            for keyframe in moving_keyframes
        )

    def _clip_move_has_destination_collision(self, target_layer, time_delta):
        clip = self.dragged_clip
        source_layer = self.drag_original_layer
        if (
            clip is None
            or source_layer is None
            or target_layer is source_layer
            or clip.media_type == "particles"
        ):
            return False
        original_start = float(self.drag_original_start_time)
        original_end = original_start + clip.duration
        source_snapshot = (self.drag_layer_keyframe_snapshots or {}).get(
            source_layer, {}
        )
        for name, track_data in source_snapshot.items():
            moving = [
                keyframe
                for keyframe in track_data.get("keyframes", [])
                if original_start <= keyframe["time"] <= original_end
            ]
            if moving and self._track_has_collision(
                target_layer.keyframe_tracks.get(name), moving, time_delta
            ):
                return True
        return False

    def _apply_clip_move_keyframes(self, target_layer, time_delta):
        """Move animation with the dragged clip using the drag-start snapshot."""
        clip = self.dragged_clip
        source_layer = self.drag_original_layer
        if clip is None or source_layer is None:
            return

        # Always rebuild from drag-start state so repeated motion events do not
        # accumulate timing error.
        self._restore_drag_layer_keyframes()

        if clip.media_type == "particles":
            clip.keyframe_tracks = {}
            for name, track_data in (self.drag_clip_keyframe_snapshot or {}).items():
                shifted = KeyframeTrack()
                for keyframe in track_data.get("keyframes", []):
                    shifted.set_keyframe(
                        keyframe["time"] + time_delta,
                        keyframe["value"],
                        keyframe["interpolation"],
                    )
                if shifted.keyframes:
                    clip.keyframe_tracks[name] = shifted
            return

        original_start = self.drag_original_start_time
        original_end = original_start + clip.duration
        source_snapshot = (self.drag_layer_keyframe_snapshots or {}).get(
            source_layer, {}
        )

        for name, track_data in source_snapshot.items():
            moving = [
                keyframe
                for keyframe in track_data.get("keyframes", [])
                if original_start <= keyframe["time"] <= original_end
            ]
            if not moving:
                continue

            # Remove this clip's original keyframes from the source layer.
            source_track = source_layer.keyframe_tracks.get(name)
            if source_track is not None:
                for keyframe in moving:
                    source_track.remove_keyframe(keyframe["time"])
                if not source_track.keyframes:
                    source_layer.keyframe_tracks.pop(name, None)

            # Add them at the shifted times on whichever layer owns the clip now.
            target_track = target_layer.keyframe_tracks.get(name)
            if target_layer is not source_layer and self._track_has_collision(
                target_track, moving, time_delta
            ):
                # Preserve destination animation instead of silently overwriting it.
                # Restore this property's source track because this move cannot
                # transfer its animation safely to the requested layer.
                source_data = source_snapshot.get(name)
                if source_data is not None:
                    source_layer.keyframe_tracks[name] = KeyframeTrack.from_dict(
                        source_data
                    )
                if self.on_status is not None:
                    self.on_status(
                        "Move blocked for {} keyframes: destination already has "
                        "a keyframe at the target time".format(name)
                    )
                continue

            target_track = target_layer.keyframe_tracks.setdefault(
                name, KeyframeTrack()
            )
            for keyframe in moving:
                target_track.set_keyframe(
                    keyframe["time"] + time_delta,
                    keyframe["value"],
                    keyframe["interpolation"],
                )

    def _clear_clip_move_keyframes(self):
        self.drag_original_start_time = None
        self.drag_original_layer = None
        self.drag_layer_keyframe_snapshots = None
        self.drag_clip_keyframe_snapshot = None

    def _mouse_pressed(self, event):
        timeline_x = self.canvas.canvasx(event.x)
        timeline_y = self.canvas.canvasy(event.y)
        self.last_mouse_timeline_position = (timeline_x, timeline_y)

        if self.current_tool == "Paste":
            self.paste_clip_at_position(timeline_x, timeline_y)
            return

        layer, clip, edge = self._find_clip_resize_edge(timeline_x, timeline_y)
        if clip is not None and self.current_tool == "Resize":
            self._select_clip(layer, clip)
            self.resizing_clip = clip
            self.resize_edge = edge
            self.resize_original_start = clip.start_time
            self.resize_original_source_start = getattr(
                clip,
                "source_start_time",
                0.0
            )
            self.resize_fixed_time = (
                clip.end_time if edge == "left" else clip.start_time
            )
            return

        layer, clip = self._find_clip_at_position(timeline_x, timeline_y)
        if clip is not None:
            # Every tool can select the clip it is acting on.
            self._select_clip(layer, clip)

            if self.current_tool == "Select":
                return

            if self.current_tool == "Move":
                self.dragged_clip = clip
                self.dragged_clip_layer = layer
                self.is_dragging_clip = True
                mouse_time = timeline_x / self.pixels_per_second
                self.drag_offset_time = mouse_time - clip.start_time
                self._capture_clip_move_keyframes(layer, clip)
                return

            if self.current_tool == "Copy":
                self.copy_clip_to_clipboard(clip)
                return

            if self.current_tool == "Cut":
                self.split_clip_at_time(
                    clip,
                    timeline_x / self.pixels_per_second
                )
                return

            return

        if self.selected_clip is not None:
            self.selected_clip = None
            self.selected_clip_layer = None
            self.redraw()
            self._notify_clip_selected(None, None)

        layer_index = self._layer_reorder_handle_at_position(
            timeline_x, timeline_y
        )
        if layer_index is not None:
            self.select_layer(self.layers[layer_index])
            self.dragged_layer = self.layers[layer_index]
            self.is_dragging_layer = True
            self.layer_order_changed = False
            return

        layer_index = self._layer_name_index_at(timeline_x, timeline_y)
        if layer_index is not None:
            self.select_layer(self.layers[layer_index])
            return

        layer_index = self._layer_index_at_y(timeline_y)
        if layer_index is not None:
            self.select_layer(self.layers[layer_index])
            if self._toggle_layer_visibility_at(timeline_x, timeline_y):
                return

        playhead_x = self.current_time * self.pixels_per_second
        distance_from_playhead = abs(timeline_x - playhead_x)
        if (distance_from_playhead <= self.playhead_grab_width or
                timeline_y <= self.RULER_HEIGHT):
            self.is_dragging_playhead = True
            self._update_playhead_from_x(timeline_x)
            return

        self.set_current_time(timeline_x / self.pixels_per_second)

    def _move_playhead_visual(self):

        x = (
            self.current_time
            * self.pixels_per_second
        )

        timeline_height = max(self.canvas.winfo_height(),
            self.RULER_HEIGHT
            + len(self.layers)
            * self.TRACK_HEIGHT
        )

    # Remove only the old playhead.
        self.canvas.delete(
            "playhead"
        )

    # Draw line.
        self.canvas.create_line(x,0,x,timeline_height,
            fill=PLAYHEAD,
            width=2,
            tags="playhead"
        )

    # Draw triangle.
        self.canvas.create_polygon(x - 6,0,x + 6,0,x,9,
            fill=PLAYHEAD,
            outline="",
            tags="playhead"
        )
    # Keep playhead above clips.
        self.canvas.tag_raise("playhead")

    def _update_playhead_from_x(self,timeline_x):
        self.set_current_time(
            timeline_x / self.pixels_per_second
        )

    def _mouse_dragged(self, event):
        timeline_x = self.canvas.canvasx(event.x)

        if self.resizing_clip is not None:
            resized_time = max(0.0, timeline_x / self.pixels_per_second)
            if self.resize_edge == "left":
                earliest_source_time = 0.0
                if self.resizing_clip.media_type == "video":
                    earliest_source_time = max(
                        0.0,
                        self.resize_original_start
                        - self.resize_original_source_start
                    )
                new_start = max(
                    earliest_source_time,
                    min(resized_time, self.resize_fixed_time - 0.05)
                )
                self.resizing_clip.start_time = max(0.0, new_start)
                self.resizing_clip.duration = (
                    self.resize_fixed_time - self.resizing_clip.start_time
                )
                self.resizing_clip.source_start_time = max(
                    0.0,
                    self.resize_original_source_start
                    + self.resizing_clip.start_time
                    - self.resize_original_start
                )
            else:
                self.resizing_clip.duration = max(
                    0.05,
                    resized_time - self.resizing_clip.start_time
                )

            if self.resizing_clip.end_time > self.timeline_duration:
                self.timeline_duration = self.resizing_clip.end_time + 5.0
            self.redraw()
            return

        if self.is_dragging_layer:
            if not self.layers:
                return

            timeline_y = self.canvas.canvasy(event.y)
            target_index = int(
                (timeline_y - self.RULER_HEIGHT) // self.TRACK_HEIGHT
            )
            target_index = max(0, min(target_index, len(self.layers) - 1))
            source_index = self.layers.index(self.dragged_layer)
            if source_index != target_index:
                layer = self.layers.pop(source_index)
                self.layers.insert(target_index, layer)
                self.layer_order_changed = True
                self.redraw()
            return

        if self.is_dragging_playhead:
            self._update_playhead_from_x(timeline_x)
            return

        if not self.is_dragging_clip:
            return

        timeline_y = self.canvas.canvasy(event.y)

        mouse_time = timeline_x / self.pixels_per_second
        new_start_time = max(0.0, mouse_time - self.drag_offset_time)

        snap_interval = 0.25
        new_start_time = round(new_start_time / snap_interval) * snap_interval
        minimum_delta = self._minimum_clip_move_delta()
        minimum_start = self.drag_original_start_time + minimum_delta
        new_start_time = max(minimum_start, new_start_time)

        time_delta = new_start_time - self.drag_original_start_time
        target_layer = self.dragged_clip_layer
        target_layer_index = int((timeline_y - self.RULER_HEIGHT) // self.TRACK_HEIGHT)
        if 0 <= target_layer_index < len(self.layers):
            requested_layer = self.layers[target_layer_index]
            if (
                requested_layer is not self.dragged_clip_layer
                and self._clip_move_has_destination_collision(
                    requested_layer, time_delta
                )
            ):
                requested_layer = self.dragged_clip_layer
                if self.on_status is not None:
                    self.on_status(
                        "Move kept on the original layer because destination "
                        "keyframes would be overwritten"
                    )
            target_layer = requested_layer
            if target_layer is not self.dragged_clip_layer:
                self.dragged_clip_layer.remove_clip(self.dragged_clip)
                target_layer.add_clip(self.dragged_clip)
                self.dragged_clip_layer = target_layer
                self.selected_clip_layer = target_layer
                self.select_layer(target_layer)

        self.dragged_clip.start_time = new_start_time
        self._apply_clip_move_keyframes(target_layer, time_delta)

        if self.dragged_clip.end_time > self.timeline_duration:
            self.timeline_duration = self.dragged_clip.end_time + 5.0

        self.redraw()

    def _mouse_released(self, event):
        if self.resizing_clip is not None:
            self.resizing_clip = None
            self.resize_edge = None
            self.redraw()
            self._notify_timeline_changed()
            return

        if self.is_dragging_layer:
            self.is_dragging_layer = False
            self.dragged_layer = None
            self.redraw()
            if self.layer_order_changed:
                self._notify_timeline_changed()
            self.layer_order_changed = False
            return

        if self.is_dragging_playhead:
            self.is_dragging_playhead = False
            return

        if not self.is_dragging_clip:
            return

        self.dragged_clip = None
        self.dragged_clip_layer = None
        self.drag_offset_time = 0.0
        self.is_dragging_clip = False
        self._clear_clip_move_keyframes()
        self.redraw()

        self._notify_timeline_changed()

    def _mouse_moved(self, event):
        timeline_x = self.canvas.canvasx(event.x)
        timeline_y = self.canvas.canvasy(event.y)
        self.last_mouse_timeline_position = (timeline_x, timeline_y)
        _, _, edge = self._find_clip_resize_edge(timeline_x, timeline_y)
        if edge is not None:
            self.canvas.configure(cursor="sb_h_double_arrow")
            return

        if self._layer_reorder_handle_at_position(timeline_x, timeline_y) is not None:
            self.canvas.configure(cursor="fleur")
            return

        _, clip = self._find_clip_at_position(timeline_x, timeline_y)
        self.canvas.configure(cursor="fleur" if clip is not None else "")

    def set_current_time(self, value):
        self.current_time = max(0.0, min(float(value), self.timeline_duration))
        self.time_label.configure(text=self._format_time(self.current_time, hundredths=True))
        self._move_playhead_visual()

        if self.on_time_changed is not None:
            self.on_time_changed(self.current_time)

    def toggle_layer_visibility(self, layer):
        if layer not in self.layers:
            return

        self.select_layer(layer)
        layer.visible = not layer.visible
        self.redraw()
        self._notify_timeline_changed()

    def toggle_playback(self):
        if self.is_playing:
            self.pause_playback()
        else:
            self.play_playback()

    def play_playback(self):
        if self.is_playing:
            return

        if self.current_time >= self.timeline_duration:
            self.set_current_time(0.0)

        self.is_playing = True
        self.play_button.configure(text="Pause")
        self._last_playback_tick = time.monotonic()
        self.playback_job = self.after(
            self.playback_interval_ms,
            self._advance_playback
        )

    def pause_playback(self):
        self.is_playing = False
        self._last_playback_tick = None

        if self.playback_job is not None:
            self.after_cancel(self.playback_job)
            self.playback_job = None

        self.play_button.configure(text="Play")

    def _advance_playback(self):
        self.playback_job = None

        if not self.is_playing:
            return

        now = time.monotonic()
        elapsed = now - self._last_playback_tick
        self._last_playback_tick = now

        next_time = min(
            self.current_time + elapsed,
            self.timeline_duration
        )
        self.set_current_time(next_time)

        if self.current_time >= self.timeline_duration:
            self.pause_playback()
            return

        self.playback_job = self.after(
            self.playback_interval_ms,
            self._advance_playback
        )

    def zoom_in(self):
        self._set_zoom(min(400.0, self.pixels_per_second * 1.25))

    def zoom_out(self):
        self._set_zoom(max(10.0, self.pixels_per_second / 1.25))

    def _set_zoom(self, new_zoom):
        center_x = self.canvas.canvasx(self.canvas.winfo_width() / 2)
        center_time = center_x / self.pixels_per_second
        self.pixels_per_second = new_zoom
        self.redraw()

        total_width = max(1.0, self.timeline_duration * self.pixels_per_second)
        desired_left = max(
            0.0,
            center_time * self.pixels_per_second - self.canvas.winfo_width() / 2
        )
        self.canvas.xview_moveto(min(1.0, desired_left / total_width))
        if self.on_timeline_changed is not None:
            self.on_timeline_changed()

    def _horizontal_wheel(self, event):
        delta = getattr(event, "delta", 0)
        if delta:
            amount = int(-delta / 120)
        else:
            amount = -1 if getattr(event, "num", None) == 4 else 1
        self.canvas.xview_scroll(amount, "units")
        return "break"

    def _vertical_wheel(self, event):
        delta = getattr(event, "delta", 0)
        if delta:
            amount = int(-delta / 120)
        else:
            amount = -1 if getattr(event, "num", None) == 4 else 1
        self.canvas.yview_scroll(amount, "units")
        return "break"

    def redraw(self):
        self.canvas.delete("all")

        timeline_width = max(
            self.canvas.winfo_width(),
            self.timeline_duration * self.pixels_per_second
        )

        timeline_height = max(
            self.canvas.winfo_height(),
            self.RULER_HEIGHT + len(self.layers) * self.TRACK_HEIGHT
        )

        self.canvas.configure(scrollregion=(0, 0, timeline_width, timeline_height))
        self._draw_ruler(timeline_width)
        self._draw_tracks(timeline_width)
        self._draw_clips()
        self._draw_playhead(timeline_height)

    def _draw_ruler(self, width):
        self.canvas.create_rectangle(
            0, 0, width, self.RULER_HEIGHT,
            fill=PANEL_LIGHT, outline=BORDER
        )

        if self.pixels_per_second >= 80:
            interval = 1
        elif self.pixels_per_second >= 25:
            interval = 5
        else:
            interval = 10

        second = 0
        while second <= int(self.timeline_duration) + interval:
            x = second * self.pixels_per_second
            self.canvas.create_line(x, 18, x, self.RULER_HEIGHT, fill=TEXT_DIM)
            self.canvas.create_text(
                x + 3, 3,
                text=self._format_time(second),
                anchor="nw",
                fill=TEXT_DIM
            )
            second += interval

    def _draw_tracks(self, width):
        for index, layer in enumerate(self.layers):
            y0 = self.RULER_HEIGHT + index * self.TRACK_HEIGHT
            y1 = y0 + self.TRACK_HEIGHT
            selected = layer is self.selected_layer
            fill = (
                ACCENT_SOFT
                if selected
                else TRACK_A if index % 2 == 0 else TRACK_B
            )

            self.canvas.create_rectangle(
                0, y0, width, y1,
                outline=ACCENT if selected else BORDER,
                fill=fill
            )

            for grip_y in (y0 + 5, y0 + 9, y0 + 13):
                self.canvas.create_line(
                    8, grip_y, 18, grip_y,
                    fill=TEXT_MUTED,
                    width=1
                )

            self.canvas.create_rectangle(
                self.LAYER_NAME_X,
                y0 + 3,
                self.LAYER_NAME_X + self.LAYER_NAME_WIDTH,
                y0 + self.TRACK_HEADER_HEIGHT,
                outline=ACCENT if selected else BORDER,
                fill=PANEL_DEEP,
                tags=(f"layer-name-box-{index}",)
            )

            self.canvas.create_text(
                24, y0 + 5,
                text="●" if layer.visible else "○",
                anchor="nw",
                fill=TEXT_DIM
            )

            self.canvas.create_text(
                self.LAYER_NAME_X + 6, y0 + 6,
                text=layer.name,
                anchor="nw",
                fill=TEXT if selected else TEXT_DIM,
                font=(FONT, 9, "bold" if selected else "normal"),
                tags=(f"layer-name-{index}",)
            )

    def _draw_clips(self):
        for layer_index, layer in enumerate(self.layers):
            y0 = (
                self.RULER_HEIGHT
                + layer_index * self.TRACK_HEIGHT
                + self.CLIP_TOP_PADDING
            )
            y1 = self.RULER_HEIGHT + (layer_index + 1) * self.TRACK_HEIGHT - 5

            for clip in layer.clips:
                x0 = clip.start_time * self.pixels_per_second
                x1 = clip.end_time * self.pixels_per_second

                if clip.media_type == "video":
                    fill = VIDEO_CLIP
                    prefix = "VID "
                elif clip.media_type == "particles":
                    fill = PARTICLE_CLIP
                    prefix = "FX "
                else:
                    fill = IMAGE_CLIP
                    prefix = "IMG "

                self.canvas.create_rectangle(
                    x0, y0, x1, y1,
                    outline=ACCENT if clip is self.selected_clip else BORDER,
                    fill=fill,
                    width=3 if clip is self.selected_clip else 2
                )

                self.canvas.create_text(
                    x0 + 6,
                    (y0 + y1) / 2,
                    text=prefix + clip.name,
                    anchor="w",
                    fill=TEXT
                )

                if clip.media_type == "image":
                    self.canvas.create_line(
                        x0, y0 + 5, x0, y1 - 5,
                        fill=TEXT,
                        width=3
                    )
                    self.canvas.create_line(
                        x1, y0 + 5, x1, y1 - 5,
                        fill=TEXT,
                        width=3
                    )

                self._draw_clip_keyframes(layer, clip, x0, x1, y0)

    def _draw_clip_keyframes(self, layer, clip, x0, x1, y0):
        if clip.media_type == "particles":
            track_sets = (
                (
                    getattr(layer, "keyframe_tracks", {}),
                    LAYER_KEYFRAME_COLORS,
                ),
                (
                    getattr(clip, "keyframe_tracks", {}),
                    PARTICLE_KEYFRAME_COLORS,
                ),
            )
        else:
            track_sets = ((
                getattr(layer, "keyframe_tracks", {}),
                LAYER_KEYFRAME_COLORS,
            ),)

        marker_index = 0
        for tracks, colors in track_sets:
            for property_name, color in colors.items():
                track = tracks.get(property_name)
                if track is None:
                    continue
                for keyframe in track.keyframes:
                    time = keyframe.get("time")
                    if (
                        time is None
                        or not clip.start_time <= time <= clip.end_time
                    ):
                        continue
                    x = time * self.pixels_per_second
                    if not x0 <= x <= x1:
                        continue
                    marker_y = y0 + 3 + (marker_index % 7) * 4
                    self.canvas.create_polygon(
                        x,
                        marker_y,
                        x + 3,
                        marker_y + 3,
                        x,
                        marker_y + 6,
                        x - 3,
                        marker_y + 3,
                        fill=color,
                        outline="",
                    )
                    marker_index += 1

    def _draw_playhead(self, height):
        x = self.current_time * self.pixels_per_second
        self.canvas.create_line(x, 0, x, height, fill=PLAYHEAD, width=2, tags="playhead")
        self.canvas.create_polygon(
            x - 6, 0,
            x + 6, 0,
            x, 9,
            fill=PLAYHEAD,
            outline="",
            tags="playhead"
        )

    @staticmethod
    def _format_time(seconds, hundredths=False):
        minutes = int(seconds // 60)
        remaining_seconds = seconds % 60

        if hundredths:
            return f"{minutes:02d}:{remaining_seconds:05.2f}"

        return f"{minutes:02d}:{int(remaining_seconds):02d}"
