import copy
import math
import os
import queue
import threading
import tkinter as tk
import zipfile
from tkinter import filedialog, messagebox, ttk

import cv2
from settings import (
    BG,
    PANEL,
    PANEL_LIGHT,
    BORDER,
    TEXT,
    TEXT_DIM,
    ACCENT,
    ACCENT_HOVER,
    ACCENT_SOFT,
    SUCCESS,
    FONT,
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    configure_ttk
)
from camera_manager import CameraManager
from hand_tracker import HandTracker, HandMouseController
from secondary_tracker import SecondaryTracker
from workspace import Workspace
from editor_controller import EditorController
from gesture_controller import GestureController
from effect_hand_controller import (
    EffectHandController,
    HandLandmarkSmoother,
)
from project_file import load_project_file, save_project_file
from scene_separation import get_scene_separation_cache_root
from exporter import (
    VIDEO_CODECS,
    ExportCancelled,
    available_video_encoders,
    export_frame_image,
    export_video as export_project_video,
)

# ============================================================
# MAIN APPLICATION
# ============================================================

class CameraViewerApp:

    def __init__(self, root, viewport_resolution=(1920, 1080)):

        self.root = root
        self._closing = False
        self._update_frame_job = None
        self.pinch_drag_allowed = False
        self.hand_control_paused = False
        self.normal_hand = "Left"
        self.effect_hand = "Right"
        self.latest_hand_position = None
        self.last_frame_size = None
        self.hand_settings_window = None
        self._notification_label = None
        self._notification_job = None
        self.project_path = None
        self.project_dirty = False
        self._loading_project = False
        self.export_thread = None
        self.export_cancel_event = None
        self.export_message_queue = queue.Queue()
        self.export_progress_window = None
        self.export_progress_label = None
        self.export_progressbar = None
        self.export_cancel_button = None

        self.root.title(
            "Project Monday"
        )

        self.root.geometry(
            f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}"
        )

        self.root.minsize(
            900,
            600
        )

        self.root.configure(
            bg=BG
        )

        configure_ttk(self.root)

        # --------------------------------
        # Camera
        # --------------------------------

        self.camera_manager = CameraManager()

        self.hand_tracker = HandTracker(
            swap_handedness=True,
            handedness=self.normal_hand,
        )
        self.secondary_tracker = SecondaryTracker(
            swap_handedness=True,
            handedness=self.effect_hand,
        )

        self.gesture_controller = GestureController()

        self.effect_hand_controller = EffectHandController()
        self.right_hand_smoother = HandLandmarkSmoother(alpha=0.35)

        self.hand_mouse = HandMouseController(smoothing=0.45)

        self.camera_list = (
            self.camera_manager.find_available_cameras()
        )

        if not self.camera_list:
            self.camera_list = [0]

        self.selected_camera = tk.IntVar(
            value=self.camera_list[0]
        )

        # --------------------------------
        # UI
        # --------------------------------

        self.create_menu()

        self.workspace = Workspace(
            self.root,
            on_status=self.set_status,
            on_hand_control_toggle=self.toggle_hand_control,
            on_calibrate=self.open_hand_control_settings,
            on_swap_hands=self.swap_hand_roles,
            viewport_resolution=viewport_resolution,
            on_project_modified=self._mark_project_dirty,
        )

        self.editor = EditorController(
            self.workspace
        )
        self.root.bind_all(
            "<Delete>",
            self._delete_selected_from_keyboard
        )
        self.root.bind_all(
            "<BackSpace>",
            self._delete_selected_from_keyboard
        )
        self.root.bind_all(
            "<Control-z>",
            self._undo_from_keyboard
        )
        self.root.bind_all(
            "<Control-y>",
            self._redo_from_keyboard
        )
        self.root.bind_all(
            "<Control-c>",
            self._copy_selected_from_keyboard
        )
        self.root.bind_all(
            "<Control-v>",
            self._paste_from_keyboard
        )
        self.root.bind_all(
            "<Control-Shift-Z>",
            self._redo_from_keyboard
        )
        self.root.bind_all(
            "<F8>",
            self._toggle_hand_control_from_keyboard
        )
        self.root.bind_all(
            "<KeyRelease-space>",
            self._toggle_playback_from_keyboard
        )
        self.root.bind_all(
            "<Control-n>",
            self._new_project_from_keyboard
        )
        self.root.bind_all(
            "<Control-o>",
            self._open_project_from_keyboard
        )
        self.root.bind_all(
            "<Control-s>",
            self._save_project_from_keyboard
        )
        self.root.bind_all(
            "<Control-Shift-S>",
            self._save_project_as_from_keyboard
        )

        self.workspace.pack(
            fill="both",
            expand=True
        )

        self.create_status_bar()
        self._update_project_title()

        # --------------------------------
        # Start camera
        # --------------------------------

        self.change_camera()

        # --------------------------------
        # Cleanup
        # --------------------------------

        self.root.protocol(
            "WM_DELETE_WINDOW",
            self.on_close
        )

        self.update_frame()

    def _delete_selected_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None

        self.editor.delete_selected()
        return "break"

    def _undo_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None

        self.workspace.timeline.undo()
        return "break"

    def _redo_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None

        self.workspace.timeline.redo()
        return "break"

    def _copy_selected_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None

        if self.editor.copy_selected() is None:
            self.set_status("Select a clip to copy")
        return "break"

    def _paste_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None

        timeline = self.workspace.timeline
        position = timeline.last_mouse_timeline_position
        if position is None:
            layer = timeline.selected_layer
            if layer not in timeline.layers:
                self.set_status("Select a timeline layer to paste into")
                return "break"
            layer_index = timeline.layers.index(layer)
            position = (
                timeline.current_time * timeline.pixels_per_second,
                timeline.RULER_HEIGHT
                + layer_index * timeline.TRACK_HEIGHT
                + timeline.CLIP_TOP_PADDING
                + 1
            )

        self.editor.paste_at_position(*position)
        return "break"

    def _toggle_hand_control_from_keyboard(self, event):
        self.toggle_hand_control()
        return "break"

    def swap_hand_roles(self):
        if self.hand_mouse.is_mouse_down:
            self.hand_mouse.mouse_up()
        self.hand_tracker.cancel_pinch()
        self.gesture_controller.reset_tool_gesture()
        self.effect_hand_controller.reset()
        self.right_hand_smoother.reset()
        self.secondary_tracker.set_active(False)
        self.workspace.update_effect_hand_controls(None)
        self.pinch_drag_allowed = False

        self.normal_hand, self.effect_hand = (
            self.effect_hand,
            self.normal_hand,
        )
        self.hand_tracker.set_handedness(self.normal_hand)
        self.secondary_tracker.set_handedness(self.effect_hand)
        self.workspace.layer_effects.set_hand_roles(
            self.normal_hand,
            self.effect_hand,
        )
        self.set_status(
            "Hand roles swapped: {} = normal controls, {} = effects".format(
                self.normal_hand,
                self.effect_hand,
            )
        )

    def toggle_hand_control(self):
        self.set_hand_control_paused(not self.hand_control_paused)

    def set_hand_control_paused(self, paused):
        paused = bool(paused)
        if paused == self.hand_control_paused:
            return

        self.hand_control_paused = paused
        if paused:
            self.hand_mouse.disable()
            self.hand_tracker.cancel_pinch()
            self.gesture_controller.reset_tool_gesture()
            self.effect_hand_controller.reset()
            self.right_hand_smoother.reset()
            self.workspace.update_effect_hand_controls(None)
            self.pinch_drag_allowed = False
        else:
            self.hand_mouse.enable()

        self.workspace.timeline.set_hand_control_paused(paused)
        self.set_status(
            "Hand control paused" if paused else "Hand control resumed"
        )

    def open_hand_control_settings(self):
        if (
            self.hand_settings_window is not None
            and self.hand_settings_window.winfo_exists()
        ):
            self.hand_settings_window.lift()
            return

        previously_paused = self.hand_control_paused
        self.set_hand_control_paused(True)
        window = tk.Toplevel(self.root)
        self.hand_settings_window = window
        window.title("Hand Control Calibration")
        window.geometry("480x460")
        window.transient(self.root)
        window.configure(bg=PANEL)

        title = tk.Label(
            window,
            text="Hand Control Settings",
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 13, "bold")
        )
        title.pack(anchor="w", padx=18, pady=(16, 8))

        settings_frame = tk.Frame(window, bg=PANEL)
        settings_frame.pack(fill="both", expand=True)
        self._hand_settings_vars = []

        def add_scale(row, label, lower, upper, value, formatter, callback):
            tk.Label(
                settings_frame,
                text=label,
                bg=PANEL,
                fg=TEXT_DIM,
                font=(FONT, 9)
            ).grid(row=row, column=0, sticky="w", padx=(18, 8), pady=6)
            value_label = tk.Label(
                settings_frame,
                text=formatter(value),
                bg=PANEL,
                fg=TEXT,
                font=(FONT, 9)
            )
            value_label.grid(row=row, column=2, sticky="e", padx=(8, 18))
            variable = tk.DoubleVar(master=window, value=value)
            self._hand_settings_vars.append(variable)

            def update(raw_value):
                number = float(raw_value)
                value_label.configure(text=formatter(number))
                callback(number)

            ttk.Scale(
                settings_frame,
                from_=lower,
                to=upper,
                variable=variable,
                command=update
            ).grid(row=row, column=1, sticky="ew", padx=8)

        settings_frame.grid_columnconfigure(1, weight=1)
        add_scale(
            1, "Cursor sensitivity", 0.5, 2.0,
            self.hand_mouse.sensitivity, lambda value: f"{value:.2f}x",
            self.hand_mouse.set_sensitivity
        )
        add_scale(
            2, "Cursor smoothing", 0.0, 1.0,
            self.hand_mouse.smoothing, lambda value: f"{value:.2f}",
            self.hand_mouse.set_smoothing
        )
        add_scale(
            3, "Pinch sensitivity", 0.6, 1.4,
            self.hand_tracker.pinch_sensitivity, lambda value: f"{value:.2f}x",
            self.hand_tracker.set_pinch_sensitivity
        )
        add_scale(
            4, "Drag movement threshold", 6.0, 40.0,
            self.hand_tracker.drag_movement_threshold,
            lambda value: f"{value:.0f} px",
            self.hand_tracker.set_drag_movement_threshold
        )

        calibration_label = tk.Label(
            settings_frame,
            text=(
                "Move your hand to the comfortable upper-left edge "
                "of your camera area."
            ),
            bg=PANEL,
            fg=TEXT_DIM,
            justify="left",
            wraplength=420,
            font=(FONT, 9)
        )
        calibration_label.grid(
            row=5,
            column=0,
            columnspan=3,
            sticky="w",
            padx=18,
            pady=(16, 8)
        )
        capture_state = {"points": [], "finished": False}
        capture_button = tk.Button(
            settings_frame,
            text="Capture upper-left",
            bg=ACCENT,
            fg=BG,
            activebackground=ACCENT_HOVER,
            activeforeground=BG,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=(FONT, 9, "bold"),
            padx=12,
            pady=8
        )
        capture_button.grid(
            row=6,
            column=0,
            columnspan=3,
            sticky="ew",
            padx=18,
            pady=4
        )

        def close_settings():
            if not capture_state["finished"]:
                capture_state["finished"] = True
                self.hand_settings_window = None
                self.set_hand_control_paused(previously_paused)
                window.destroy()

        def capture_position():
            position = self.latest_hand_position
            frame_size = self.last_frame_size
            if position is None or frame_size is None:
                calibration_label.configure(
                    text="No hand detected. Show your hand to the camera and try again."
                )
                return

            capture_state["points"].append(position)
            if len(capture_state["points"]) == 1:
                calibration_label.configure(
                    text=(
                        "Now move to the comfortable lower-right edge "
                        "and capture again."
                    )
                )
                capture_button.configure(text="Capture lower-right")
                return

            first, second = capture_state["points"]
            if not self.hand_mouse.set_calibration_bounds(
                first,
                second,
                frame_size[0],
                frame_size[1]
            ):
                capture_state["points"].pop()
                calibration_label.configure(
                    text=(
                        "The points were too close together. Move farther "
                        "apart and capture the lower-right point again."
                    )
                )
                return

            capture_state["finished"] = True
            self.hand_settings_window = None
            self.set_hand_control_paused(previously_paused)
            self.set_status("Cursor area calibrated")
            window.destroy()

        capture_button.configure(command=capture_position)
        window.protocol("WM_DELETE_WINDOW", close_settings)
        window.bind("<Escape>", lambda event: close_settings())
        window.grab_set()

    def _toggle_playback_from_keyboard(self, event):
        focused_widget = self.root.focus_get()
        if self._is_text_entry_focused() or isinstance(
            focused_widget,
            (tk.Button, ttk.Button)
        ):
            return None

        self.workspace.timeline.toggle_playback()
        return "break"

    def _is_text_entry_focused(self):
        focused_widget = self.root.focus_get()
        return isinstance(
            focused_widget,
            (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox)
        )

    # ========================================================
    # MENU
    # ========================================================

    def create_menu(self):

        menu_frame = tk.Frame(
            self.root,
            bg=PANEL,
            height=70,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        menu_frame.pack(fill="x")
        menu_frame.pack_propagate(False)

        brand = tk.Frame(menu_frame, bg=PANEL)
        brand.pack(side="left", padx=(18, 15), fill="y")

        tk.Label(
            brand,
            text="M",
            bg=ACCENT,
            fg=BG,
            width=2,
            height=1,
            font=(FONT, 15, "bold")
        ).pack(side="left", padx=(0, 11), pady=15)

        brand_text = tk.Frame(brand, bg=PANEL)
        brand_text.pack(side="left", fill="y")
        tk.Label(
            brand_text,
            text="MONDAY",
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 14, "bold")
        ).pack(anchor="w", pady=(13, 0))
        tk.Label(
            brand_text,
            text="VIDEO STUDIO",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 7, "bold")
        ).pack(anchor="w", pady=(0, 12))

        separator = tk.Frame(menu_frame, bg=BORDER, width=1)
        separator.pack(side="left", fill="y", pady=14)

        project_menu_button = tk.Menubutton(
            menu_frame,
            text="Project",
            bg=PANEL,
            fg=TEXT,
            activebackground=PANEL_LIGHT,
            activeforeground=TEXT,
            font=(FONT, 9, "bold"),
            relief="flat",
            cursor="hand2",
        )
        project_menu = tk.Menu(project_menu_button, tearoff=False)
        project_menu.add_command(
            label="New Project",
            accelerator="Ctrl+N",
            command=self.new_project,
        )
        project_menu.add_command(
            label="Open Project...",
            accelerator="Ctrl+O",
            command=self.open_project,
        )
        project_menu.add_separator()
        project_menu.add_command(
            label="Save Project",
            accelerator="Ctrl+S",
            command=self.save_project,
        )
        project_menu.add_command(
            label="Save Project As...",
            accelerator="Ctrl+Shift+S",
            command=self.save_project_as,
        )
        project_menu.add_separator()
        project_menu.add_command(
            label="Export Video...",
            command=self.export_video,
        )
        project_menu_button.configure(menu=project_menu)
        project_menu_button.pack(side="left", padx=12)

        tk.Label(
            menu_frame,
            text="GESTURE EDITOR",
            bg=ACCENT_SOFT,
            fg=ACCENT,
            font=(FONT, 8, "bold"),
            padx=11,
            pady=6
        ).pack(side="left", padx=18)

        camera_frame = tk.Frame(menu_frame, bg=PANEL_LIGHT)
        camera_frame.pack(side="right", padx=18, pady=14)

        tk.Label(
            camera_frame,
            text="CAMERA",
            bg=PANEL_LIGHT,
            fg=TEXT_DIM,
            font=(FONT, 8, "bold")
        ).pack(side="left", padx=(10, 7), pady=5)

        self.camera_dropdown = ttk.Combobox(
            camera_frame, textvariable=self.selected_camera,
            values=self.camera_list, state="readonly", width=7
        )
        self.camera_dropdown.pack(side="left", padx=(0, 7), pady=4)
        self.camera_dropdown.bind("<<ComboboxSelected>>", self.change_camera)

    def _mark_project_dirty(self):
        if self._loading_project or self.project_dirty:
            return
        self.project_dirty = True
        self._update_project_title()

    def _update_project_title(self):
        project_name = (
            os.path.basename(self.project_path)
            if self.project_path
            else "Untitled"
        )
        dirty_marker = "*" if self.project_dirty else ""
        self.root.title(
            "Project Monday - {}{}".format(project_name, dirty_marker)
        )

    def _new_project_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None
        self.new_project()
        return "break"

    def _open_project_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None
        self.open_project()
        return "break"

    def _save_project_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None
        self.save_project()
        return "break"

    def _save_project_as_from_keyboard(self, event):
        if self._is_text_entry_focused():
            return None
        self.save_project_as()
        return "break"

    def _confirm_project_transition(self):
        if not self.project_dirty:
            return True

        save_changes = messagebox.askyesnocancel(
            "Unsaved Project Changes",
            "Save changes to this project before continuing?",
            parent=self.root,
        )
        if save_changes is None:
            return False
        if save_changes:
            return self.save_project()
        return True

    def new_project(self):
        if not self._confirm_project_transition():
            return False

        state = {
            "assets": [],
            "layers": [
                {
                    "name": name,
                    "visible": True,
                    "x": 0,
                    "y": 0,
                    "scale": 1.0,
                    "opacity": 1.0,
                    "clips": [],
                }
                for name in ("Background", "Midground", "Foreground")
            ],
            "timeline": {
                "duration": 60.0,
                "current_time": 0.0,
                "pixels_per_second": 70.0,
                "viewport_resolution": list(
                    self.workspace.display.viewport_resolution
                ),
            },
        }
        self._loading_project = True
        try:
            self.workspace.load_project_state(state)
        except (OSError, ValueError, TypeError) as error:
            messagebox.showerror(
                "Could Not Create Project",
                str(error),
                parent=self.root,
            )
            return False
        finally:
            self._loading_project = False

        self.project_path = None
        self.project_dirty = False
        self._update_project_title()
        self.set_status("New project")
        return True

    def open_project(self):
        project_path = filedialog.askopenfilename(
            title="Open Project",
            filetypes=(
                ("Project Monday Project", "*.monday"),
                ("All Files", "*.*"),
            ),
            parent=self.root,
        )
        if not project_path:
            return False
        if not self._confirm_project_transition():
            return False

        try:
            state = load_project_file(
                project_path,
                get_scene_separation_cache_root(),
            )
            self._loading_project = True
            self.workspace.load_project_state(state)
        except (
            OSError,
            ValueError,
            TypeError,
            cv2.error,
            zipfile.BadZipFile,
        ) as error:
            messagebox.showerror(
                "Could Not Open Project",
                str(error),
                parent=self.root,
            )
            return False
        finally:
            self._loading_project = False

        self.project_path = project_path
        self.project_dirty = False
        self._update_project_title()
        self.set_status("Opened project: {}".format(os.path.basename(project_path)))
        return True

    def save_project(self):
        if self.project_path is None:
            return self.save_project_as()
        return self._save_project_to_path(self.project_path)

    def save_project_as(self):
        project_path = filedialog.asksaveasfilename(
            title="Save Project As",
            defaultextension=".monday",
            filetypes=(
                ("Project Monday Project", "*.monday"),
                ("All Files", "*.*"),
            ),
            parent=self.root,
        )
        if not project_path:
            return False
        if not project_path.lower().endswith(".monday"):
            project_path += ".monday"
        return self._save_project_to_path(project_path)

    def _save_project_to_path(self, project_path):
        try:
            save_project_file(
                project_path,
                self.workspace.get_project_state(),
                get_scene_separation_cache_root(),
            )
        except (OSError, ValueError, TypeError) as error:
            messagebox.showerror(
                "Could Not Save Project",
                str(error),
                parent=self.root,
            )
            return False

        self.project_path = project_path
        self.project_dirty = False
        self._update_project_title()
        self.set_status("Saved project: {}".format(os.path.basename(project_path)))
        return True

    def _choose_export_settings(self):
        try:
            installed_encoders = available_video_encoders()
        except (OSError, RuntimeError) as error:
            messagebox.showerror(
                "Could Not Load Video Encoders",
                str(error),
                parent=self.root,
            )
            return None

        available_codecs = [
            codec
            for codec, options in VIDEO_CODECS.items()
            if any(encoder in installed_encoders for encoder in options["encoders"])
        ]
        if not available_codecs:
            messagebox.showerror(
                "No Video Encoders Available",
                "The installed FFmpeg build does not provide a supported video encoder.",
                parent=self.root,
            )
            return None

        project_width, project_height = self.workspace.display.viewport_resolution
        dialog = tk.Toplevel(self.root)
        dialog.title("Export Settings")
        dialog.geometry("560x650")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.configure(bg=BG)

        container = tk.Frame(dialog, bg=PANEL, padx=20, pady=16)
        container.pack(fill="both", expand=True, padx=12, pady=12)

        tk.Label(
            container,
            text="EXPORT SETTINGS",
            bg=PANEL,
            fg=ACCENT,
            font=(FONT, 9, "bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        mode_var = tk.StringVar(master=dialog, value="Video")
        resolution_var = tk.StringVar(master=dialog, value="Project")
        width_var = tk.StringVar(master=dialog, value=str(project_width))
        height_var = tk.StringVar(master=dialog, value=str(project_height))
        fps_var = tk.StringVar(master=dialog, value="30")
        codec_var = tk.StringVar(
            master=dialog,
            value=(
                "H.264 (MP4)"
                if "H.264 (MP4)" in available_codecs
                else available_codecs[0]
            ),
        )
        encoder_var = tk.StringVar(master=dialog)
        profile_var = tk.StringVar(master=dialog)
        rate_control_var = tk.StringVar(master=dialog, value="Constant Quality")
        quality_var = tk.IntVar(master=dialog, value=75)
        bitrate_var = tk.StringVar(master=dialog, value="8000")
        image_format_var = tk.StringVar(master=dialog, value="PNG")

        def add_row(row, label, widget):
            tk.Label(
                container,
                text=label,
                bg=PANEL,
                fg=TEXT_DIM,
                font=(FONT, 9),
                anchor="w",
            ).grid(row=row, column=0, sticky="w", pady=5, padx=(0, 16))
            widget.grid(row=row, column=1, sticky="ew", pady=5)

        def combo(variable, values, state="readonly"):
            return ttk.Combobox(
                container,
                textvariable=variable,
                values=values,
                state=state,
            )

        mode_box = combo(mode_var, ("Video", "Single Frame Image"))
        add_row(1, "Export", mode_box)

        resolution_box = combo(
            resolution_var,
            ("Project", "HD 720p", "Full HD 1080p", "QHD 1440p", "UHD 4K", "Custom"),
        )
        add_row(2, "Resolution", resolution_box)

        dimensions = tk.Frame(container, bg=PANEL)
        tk.Label(
            dimensions,
            text="Width",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 9),
        ).pack(side="left", padx=(0, 5))
        width_entry = ttk.Entry(dimensions, textvariable=width_var, width=9)
        width_entry.pack(side="left")
        tk.Label(
            dimensions,
            text="Height",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 9),
        ).pack(side="left", padx=(14, 5))
        height_entry = ttk.Entry(dimensions, textvariable=height_var, width=9)
        height_entry.pack(side="left")
        dimensions.grid(row=3, column=1, sticky="w", pady=5)
        dimensions_label = tk.Label(
            container,
            text="Dimensions",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 9),
            anchor="w",
        )
        dimensions_label.grid(row=3, column=0, sticky="w", pady=5, padx=(0, 16))

        fps_box = combo(fps_var, ("24", "25", "30", "50", "60"), state="normal")
        add_row(4, "Frame rate (FPS)", fps_box)

        codec_box = combo(codec_var, available_codecs)
        add_row(5, "Codec", codec_box)
        encoder_box = combo(encoder_var, ())
        add_row(6, "Encoder", encoder_box)
        profile_box = combo(profile_var, ())
        add_row(7, "Encoding profile", profile_box)

        rate_control_box = combo(
            rate_control_var,
            ("Constant Quality", "Constant Bitrate"),
        )
        add_row(8, "Rate control", rate_control_box)

        quality_frame = tk.Frame(container, bg=PANEL)
        quality_label = tk.Label(
            quality_frame,
            text="75",
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 9),
            width=4,
        )
        quality_label.pack(side="right")
        quality_scale = ttk.Scale(
            quality_frame,
            from_=1,
            to=100,
            variable=quality_var,
            command=lambda value: (
                quality_var.set(round(float(value))),
                quality_label.configure(text=str(round(float(value)))),
            ),
        )
        quality_scale.pack(side="left", fill="x", expand=True)
        add_row(9, "Export quality", quality_frame)

        bitrate_box = ttk.Entry(container, textvariable=bitrate_var)
        add_row(10, "Target bitrate (kbps)", bitrate_box)
        image_format_box = combo(image_format_var, ("PNG", "JPEG"))
        add_row(11, "Image format", image_format_box)

        error_label = tk.Label(
            container,
            text="",
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 8),
            anchor="w",
            justify="left",
        )
        error_label.grid(row=12, column=0, columnspan=2, sticky="w", pady=(5, 0))
        container.grid_columnconfigure(1, weight=1)
        result = [None]

        presets = {
            "Project": (project_width, project_height),
            "HD 720p": (1280, 720),
            "Full HD 1080p": (1920, 1080),
            "QHD 1440p": (2560, 1440),
            "UHD 4K": (3840, 2160),
            "Custom": None,
        }

        def update_resolution(_event=None):
            preset = presets[resolution_var.get()]
            if preset is None:
                width_entry.configure(state="normal")
                height_entry.configure(state="normal")
            else:
                width_var.set(str(preset[0]))
                height_var.set(str(preset[1]))
                width_entry.configure(state="readonly")
                height_entry.configure(state="readonly")

        def update_codec(_event=None):
            codec = codec_var.get()
            encoders = [
                encoder
                for encoder in VIDEO_CODECS[codec]["encoders"]
                if encoder in installed_encoders
            ]
            encoder_var.set(encoders[0])
            encoder_box.configure(values=encoders)
            profiles = VIDEO_CODECS[codec]["profiles"]
            profile_var.set(profiles[0] if codec != "H.264 (MP4)" else "high")
            profile_box.configure(values=profiles)

        video_controls = (
            fps_box,
            codec_box,
            encoder_box,
            profile_box,
            rate_control_box,
            quality_scale,
            bitrate_box,
        )

        def update_mode(_event=None):
            is_video = mode_var.get() == "Video"
            for widget in video_controls:
                widget.configure(state="normal" if is_video else "disabled")
            image_format_box.configure(
                state="readonly" if not is_video else "disabled"
            )
            quality_scale.configure(
                state=(
                    "normal"
                    if is_video and rate_control_var.get() == "Constant Quality"
                    else "disabled"
                )
            )
            bitrate_state = (
                "normal"
                if is_video and rate_control_var.get() == "Constant Bitrate"
                else "disabled"
            )
            bitrate_box.configure(state=bitrate_state)

        def accept():
            try:
                width = int(width_var.get())
                height = int(height_var.get())
                if not (320 <= width <= 16384 and 240 <= height <= 16384):
                    raise ValueError("Use a width from 320-16384 and height from 240-16384.")
                if mode_var.get() == "Video":
                    fps = float(fps_var.get())
                    if not math.isfinite(fps) or not 1 <= fps <= 240:
                        raise ValueError("Frame rate must be between 1 and 240 FPS.")
                    bitrate = int(bitrate_var.get())
                    if not 100 <= bitrate <= 50000:
                        raise ValueError("Target bitrate must be between 100 and 50000 kbps.")
                    if width % 2 or height % 2:
                        raise ValueError("Video width and height must be even numbers.")
                else:
                    fps = 30
                    bitrate = 8000
            except ValueError as error:
                error_label.configure(text=str(error))
                return

            result[0] = {
                "mode": mode_var.get(),
                "resolution": (width, height),
                "fps": fps,
                "codec": codec_var.get(),
                "encoder": encoder_var.get(),
                "profile": profile_var.get(),
                "rate_control": (
                    "quality"
                    if rate_control_var.get() == "Constant Quality"
                    else "bitrate"
                ),
                "quality": quality_var.get(),
                "bitrate_kbps": bitrate,
                "image_format": image_format_var.get(),
            }
            dialog.destroy()

        resolution_box.bind("<<ComboboxSelected>>", update_resolution)
        codec_box.bind("<<ComboboxSelected>>", update_codec)
        mode_box.bind("<<ComboboxSelected>>", update_mode)
        rate_control_box.bind("<<ComboboxSelected>>", update_mode)
        update_codec()
        update_resolution()
        update_mode()

        buttons = tk.Frame(container, bg=PANEL)
        buttons.grid(row=13, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        tk.Button(
            buttons,
            text="Cancel",
            command=dialog.destroy,
            bg=PANEL_LIGHT,
            fg=TEXT,
            activebackground=PANEL,
            activeforeground=TEXT,
            relief="flat",
        ).pack(side="left")
        tk.Button(
            buttons,
            text="Continue",
            command=accept,
            bg=ACCENT,
            fg=TEXT,
            activebackground=ACCENT_HOVER,
            activeforeground=TEXT,
            relief="flat",
        ).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.grab_set()
        dialog.wait_window()
        return result[0]

    def export_video(self):
        if self.export_thread is not None and self.export_thread.is_alive():
            self.set_status("A video export is already running")
            return False

        layers = self.workspace.timeline.layers
        if not any(layer.clips for layer in layers):
            messagebox.showerror(
                "Could Not Export Video",
                "Add at least one clip to the timeline before exporting.",
                parent=self.root,
            )
            return False

        settings = self._choose_export_settings()
        if settings is None:
            return False

        if settings["mode"] == "Single Frame Image":
            image_format = settings["image_format"]
            extension = ".png" if image_format == "PNG" else ".jpg"
            destination = filedialog.asksaveasfilename(
                title="Export Playhead Frame",
                defaultextension=extension,
                filetypes=(
                    ("PNG Image", "*.png"),
                    ("JPEG Image", "*.jpg *.jpeg"),
                ),
                parent=self.root,
            )
            if not destination:
                return False
            if os.path.splitext(destination)[1].lower() not in (
                (".png",) if image_format == "PNG" else (".jpg", ".jpeg")
            ):
                destination = os.path.splitext(destination)[0] + extension
            try:
                export_frame_image(
                    copy.deepcopy(layers),
                    self.workspace.timeline.current_time,
                    settings["resolution"],
                    destination,
                    image_format,
                )
            except (OSError, ValueError, RuntimeError, cv2.error) as error:
                messagebox.showerror(
                    "Could Not Export Image",
                    str(error),
                    parent=self.root,
                )
                return False
            self.set_status("Exported playhead frame: {}".format(os.path.basename(destination)))
            messagebox.showinfo(
                "Frame Export Complete",
                "Saved {}".format(os.path.basename(destination)),
                parent=self.root,
            )
            return True

        extension = VIDEO_CODECS[settings["codec"]]["extension"]
        destination = filedialog.asksaveasfilename(
            title="Export Video",
            defaultextension=extension,
            filetypes=((settings["codec"], "*" + extension),),
            parent=self.root,
        )
        if not destination:
            return False
        if os.path.splitext(destination)[1].lower() != extension:
            destination = os.path.splitext(destination)[0] + extension

        layers_snapshot = copy.deepcopy(layers)
        resolution = settings["resolution"]
        self.export_cancel_event = threading.Event()
        self.export_message_queue = queue.Queue()

        window = tk.Toplevel(self.root)
        window.title("Exporting Video")
        window.geometry("380x130")
        window.resizable(False, False)
        window.transient(self.root)
        window.protocol("WM_DELETE_WINDOW", self._cancel_video_export)
        window.configure(bg=BG)

        self.export_progress_label = tk.Label(
            window,
            text="Preparing export...",
            bg=BG,
            fg=TEXT,
            font=(FONT, 9),
        )
        self.export_progress_label.pack(fill="x", padx=16, pady=(16, 8))
        self.export_progressbar = ttk.Progressbar(
            window,
            mode="determinate",
            maximum=1,
        )
        self.export_progressbar.pack(fill="x", padx=16, pady=4)
        self.export_cancel_button = tk.Button(
            window,
            text="Cancel",
            command=self._cancel_video_export,
            bg=PANEL_LIGHT,
            fg=TEXT,
            activebackground=PANEL,
            activeforeground=TEXT,
            relief="flat",
        )
        self.export_cancel_button.pack(pady=(8, 12))
        self.export_progress_window = window

        cancel_event = self.export_cancel_event
        message_queue = self.export_message_queue

        def run_export():
            try:
                frame_count = export_project_video(
                    layers_snapshot,
                    resolution,
                    destination,
                    fps=settings["fps"],
                    codec=settings["codec"],
                    encoder=settings["encoder"],
                    profile=settings["profile"],
                    rate_control=settings["rate_control"],
                    quality=settings["quality"],
                    bitrate_kbps=settings["bitrate_kbps"],
                    on_progress=lambda complete, total: message_queue.put(
                        ("progress", complete, total)
                    ),
                    cancel_event=cancel_event,
                )
            except ExportCancelled:
                message_queue.put(("cancelled",))
            except Exception as error:
                message_queue.put(("error", error))
            else:
                message_queue.put(("complete", frame_count))

        self.export_thread = threading.Thread(
            target=run_export,
            name="video-export",
        )
        self.export_thread.start()
        self.set_status("Exporting video at {} fps".format(settings["fps"]))
        self.root.after(100, self._poll_video_export)
        return True

    def _cancel_video_export(self):
        if self.export_cancel_event is not None:
            self.export_cancel_event.set()
        if self.export_progress_label is not None:
            self.export_progress_label.configure(text="Canceling export...")
        if self.export_cancel_button is not None:
            self.export_cancel_button.configure(state=tk.DISABLED)

    def _poll_video_export(self):
        if self._closing:
            return

        try:
            while True:
                message = self.export_message_queue.get_nowait()
                message_type = message[0]
                if message_type == "progress":
                    _, complete, total = message
                    if self.export_progress_label is not None:
                        self.export_progress_label.configure(
                            text="Rendering frame {} of {}".format(
                                complete,
                                total,
                            )
                        )
                    if self.export_progressbar is not None:
                        self.export_progressbar.configure(
                            maximum=total,
                            value=complete,
                        )
                elif message_type == "complete":
                    _, frame_count = message
                    self._finish_video_export(
                        "complete",
                        "Exported {} frames.".format(frame_count),
                    )
                    return
                elif message_type == "cancelled":
                    self._finish_video_export("cancelled")
                    return
                elif message_type == "error":
                    self._finish_video_export("error", str(message[1]))
                    return
        except queue.Empty:
            pass

        if self.export_thread is not None and self.export_thread.is_alive():
            self.root.after(100, self._poll_video_export)

    def _finish_video_export(self, result, detail=None):
        if self.export_progress_window is not None:
            try:
                if self.export_progress_window.winfo_exists():
                    self.export_progress_window.destroy()
            except tk.TclError:
                pass

        self.export_progress_window = None
        self.export_progress_label = None
        self.export_progressbar = None
        self.export_cancel_button = None
        self.export_thread = None
        self.export_cancel_event = None

        if result == "complete":
            self.set_status(detail)
            messagebox.showinfo(
                "Video Export Complete",
                detail,
                parent=self.root,
            )
        elif result == "cancelled":
            self.set_status("Video export canceled")
        else:
            self.set_status("Video export failed")
            messagebox.showerror(
                "Could Not Export Video",
                detail,
                parent=self.root,
            )

    # ========================================================
    # STATUS BAR
    # ========================================================

    def create_status_bar(self):

        status_frame = tk.Frame(
            self.root,
            bg=PANEL,
            height=34,
            highlightbackground=BORDER,
            highlightthickness=1
        )

        status_frame.pack(
            fill="x"
        )

        tk.Label(
            status_frame,
            text="●",
            bg=PANEL,
            fg=SUCCESS,
            font=(FONT, 8)
        ).pack(side="left", padx=(14, 7), pady=7)

        self.status_label = tk.Label(
            status_frame,
            text="Status: Ready",
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 9)
        )

        self.status_label.pack(
            side="left",
            pady=7
        )

        tk.Label(
            status_frame,
            text=(
                "GESTURE MODE  •  HOLD 2s TO SELECT  •  "
                "PINCH = CLICK  •  ASSET → TIMELINE = DRAG"
            ),
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8, "bold")
        ).pack(side="right", padx=14, pady=7)

    # ========================================================
    # CAMERA
    # ========================================================

    def change_camera(self, event=None):

        camera_index = (
            self.selected_camera.get()
        )

        success = (
            self.camera_manager.open_camera(
                camera_index
            )
        )

        if success:

            self.set_status(
                f"Camera {camera_index} connected"
            )

        else:

            self.set_status(
                f"Unable to open camera {camera_index}"
            )

    # ========================================================
    # UPDATE CAMERA
    # ========================================================

    def update_frame(self):

        # ========================================
        self._update_frame_job = None
        if self._closing:
            return
        self.latest_hand_position = None

        # READ CAMERA
        # ========================================

        try:
            ret, frame = self.camera_manager.read_frame()
        except Exception as error:
            print("Camera read error:", error)
            ret, frame = False, None

        if not ret or frame is None:
            self.set_status("Camera frame unavailable")
            if not self._closing:
                self._update_frame_job = self.root.after(
                    30,
                    self.update_frame,
                )
            return

        # Mirror the camera
        try:
            frame = cv2.flip(frame, 1)
            self.last_frame_size = (frame.shape[1], frame.shape[0])
        except Exception as error:
            print("Camera frame error:", error)
            if not self._closing:
                self._update_frame_job = self.root.after(
                    30,
                    self.update_frame,
                )
            return

        # ========================================
        # HAND TRACKING
        # ========================================

        try:

            self.hand_tracker.process(frame)

            # ========================================
            # GESTURE LANDMARK SNAPSHOT
            # ========================================

            landmarks = self.hand_tracker.get_landmarks(
                frame,
                self.normal_hand,
            )

            # ========================================
            # TOOL GESTURES
            # ========================================

            # ========================================
            # TOOL GESTURE DETECTION
            # ========================================

            self._process_hand_controls(frame, landmarks)

            effect_popup_open = (
                not self.hand_control_paused
                and self.workspace.is_effect_hand_control_active()
            )
            self.secondary_tracker.set_active(effect_popup_open)

            if effect_popup_open:
                effect_hand_landmarks = (
                    self.secondary_tracker.process_effect_hand(
                        frame,
                        self.effect_hand,
                        shared_results=self.hand_tracker.results,
                    )
                )
                smoothed_effect_hand_landmarks = self.right_hand_smoother.update(
                    effect_hand_landmarks
                )
                effect_hand_state = self.effect_hand_controller.update(
                    smoothed_effect_hand_landmarks
                )
                self.workspace.update_effect_hand_controls(effect_hand_state)
            else:
                smoothed_effect_hand_landmarks = None
                self.effect_hand_controller.reset()
                self.right_hand_smoother.reset()
                self.workspace.update_effect_hand_controls(None)

            if (
                effect_popup_open
                and smoothed_effect_hand_landmarks is not None
            ):
                fingertip_indices = {4, 8, 12, 16, 20}
                for landmark_index, point in (
                    smoothed_effect_hand_landmarks.items()
                ):
                    color = (
                        (0, 165, 255)
                        if landmark_index in fingertip_indices
                        else (255, 0, 255)
                    )
                    radius = 5 if landmark_index in fingertip_indices else 3
                    cv2.circle(
                        frame,
                        (round(point[0]), round(point[1])),
                        radius,
                        color,
                        -1,
                    )

                wrist = smoothed_effect_hand_landmarks.get(0)
                if wrist is not None:
                    cv2.putText(
                        frame,
                        self.effect_hand[0].upper(),
                        (round(wrist[0]) + 7, round(wrist[1]) - 7),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (255, 0, 255),
                        2,
                        cv2.LINE_AA,
                    )

            # frame = self.hand_tracker.draw(frame)

            index_finger = self.hand_tracker.get_index_finger(frame, self.normal_hand)
            self.latest_hand_position = index_finger
            thumb = self.hand_tracker.get_thumb(frame, self.normal_hand)

            if index_finger is not None:

                cv2.circle(
                    frame,
                    index_finger,
                    6,
                    (0, 255, 0),
                    -1
                )

            if thumb is not None:

                cv2.circle(
                    frame,
                    thumb,
                    6,
                    (0, 255, 255),
                    -1
                )

        except Exception as error:

            # IMPORTANT:
            # Hand tracking can fail without stopping
            # the camera feed.
            print(
                "Hand tracking error:",
                error
            )

        # ========================================
        # DISPLAY CAMERA
        # ========================================

        try:

            self.workspace.display.display_frame(
                frame
            )

        except Exception as error:

            print(
                "Display error:",
                error
            )

        # ========================================
        # NEXT FRAME
        # ========================================

        self._update_frame_job = self.root.after(
            15,
            self.update_frame
        )

    def _process_hand_controls(self, frame, landmarks):
        if self.hand_control_paused:
            if self.hand_mouse.is_mouse_down:
                self.hand_mouse.mouse_up()
            self.pinch_drag_allowed = False
            return

        detected_tool = self.gesture_controller.detect_tool_gesture(
            landmarks
        )
        pinch_state = self.hand_tracker.update_pinch(frame, self.normal_hand)

        # Select and Paste must be allowed to complete even when their
        # hand poses overlap the normal pinch detector.  In particular,
        # the Paste OK sign intentionally touches thumb and index.
        gesture_has_pinch_priority = detected_tool in ("Select", "Paste")

        if gesture_has_pinch_priority:
            tool_gesture = detected_tool
        else:
            tool_gesture = (
                None
                if pinch_state["pinching"] or pinch_state["dragging"]
                else detected_tool
            )

        # Suppress the cursor click/drag immediately while the OK-sign
        # Paste gesture is visible.  Waiting for the two-second hold to
        # finish would allow the first pinch frame to click the UI.
        if detected_tool == "Paste":
            pinch_state = self.hand_tracker.cancel_pinch()
            if self.hand_mouse.is_mouse_down:
                self.hand_mouse.mouse_up()
            self.pinch_drag_allowed = False

        tool_state = self.gesture_controller.update_tool_gesture(
            tool_gesture
        )

        if tool_state["triggered"]:
            self.editor.select_tool(tool_state["tool"])
            self.set_status(
                f"Gesture selected {tool_state['tool']} tool"
            )
            print("Tool selected:", tool_state["tool"])

        if (
            tool_state["active"]
            and tool_state["progress"] >= 1.0
        ):
            pinch_state = self.hand_tracker.cancel_pinch()

        if pinch_state["pressed"]:
            self.pinch_drag_allowed = (
                self.workspace.assets.contains_asset_at_screen(
                    self.hand_mouse.current_x,
                    self.hand_mouse.current_y
                )
                or self.workspace.timeline.contains_hand_drag_target_at_screen(
                    self.hand_mouse.current_x,
                    self.hand_mouse.current_y
                )
                or self.workspace.display.contains_hand_drag_target_at_screen(
                    self.hand_mouse.current_x,
                    self.hand_mouse.current_y
                )
            )
            if self.pinch_drag_allowed:
                self.hand_mouse.mouse_down()
            else:
                self.hand_mouse.click()

        index_finger = self.hand_tracker.get_index_finger(frame, self.normal_hand)
        if (
            index_finger is not None
            and not pinch_state["pinching"]
            and not (
                pinch_state["dragging"]
                and self.hand_mouse.is_mouse_down
            )
        ):
            height, width = frame.shape[:2]
            self.hand_mouse.move(
                index_finger[0],
                index_finger[1],
                width,
                height
            )

        if (
            pinch_state["pinching"]
            and pinch_state["dragging"]
            and self.pinch_drag_allowed
        ):
            if not self.hand_mouse.is_mouse_down:
                self.hand_mouse.mouse_down()
            height, width = frame.shape[:2]
            offset_x, offset_y = pinch_state["drag_offset"]
            self.hand_mouse.move_drag(
                offset_x,
                offset_y,
                width,
                height
            )

        if pinch_state["released"] or pinch_state["cancelled"]:
            if self.hand_mouse.is_mouse_down:
                self.hand_mouse.mouse_up()
                print("DRAG RELEASE")
            self.pinch_drag_allowed = False

    # ========================================================
    # STATUS
    # ========================================================

    def set_status(self, message):

        self.status_label.configure(
            text=f"Status: {message}"
        )
        if (
            message.startswith("Gesture selected ")
            or message.endswith(" has been copied")
        ):
            self.show_notification(message)

    def show_notification(self, message):
        if self._closing:
            return

        if self._notification_job is not None:
            try:
                self.root.after_cancel(self._notification_job)
            except tk.TclError:
                pass
            self._notification_job = None

        if self._notification_label is not None:
            self._notification_label.destroy()

        self._notification_label = tk.Label(
            self.root,
            text=message,
            bg=PANEL_LIGHT,
            fg=TEXT,
            font=(FONT, 10, "bold"),
            padx=16,
            pady=9,
            relief="solid",
            bd=1
        )
        self._notification_label.place(
            relx=0.5,
            rely=1.0,
            y=-42,
            anchor="s"
        )
        self._notification_job = self.root.after(
            2400,
            self._dismiss_notification
        )

    def _dismiss_notification(self):
        self._notification_job = None
        if self._notification_label is not None:
            self._notification_label.destroy()
            self._notification_label = None

    # ========================================================
    # CLEANUP
    # ========================================================

    def on_close(self):
        if self._closing:
            return

        if not self._confirm_project_transition():
            return

        self._closing = True
        if self.export_cancel_event is not None:
            self.export_cancel_event.set()

        if self._notification_job is not None:
            try:
                self.root.after_cancel(self._notification_job)
            except tk.TclError:
                pass
            self._notification_job = None

        if self._update_frame_job is not None:
            try:
                self.root.after_cancel(self._update_frame_job)
            except tk.TclError:
                pass
            self._update_frame_job = None

        if hasattr(self.workspace, "timeline"):
            try:
                self.workspace.timeline.pause_playback()
            except Exception as error:
                print("Shutdown: could not stop playback:", error)

        for window in list(
            getattr(
                self.workspace,
                "scene_separation_windows",
                [],
            )
        ):
            try:
                window._close()
            except Exception as error:
                print("Shutdown: could not close scene separation:", error)

        self.camera_manager.release()

        try:
            self.hand_mouse.mouse_up()
        except Exception as error:
            print("Shutdown: could not release mouse button:", error)

        try:
            self.hand_tracker.close()
        except Exception as error:
            print("Shutdown: could not close hand tracker:", error)

        try:
            self.secondary_tracker.close()
        except Exception as error:
            print("Shutdown: could not close secondary tracker:", error)

        try:
            self.workspace.display.destroy()
        except Exception as error:
            print("Shutdown: could not destroy display:", error)

        self.root.destroy()
