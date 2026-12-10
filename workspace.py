import math
import tkinter as tk

from settings import (
    ACCENT,
    BG,
    BORDER,
    FONT,
    PANEL,
    PANEL_LIGHT,
    TEXT,
    TEXT_DIM,
    flat_button,
)

from asset_browser import (
    AssetBrowser
)

from display_panel import (
    DisplayPanel
)

from tool_panel import (
    ToolPanel
)

from timeline_panel import (
    LAYER_KEYFRAME_COLORS,
    TimelinePanel,
)

from layer_effects_panel import (
    LayerEffectsPanel
)

from scene_separation import SceneSeparationWindow
from media_clip import MediaClip
from layer import Layer
from keyframes import KeyframeTrack
from particle_clip import ParticleClip
from particle_settings_window import ParticleSettingsWindow
from transform_handler import TransformHandler


def _create_paned_window(parent, orient):
    return tk.PanedWindow(
        parent,
        orient=orient,
        # Defer panel reflow until release to avoid redraw artifacts.
        opaqueresize=False,
        background=BORDER,
        borderwidth=0,
        relief="flat",
        sashwidth=6,
        sashrelief="flat",
    )


class Workspace(tk.Frame):

    def __init__(
        self,
        parent,
        on_status=None,
        on_hand_control_toggle=None,
        on_calibrate=None,
        viewport_resolution=(1920, 1080),
        on_project_modified=None,
    ):

        super().__init__(
            parent,
            bg=BG
        )

        self.on_status = on_status
        self.on_project_modified = on_project_modified
        self.scene_separation_windows = []
        self.particle_windows = []
        self.hsv_windows = {}
        self._hsv_hand_targets = {}
        self._active_hand_effect_target = None
        self._hand_change_commit_job = None
        self._hand_change_pending = False
        self._initial_sashes_set = False
        self._initial_sash_job = None

        self.column_panes = _create_paned_window(
            self,
            tk.HORIZONTAL,
        )
        self.column_panes.pack(fill="both", expand=True)

        self.left_panes = _create_paned_window(
            self.column_panes,
            tk.VERTICAL,
        )
        self.editor_panes = _create_paned_window(
            self.column_panes,
            tk.VERTICAL,
        )
        self.timeline_panes = _create_paned_window(
            self.editor_panes,
            tk.HORIZONTAL,
        )
        self.left_assets_container = tk.Frame(self.left_panes, bg=BG)
        self.left_tools_container = tk.Frame(self.left_panes, bg=BG)
        self.display_container = tk.Frame(self.editor_panes, bg=BG)
        self.left_assets_container.pack_propagate(False)
        self.left_tools_container.pack_propagate(False)
        self.display_container.pack_propagate(False)
        self.column_panes.add(
            self.left_panes,
            minsize=205,
            stretch="always",
        )
        self.column_panes.add(
            self.editor_panes,
            minsize=591,
            stretch="always",
        )
        self.left_panes.add(
            self.left_assets_container,
            minsize=150,
            stretch="always",
        )
        self.left_panes.add(
            self.left_tools_container,
            minsize=180,
            stretch="always",
        )
        self.editor_panes.add(
            self.display_container,
            minsize=220,
            stretch="always",
        )
        self.editor_panes.add(
            self.timeline_panes,
            minsize=210,
            stretch="always",
        )

        # ==================================================
        # DISPLAY
        # ==================================================

        self.display = DisplayPanel(
            self.display_container,
            viewport_resolution=viewport_resolution,
        )

        self.display.pack(
            fill="both",
            expand=True,
            padx=7,
            pady=7,
        )

        # ==================================================
        # TIMELINE
        # ==================================================

        self.timeline_container = tk.Frame(self.timeline_panes, bg=BG)
        self.timeline = TimelinePanel(
            self.timeline_container,

            on_clip_added=
                self._on_clip_added,

            on_time_changed=
                self._on_time_changed,

            on_timeline_changed=
                self._on_timeline_changed,

            on_layer_selected=
                self._on_layer_selected,

            on_clip_selected=
                self._on_clip_selected,

            on_particle_clip_edit=
                self._open_particle_clip_editor,

            on_layer_effects_edit=
                self._open_layer_effect_list,

            on_status=
                on_status,

            on_hand_control_toggle=
                on_hand_control_toggle,

            on_calibrate=
                on_calibrate
        )

        self.timeline_container.pack_propagate(False)
        self.timeline.pack(
            fill="both",
            expand=True,
            padx=7,
            pady=(0, 7),
        )
        self.timeline_panes.add(
            self.timeline_container,
            minsize=380,
            stretch="always",
        )

        # ==================================================
        # LAYER EFFECTS
        # ==================================================

        self.layer_effects_container = tk.Frame(self.timeline_panes, bg=BG)
        self.layer_effects = LayerEffectsPanel(
            self.layer_effects_container,
            on_scene_separation=self._open_scene_separation,
            on_hue_saturation=self._open_hue_saturation,
            on_particles=self._add_particle_emitter,
        )

        self.layer_effects_container.pack_propagate(False)
        self.layer_effects.pack(
            fill="both",
            expand=True,
            padx=7,
            pady=(0, 7),
        )
        self.timeline_panes.add(
            self.layer_effects_container,
            minsize=205,
            stretch="always",
        )

        # ==================================================
        # ASSETS
        # ==================================================

        self.assets = AssetBrowser(
            self.left_assets_container,

            on_asset_drop=
                self._on_asset_drop,

            on_asset_added=
                self._notify_project_modified,
        )

        self.assets.pack(
            fill="both",
            expand=True,
            padx=7,
            pady=7,
        )

        # ==================================================
        # TOOLS
        # ==================================================

        self.tools = ToolPanel(
            self.left_tools_container,
            on_tool_selected=self._on_tool_selected
        )

        self.tools.pack(
            fill="both",
            expand=True,
            padx=7,
            pady=(0, 7),
        )

        self.transform_handler = TransformHandler(
            self.display.viewport_canvas,
            get_tool=lambda: self.timeline.current_tool,
            get_selected_layer=lambda: self.timeline.selected_layer,
            get_current_time=lambda: self.timeline.current_time,
            select_layer=self._on_viewport_layer_selected,
            on_transform_changed=self._on_viewport_transform_changed,
            on_transform_finished=self.timeline._notify_timeline_changed,
            get_selected_particle_clip=lambda: (
                self.display.selected_particle_clip
            ),
        )
        self.display.set_transform_handler(self.transform_handler)

        self.bind("<Configure>", self._schedule_initial_sashes, add="+")

        # ==================================================
        # INITIAL SYNCHRONIZATION
        # ==================================================

        self.display.set_viewport_layers(
            self.timeline.layers
        )
        self.layer_effects.set_layer(
            self.timeline.selected_layer
        )

        self.display.set_viewport_time(
            self.timeline.current_time
        )

    def _schedule_initial_sashes(self, event):
        if event.widget is self and not self._initial_sashes_set:
            if self._initial_sash_job is not None:
                self.after_cancel(self._initial_sash_job)
            self._initial_sash_job = self.after(
                50,
                self._set_initial_sash_positions,
            )

    def _set_initial_sash_positions(self):
        self._initial_sash_job = None
        self._initial_sashes_set = True
        workspace_width = self.column_panes.winfo_width()
        workspace_height = self.column_panes.winfo_height()
        if workspace_width <= 1 or workspace_height <= 1:
            return

        available_width = workspace_width - 6
        extra_width = max(0, available_width - 796)
        left_width = 205 + extra_width / 7
        self.column_panes.sash_place(0, int(left_width), 0)
        self.update_idletasks()

        bottom_width = max(0, self.timeline_panes.winfo_width() - 6)
        timeline_extra = max(0, bottom_width - 585)
        self.timeline_panes.sash_place(
            0,
            int(380 + timeline_extra * 5 / 6),
            0,
        )

        vertical_position = int((workspace_height - 6) * 4 / 6)
        self.left_panes.sash_place(0, 0, vertical_position)
        self.editor_panes.sash_place(0, 0, vertical_position)

    def _on_tool_selected(self, tool_name):
        self.timeline.set_tool(tool_name)
        self.display.render_viewport()
        instructions = {
            "Copy": "Copy: click a timeline clip",
            "Cut": "Cut: click the clip where it should split",
            "Paste": "Paste: click a timeline track to place the copied clip"
        }
        message = instructions.get(tool_name)
        if message is not None and self.on_status is not None:
            self.on_status(message)

    # ======================================================
    # ASSET DROPPED
    # ======================================================

    def _on_asset_drop(
        self,
        file_path,
        x_root,
        y_root
    ):

        self.timeline.drop_asset_at_screen(
            file_path,
            x_root,
            y_root
        )

    def _notify_project_modified(self):
        if self.on_project_modified is not None:
            self.on_project_modified()

    def _on_viewport_layer_selected(self, layer):
        if (
            self.timeline.selected_clip is not None
            and self.timeline.selected_clip_layer is not layer
        ):
            self.timeline._select_clip(None, None)
        self.timeline.select_layer(layer)
        self.display.render_viewport()

    def _on_viewport_transform_changed(self):
        self.display.render_viewport()
        self._notify_project_modified()

    def get_project_state(self):
        timeline = self.timeline
        return {
            "assets": list(self.assets.assets),
            "layers": [
                {
                    "name": layer.name,
                    "visible": layer.visible,
                    "x": layer.x,
                    "y": layer.y,
                    "scale": layer.scale,
                    "opacity": layer.opacity,
                    "hue_shift": layer.hue_shift,
                    "saturation": layer.saturation,
                    "value": layer.value,
                    "keyframes": {
                        name: track.to_dict()
                        for name, track in layer.keyframe_tracks.items()
                    },
                    "clips": [
                        self._serialize_clip(clip)
                        for clip in layer.clips
                    ],
                }
                for layer in timeline.layers
            ],
            "timeline": {
                "duration": timeline.timeline_duration,
                "current_time": timeline.current_time,
                "pixels_per_second": timeline.pixels_per_second,
                "viewport_resolution": list(
                    self.display.viewport_resolution
                ),
            },
        }

    @staticmethod
    def _serialize_clip(clip):
        if clip.media_type == "particles":
            return clip.to_dict()
        clip_data = {
            "file_path": clip.file_path,
            "start_time": clip.start_time,
            "duration": clip.duration,
            "source_start_time": clip.source_start_time,
        }
        return clip_data

    def load_project_state(self, state):
        layers = []
        for layer_data in state["layers"]:
            layer = Layer(layer_data["name"])
            layer.visible = layer_data["visible"]
            layer.x = layer_data["x"]
            layer.y = layer_data["y"]
            layer.scale = layer_data["scale"]
            layer.opacity = layer_data["opacity"]
            layer.hue_shift = layer_data.get("hue_shift", 0.0)
            layer.saturation = layer_data.get("saturation", 1.0)
            layer.value = layer_data.get("value", 1.0)
            layer.keyframe_tracks = {
                name: KeyframeTrack.from_dict(track_data)
                for name, track_data in layer_data.get("keyframes", {}).items()
            }
            for clip_data in layer_data["clips"]:
                if clip_data.get("type") == "particles":
                    clip = ParticleClip.from_dict(clip_data)
                else:
                    clip = MediaClip(
                        clip_data["file_path"],
                        start_time=clip_data["start_time"],
                        duration=clip_data["duration"],
                        source_start_time=clip_data["source_start_time"],
                    )
                layer.add_clip(clip)
            layers.append(layer)

        self.assets.replace_assets(state["assets"])

        timeline = self.timeline
        timeline.layers = layers
        timeline.selected_layer = layers[0] if layers else None
        timeline.selected_clip = None
        timeline.selected_clip_layer = None
        timeline.timeline_duration = state["timeline"]["duration"]
        timeline.pixels_per_second = state["timeline"]["pixels_per_second"]
        timeline._undo_stack.clear()
        timeline._redo_stack.clear()
        timeline._history_state = timeline._capture_timeline_state()
        timeline._update_history_buttons()

        self.display.viewport_resolution = tuple(
            state["timeline"]["viewport_resolution"]
        )
        self.display.viewport_resolution_label.configure(
            text="{} x {}".format(*self.display.viewport_resolution)
        )
        timeline.set_layers(layers)
        timeline.set_current_time(state["timeline"]["current_time"])
        self.layer_effects.set_layer(timeline.selected_layer)
        self._on_timeline_changed()

    # ======================================================
    # CLIP ADDED
    # ======================================================

    def _on_clip_added(
        self,
        layer,
        clip
    ):

        # Refresh the layer stack used by
        # the viewport.

        self.display.set_viewport_layers(
            self.timeline.layers
        )

        # Render the current playhead time.
        self.display.set_viewport_time(
            self.timeline.current_time
        )

        # Automatically show the viewport
        # after dropping media.

        self.display.notebook.select(
            self.display.viewport_tab
        )

    # ======================================================
    # PLAYHEAD MOVED
    # ======================================================

    def _on_time_changed(
        self,
        current_time
    ):

        self.display.set_viewport_time(
            current_time
        )
        self._notify_project_modified()

    def _on_layer_selected(self, layer):
        self.layer_effects.set_layer(layer)

    def _on_clip_selected(self, clip, _layer):
        if clip is not None and clip.media_type == "particles":
            self.display.set_selected_particle_clip(clip)
        else:
            self.display.set_selected_particle_clip(None)

    def _add_particle_emitter(self):
        layer = self.timeline.selected_layer
        if layer is None:
            if self.on_status is not None:
                self.on_status("Select a layer before adding particles.")
            return
        clip = self.timeline.create_particle_clip(
            layer,
            self.timeline.current_time,
        )
        if clip is not None:
            self._open_particle_clip_editor(clip, layer)

    def _set_active_hand_effect_target(self, target):
        if self._active_hand_effect_target is target:
            return
        self._commit_hand_timeline_changes()
        self._active_hand_effect_target = target

    def _schedule_hand_timeline_commit(self):
        self._hand_change_pending = True
        if self._hand_change_commit_job is not None:
            self.after_cancel(self._hand_change_commit_job)
        self._hand_change_commit_job = self.after(
            400,
            self._commit_hand_timeline_changes,
        )

    def _commit_hand_timeline_changes(self):
        if self._hand_change_commit_job is not None:
            self.after_cancel(self._hand_change_commit_job)
            self._hand_change_commit_job = None
        if not self._hand_change_pending:
            return
        self._hand_change_pending = False
        self.timeline._notify_timeline_changed()

    def is_effect_hand_control_active(self):
        target = self._active_hand_effect_target
        if target is None:
            return False

        owner = target.get("owner")
        if owner is None:
            self._set_active_hand_effect_target(None)
            return False

        try:
            if not owner.winfo_exists():
                self._set_active_hand_effect_target(None)
                return False
        except tk.TclError:
            self._set_active_hand_effect_target(None)
            return False

        popup_is_open = (
            owner in self.particle_windows
            or owner in self.hsv_windows.values()
        )
        if not popup_is_open:
            self._set_active_hand_effect_target(None)
            return False

        return True

    def update_effect_hand_controls(self, state):
        if state is None:
            self._commit_hand_timeline_changes()
            return

        if not self.is_effect_hand_control_active():
            return

        target = self._active_hand_effect_target
        property_name = target["get_active_property"]()
        if property_name is None:
            return
        if state.get("keyframe"):
            target["toggle_keyframe"](property_name)
            self._commit_hand_timeline_changes()
            return
        if not state.get("active"):
            return

        changed = False
        if state.get("mode") == "distance":
            changed = target["set_normalized_value"](
                property_name,
                state["normalized_value"],
            )
        elif state.get("mode") == "rotation":
            changed = target["rotate_value"](
                property_name,
                state["rotation_delta"],
            )
        if changed:
            self._schedule_hand_timeline_commit()

    def _on_particle_window_closed(self, window):
        if window in self.particle_windows:
            self.particle_windows.remove(window)
        target = self._active_hand_effect_target
        if target is not None and target.get("owner") is window:
            self._set_active_hand_effect_target(None)

    def _open_particle_clip_editor(self, clip, _layer):
        for window in self.particle_windows:
            if window.clip is clip:
                window.lift()
                window.focus_force()
                self._set_active_hand_effect_target(
                    self._particle_hand_target(window)
                )
                return

        window = ParticleSettingsWindow(
            self,
            clip,
            get_current_time=lambda: self.timeline.current_time,
            on_change=self._on_particle_changed,
            on_commit=self.timeline._notify_timeline_changed,
            on_close=self._on_particle_window_closed,
        )
        self.particle_windows.append(window)
        self._set_active_hand_effect_target(
            self._particle_hand_target(window)
        )

    @staticmethod
    def _particle_hand_target(window):
        return {
            "owner": window,
            "get_active_property": lambda: window.active_hand_property,
            "set_normalized_value": window.set_hand_normalized_value,
            "rotate_value": window.rotate_hand_value,
            "toggle_keyframe": window.toggle_hand_keyframe,
        }

    def _on_particle_changed(self):
        self.display.render_viewport()
        self._notify_project_modified()

    def _open_layer_effect_list(self, clip, layer):
        window = tk.Toplevel(self)
        window.title("Layer Effects")
        window.geometry("380x360")
        window.minsize(340, 240)
        window.transient(self.winfo_toplevel())
        window.configure(bg=BG)

        container = tk.Frame(
            window,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=16,
            pady=14,
        )
        container.pack(fill="both", expand=True, padx=10, pady=10)

        tk.Label(
            container,
            text="EDIT {}".format(clip.name.upper()),
            bg=PANEL,
            fg=ACCENT,
            font=(FONT, 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        tk.Label(
            container,
            text="LAYER EFFECTS",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        flat_button(
            container,
            "Hue / Saturation / Value",
            lambda: self._open_hue_saturation(layer),
        ).pack(fill="x", pady=3)

        if clip.media_type == "particles":
            tk.Label(
                container,
                text="PARTICLE EMITTER",
                bg=PANEL,
                fg=TEXT_DIM,
                font=(FONT, 8, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(12, 4))

            flat_button(
                container,
                "Edit Particle Values",
                lambda: self._open_particle_clip_editor(clip, layer),
                accent=True,
            ).pack(fill="x", pady=3)
        else:
            particle_clips = [
                item
                for item in layer.clips
                if item.media_type == "particles"
            ]
            if particle_clips:
                tk.Label(
                    container,
                    text="PARTICLE EMITTERS",
                    bg=PANEL,
                    fg=TEXT_DIM,
                    font=(FONT, 8, "bold"),
                    anchor="w",
                ).pack(fill="x", pady=(12, 4))
                for particle_clip in particle_clips:
                    flat_button(
                        container,
                        particle_clip.name,
                        lambda item=particle_clip: self._open_particle_clip_editor(
                            item,
                            layer,
                        ),
                    ).pack(fill="x", pady=2)

            flat_button(
                container,
                "Add Particle Emitter",
                lambda: self._add_particle_emitter_for_layer(layer),
                accent=True,
            ).pack(fill="x", pady=(12, 0))

    def _add_particle_emitter_for_layer(self, layer):
        clip = self.timeline.create_particle_clip(
            layer,
            self.timeline.current_time,
        )
        if clip is not None:
            self._open_particle_clip_editor(clip, layer)

    def _open_hue_saturation(self, layer=None):
        layer = layer or self.timeline.selected_layer
        if layer is None:
            if self.on_status is not None:
                self.on_status("Select a layer to edit its color.")
            return
        existing_window = self.hsv_windows.get(layer)
        if existing_window is not None and existing_window.winfo_exists():
            existing_window.lift()
            existing_window.focus_force()
            self._set_active_hand_effect_target(
                self._hsv_hand_targets[layer]
            )
            return

        window = tk.Toplevel(self)
        window.title("Hue / Saturation / Value")
        window.geometry("760x760")
        window.minsize(640, 650)
        window.transient(self.winfo_toplevel())
        window.configure(bg=BG)

        container = tk.Frame(
            window,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=18,
            pady=16,
        )
        container.pack(fill="both", expand=True, padx=12, pady=12)

        tk.Label(
            container,
            text="COLOR ADJUSTMENT",
            bg=PANEL,
            fg=ACCENT,
            font=(FONT, 8, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            container,
            text=layer.name,
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(3, 12))

        controls = {}
        control_settings = {
            "hue_shift": (
                "Hue",
                -180,
                180,
                1,
                1,
                lambda number: "{:+.0f}°".format(number),
            ),
            "saturation": (
                "Saturation",
                0,
                200,
                1,
                100,
                lambda number: "{:.0f}%".format(number * 100),
            ),
            "value": (
                "Value",
                0,
                200,
                1,
                100,
                lambda number: "{:.0f}%".format(number * 100),
            ),
        }
        syncing_controls = [False]
        hsv_properties = tuple(control_settings)
        active_hand_attribute = [None]

        def activate_hand_attribute(event, attribute):
            if event.widget is not controls[attribute]["widget"]:
                return
            active_hand_attribute[0] = attribute
            for name, control in controls.items():
                control["widget"].configure(
                    troughcolor=(
                        ACCENT if name == attribute else PANEL_LIGHT
                    )
                )

        def clear_hand_attribute(event=None):
            if event is not None:
                slider_widgets = {
                    control["widget"]
                    for control in controls.values()
                }
                if event.widget in slider_widgets:
                    return
            active_hand_attribute[0] = None
            for control in controls.values():
                control["widget"].configure(troughcolor=PANEL_LIGHT)

        # A slider stays selected for secondary-hand control until the user
        # clicks another slider or clicks anywhere else in this popup.
        window.bind("<Button-1>", clear_hand_attribute, add="+")

        def property_value(attribute, time):
            return layer.evaluate_property(
                attribute,
                time,
                getattr(layer, attribute),
            )

        def keyframe_times():
            return sorted(
                {
                    keyframe["time"]
                    for attribute in hsv_properties
                    for track in (layer.keyframe_tracks.get(attribute),)
                    if track is not None
                    for keyframe in track.keyframes
                }
            )

        def current_keyframe_count(time):
            return sum(
                1
                for attribute in hsv_properties
                if (
                    layer.keyframe_tracks.get(attribute) is not None
                    and layer.keyframe_tracks[attribute].has_keyframe(time)
                )
            )

        def set_property_keyframe(attribute, time, value):
            track = layer.keyframe_tracks.get(attribute)
            existing = (
                track.get_keyframe(time)
                if track is not None
                else None
            )
            interpolation = (
                existing["interpolation"]
                if existing is not None
                else "linear"
            )
            layer.set_keyframe(
                attribute,
                time,
                value,
                interpolation,
            )

        def add_control(
            label,
            attribute,
            minimum,
            maximum,
            resolution,
            display_scale,
            formatter,
        ):
            row = tk.Frame(container, bg=PANEL)
            row.pack(fill="x", pady=5)

            title_row = tk.Frame(row, bg=PANEL)
            title_row.pack(fill="x")
            tk.Label(
                title_row,
                text="●",
                bg=PANEL,
                fg=LAYER_KEYFRAME_COLORS[attribute],
                font=(FONT, 8, "bold"),
            ).pack(side="left", padx=(0, 5))
            tk.Label(
                title_row,
                text=label,
                bg=PANEL,
                fg=TEXT_DIM,
                font=(FONT, 9, "bold"),
            ).pack(side="left")
            value_label = tk.Label(
                title_row,
                text=formatter(getattr(layer, attribute)),
                bg=PANEL,
                fg=TEXT,
                font=(FONT, 9),
            )
            value_label.pack(side="right")

            initial_value = getattr(layer, attribute) * display_scale
            variable = tk.DoubleVar(master=window, value=initial_value)

            def update(raw_value):
                if syncing_controls[0]:
                    return

                number = float(raw_value)
                value = number / display_scale
                track = layer.keyframe_tracks.get(attribute)
                if track is not None and track.keyframes:
                    current_time = self.timeline.current_time
                    set_property_keyframe(attribute, current_time, value)
                else:
                    setattr(layer, attribute, value)
                value_label.configure(text=formatter(value))
                self.display.set_viewport_time(self.timeline.current_time)
                self._notify_project_modified()
                update_keyframe_status()

            scale = tk.Scale(
                row,
                variable=variable,
                from_=minimum,
                to=maximum,
                resolution=resolution,
                orient=tk.HORIZONTAL,
                showvalue=False,
                width=28,
                sliderlength=34,
                command=update,
                bg=PANEL,
                fg=TEXT_DIM,
                troughcolor=PANEL_LIGHT,
                activebackground=ACCENT,
                highlightthickness=0,
                bd=0,
            )
            scale.pack(fill="x")

            def jump_to_slider_click(event, slider=scale):
                slider.update_idletasks()
                width = max(1, slider.winfo_width())
                slider_length = float(slider.cget("sliderlength"))
                half_slider = slider_length / 2.0
                usable_width = max(1.0, width - slider_length)
                fraction = (event.x - half_slider) / usable_width
                fraction = max(0.0, min(1.0, fraction))
                slider_minimum = float(slider.cget("from"))
                slider_maximum = float(slider.cget("to"))
                slider_resolution = abs(float(slider.cget("resolution")))
                clicked_value = slider_minimum + (
                    slider_maximum - slider_minimum
                ) * fraction
                if slider_resolution > 0:
                    clicked_value = slider_minimum + round(
                        (clicked_value - slider_minimum) / slider_resolution
                    ) * slider_resolution
                clicked_value = max(
                    min(slider_minimum, slider_maximum),
                    min(max(slider_minimum, slider_maximum), clicked_value),
                )
                slider.set(clicked_value)

            scale.bind(
                "<Button-1>",
                jump_to_slider_click,
                add="+",
            )
            scale.bind(
                "<Button-1>",
                lambda event, name=attribute: activate_hand_attribute(
                    event,
                    name,
                ),
                add="+",
            )
            scale.bind(
                "<FocusIn>",
                lambda event, name=attribute: activate_hand_attribute(
                    event,
                    name,
                ),
                add="+",
            )

            def set_hand_raw(raw_value, control_variable=variable):
                syncing_controls[0] = True
                try:
                    control_variable.set(raw_value)
                finally:
                    syncing_controls[0] = False
                update(raw_value)

            def finish_control_edit(event):
                if event.widget == scale:
                    self.timeline._notify_timeline_changed()

            scale.bind(
                "<ButtonRelease-1>",
                finish_control_edit,
            )
            scale.bind(
                "<KeyRelease>",
                finish_control_edit,
            )
            controls[attribute] = {
                "variable": variable,
                "label": value_label,
                "scale": display_scale,
                "formatter": formatter,
                "minimum": minimum,
                "maximum": maximum,
                "set_hand_raw": set_hand_raw,
                "widget": scale,
            }

        for attribute, settings in control_settings.items():
            label, minimum, maximum, resolution, scale, formatter = settings
            add_control(
                label,
                attribute,
                minimum,
                maximum,
                resolution,
                scale,
                formatter,
            )

        tk.Label(
            container,
            text=(
                "Set a keyframe at the playhead. Once a property has a track, "
                "changing it at another time adds or updates a keyframe."
            ),
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8),
            justify="left",
            wraplength=400,
        ).pack(fill="x", pady=(6, 8))

        keyframe_status = tk.Label(
            container,
            text="",
            bg=PANEL_LIGHT,
            fg=TEXT,
            font=(FONT, 9),
            anchor="w",
            padx=9,
            pady=6,
        )
        keyframe_status.pack(fill="x", pady=(0, 8))

        navigation_row = tk.Frame(container, bg=PANEL)
        navigation_row.pack(fill="x", pady=(0, 8))
        previous_button = flat_button(
            navigation_row,
            "Previous Keyframe",
            lambda: move_to_keyframe(previous=True),
        )
        previous_button.configure(font=(FONT, 11, "bold"), padx=18, pady=10)
        previous_button.pack(side="left")
        next_button = flat_button(
            navigation_row,
            "Next Keyframe",
            lambda: move_to_keyframe(previous=False),
        )
        next_button.configure(font=(FONT, 11, "bold"), padx=18, pady=10)
        next_button.pack(side="right")

        button_row = tk.Frame(container, bg=PANEL)
        button_row.pack(fill="x", pady=(4, 0))

        last_playhead_time = [self.timeline.current_time]

        def sync_controls():
            current_time = self.timeline.current_time
            syncing_controls[0] = True
            try:
                for attribute, control in controls.items():
                    value = property_value(attribute, current_time)
                    control["variable"].set(value * control["scale"])
                    control["label"].configure(
                        text=control["formatter"](value)
                    )
            finally:
                syncing_controls[0] = False
            last_playhead_time[0] = current_time
            update_keyframe_status()

        def update_keyframe_status():
            current_time = self.timeline.current_time
            times = keyframe_times()
            current_count = current_keyframe_count(current_time)
            time_label = self.timeline._format_time(
                current_time,
                hundredths=True,
            )
            keyframe_status.configure(
                text="Playhead {}  |  {} keyframe time(s)  |  {} key(s) here".format(
                    time_label,
                    len(times),
                    current_count,
                )
            )
            previous_button.configure(
                state=(
                    tk.NORMAL
                    if any(time < current_time for time in times)
                    else tk.DISABLED
                )
            )
            next_button.configure(
                state=(
                    tk.NORMAL
                    if any(time > current_time for time in times)
                    else tk.DISABLED
                )
            )
            remove_button.configure(
                state=tk.NORMAL if current_count else tk.DISABLED
            )

        def set_hsv_keyframes():
            current_time = self.timeline.current_time
            if current_time != last_playhead_time[0]:
                sync_controls()
            for attribute, control in controls.items():
                value = control["variable"].get() / control["scale"]
                set_property_keyframe(attribute, current_time, value)
            self.display.set_viewport_time(current_time)
            self.timeline._notify_timeline_changed()
            update_keyframe_status()

        def remove_hsv_keyframes():
            current_time = self.timeline.current_time
            removed = False
            for attribute in hsv_properties:
                removed = (
                    layer.remove_keyframe(attribute, current_time)
                    or removed
                )
            if removed:
                self.display.set_viewport_time(current_time)
                sync_controls()
                self.timeline._notify_timeline_changed()

        def move_to_keyframe(previous):
            current_time = self.timeline.current_time
            times = keyframe_times()
            candidates = (
                [time for time in times if time < current_time]
                if previous
                else [time for time in times if time > current_time]
            )
            if candidates:
                target_time = max(candidates) if previous else min(candidates)
                self.timeline.set_current_time(target_time)
                sync_controls()

        def reset_controls():
            current_time = self.timeline.current_time
            for attribute in controls:
                track = layer.keyframe_tracks.get(attribute)
                if track is not None and track.keyframes:
                    set_property_keyframe(
                        attribute,
                        current_time,
                        0.0 if attribute == "hue_shift" else 1.0,
                    )
                else:
                    setattr(
                        layer,
                        attribute,
                        0.0 if attribute == "hue_shift" else 1.0,
                    )
            sync_controls()
            self.display.set_viewport_time(current_time)
            self.timeline._notify_timeline_changed()

        reset_button = flat_button(
            button_row,
            "Reset at Playhead",
            reset_controls,
        )
        reset_button.configure(font=(FONT, 11, "bold"), padx=18, pady=10)
        reset_button.pack(side="left")
        remove_button = flat_button(
            button_row,
            "Remove Keyframe",
            remove_hsv_keyframes,
        )
        remove_button.configure(font=(FONT, 11, "bold"), padx=18, pady=10)
        remove_button.pack(side="left", padx=6)
        set_keyframe_button = flat_button(
            button_row,
            "Set / Update Keyframe",
            set_hsv_keyframes,
            accent=True,
        )
        set_keyframe_button.configure(font=(FONT, 11, "bold"), padx=18, pady=10)
        set_keyframe_button.pack(side="right")

        sync_controls()

        def follow_playhead():
            try:
                if not window.winfo_exists():
                    return
            except tk.TclError:
                return
            if layer not in self.timeline.layers:
                close_window()
                return
            current_time = self.timeline.current_time
            if current_time != last_playhead_time[0]:
                last_playhead_time[0] = current_time
                sync_controls()
            window.after(100, follow_playhead)

        window.after(100, follow_playhead)
        done_button = flat_button(
            button_row,
            "Done",
            lambda: close_window(),
            accent=True,
        )
        done_button.configure(font=(FONT, 11, "bold"), padx=18, pady=10)
        done_button.pack(side="right")

        def set_hand_normalized_value(attribute, normalized_value):
            control = controls[attribute]
            raw_value = control["minimum"] + (
                control["maximum"] - control["minimum"]
            ) * normalized_value
            value = raw_value / control["scale"]
            current_value = property_value(
                attribute,
                self.timeline.current_time,
            )
            if math.isclose(current_value, value, abs_tol=1e-9):
                return False
            control["set_hand_raw"](raw_value)
            return True

        def rotate_hand_value(attribute, rotation_delta):
            control = controls[attribute]
            current_value = property_value(
                attribute,
                self.timeline.current_time,
            )
            raw_value = current_value * control["scale"]
            raw_value += (
                rotation_delta
                * (control["maximum"] - control["minimum"])
                / 360.0
            )
            raw_value = max(
                control["minimum"],
                min(control["maximum"], raw_value),
            )
            return set_hand_normalized_value(
                attribute,
                (raw_value - control["minimum"])
                / (control["maximum"] - control["minimum"]),
            )

        def toggle_hand_keyframe(attribute):
            current_time = self.timeline.current_time
            if not layer.remove_keyframe(attribute, current_time):
                set_property_keyframe(
                    attribute,
                    current_time,
                    property_value(attribute, current_time),
                )
            sync_controls()
            self.display.set_viewport_time(current_time)
            self._notify_project_modified()
            self.timeline._notify_timeline_changed()

        hand_target = {
            "owner": window,
            "get_active_property": lambda: active_hand_attribute[0],
            "set_normalized_value": set_hand_normalized_value,
            "rotate_value": rotate_hand_value,
            "toggle_keyframe": toggle_hand_keyframe,
        }
        self.hsv_windows[layer] = window
        self._hsv_hand_targets[layer] = hand_target

        def close_window():
            if self.hsv_windows.get(layer) is window:
                del self.hsv_windows[layer]
                self._hsv_hand_targets.pop(layer, None)
            if self._active_hand_effect_target is hand_target:
                self._set_active_hand_effect_target(None)
            window.destroy()

        window.protocol("WM_DELETE_WINDOW", close_window)
        self._set_active_hand_effect_target(hand_target)

    def _open_scene_separation(self):
        selected_clip = self.timeline.selected_clip
        if selected_clip is None:
            return

        selected_layer = self.timeline.selected_clip_layer
        original_layer_name = (
            selected_layer.name
            if selected_layer is not None
            else "Layer"
        )

        source_layer_state = self._capture_scene_separation_layer_state(
            selected_layer
        )
        window = SceneSeparationWindow(
            self,
            selected_clip,
            self.timeline.current_time,
            original_layer_name,
            on_add_layers=lambda layers: self._add_scene_separation_layers(
                selected_clip,
                layers,
                source_layer_state,
            ),
        )
        self.scene_separation_windows.append(window)

        def close_scene_separation():
            if window in self.scene_separation_windows:
                self.scene_separation_windows.remove(window)
            window._close()

        window.protocol("WM_DELETE_WINDOW", close_scene_separation)

    @staticmethod
    def _capture_scene_separation_layer_state(layer):
        if layer is None:
            return None
        return {
            "visible": bool(layer.visible),
            "x": layer.x,
            "y": layer.y,
            "scale": layer.scale,
            "opacity": layer.opacity,
            "hue_shift": layer.hue_shift,
            "saturation": layer.saturation,
            "value": layer.value,
            "keyframes": {
                name: track.to_dict()
                for name, track in layer.keyframe_tracks.items()
            },
        }

    def _add_scene_separation_layers(
        self, source_clip, exported_layers, source_layer_state=None
    ):
        for layer_name, image_path in exported_layers:
            layer = Layer(layer_name)
            if source_layer_state is not None:
                layer.visible = source_layer_state["visible"]
                layer.x = source_layer_state["x"]
                layer.y = source_layer_state["y"]
                layer.scale = source_layer_state["scale"]
                layer.opacity = source_layer_state["opacity"]
                layer.hue_shift = source_layer_state["hue_shift"]
                layer.saturation = source_layer_state["saturation"]
                layer.value = source_layer_state["value"]
                layer.keyframe_tracks = {
                    name: KeyframeTrack.from_dict(track_data)
                    for name, track_data in source_layer_state["keyframes"].items()
                }
            segment_clip = MediaClip(
                image_path,
                start_time=source_clip.start_time,
                duration=source_clip.duration,
                source_start_time=0.0,
            )
            layer.add_clip(segment_clip)
            self.timeline.layers.insert(0, layer)

        if exported_layers:
            self.timeline.timeline_duration = max(
                self.timeline.timeline_duration,
                source_clip.end_time,
            )
            self.timeline.redraw()
            self.timeline._notify_timeline_changed()
            self._on_timeline_changed()

    # ======================================================
    # TIMELINE ARRANGEMENT CHANGED
    # ======================================================

    def _on_timeline_changed(
        self
    ):

        selected_clip = self.timeline.selected_clip
        self.display.selected_particle_clip = (
            selected_clip
            if (
                selected_clip is not None
                and selected_clip.media_type == "particles"
            )
            else None
        )
        self.display.set_viewport_layers(
            self.timeline.layers
        )

        self.display.set_viewport_time(
            self.timeline.current_time
        )

        self.layer_effects.set_layer(
            self.timeline.selected_layer
        )
        self._notify_project_modified()