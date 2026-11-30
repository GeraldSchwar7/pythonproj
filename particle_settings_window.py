import os
import math
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image

from settings import (
    ACCENT,
    BG,
    BORDER,
    PANEL,
    PANEL_LIGHT,
    TEXT,
    TEXT_DIM,
    FONT,
    flat_button,
)
from timeline_panel import PARTICLE_KEYFRAME_COLORS


PARTICLE_CONTROLS = (
    ("opacity", "Opacity", 0.0, 1.0, 0.01, "{:.2f}"),
    ("speed", "Speed", 0.0, 1000.0, 1.0, "{:.0f} px/s"),
    ("gravity", "Gravity", 0.0, 1000.0, 1.0, "{:.0f} px/s²"),
    ("size_variation", "Size variation", 0.0, 1.0, 0.01, "{:.0%}"),
    ("scattering", "Scattering", 0.0, 180.0, 1.0, "{:.0f}°"),
    ("speed_variance", "Speed variance", 0.0, 1.0, 0.01, "{:.0%}"),
    ("angle", "Direction angle", -180.0, 180.0, 1.0, "{:.0f}°"),
)


class ParticleSettingsWindow(tk.Toplevel):
    def __init__(
        self,
        parent,
        clip,
        get_current_time,
        on_change,
        on_commit,
        on_close=None,
    ):
        super().__init__(parent)
        self.clip = clip
        self.get_current_time = get_current_time
        self.on_change = on_change
        self.on_commit = on_commit
        self.on_close = on_close
        self._syncing = False
        self._closed = False
        self._changed = False
        self.controls = {}
        self.transform_key_buttons = {}
        self.active_hand_property = None

        self.title("Particle Emitter")
        self.geometry("760x900")
        self.minsize(640, 720)
        self.transient(parent.winfo_toplevel())
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.close)

        scroll_frame = tk.Frame(self, bg=PANEL)
        scroll_frame.pack(fill="both", expand=True, padx=12, pady=12)
        canvas = tk.Canvas(
            scroll_frame,
            bg=PANEL,
            highlightthickness=0,
        )
        scrollbar = tk.Scrollbar(
            scroll_frame,
            orient=tk.VERTICAL,
            command=canvas.yview,
        )
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        container = tk.Frame(
            canvas,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=16,
            pady=14,
        )
        container_window = canvas.create_window(
            (0, 0),
            window=container,
            anchor="nw",
        )
        container.bind(
            "<Configure>",
            lambda _event: canvas.configure(
                scrollregion=canvas.bbox("all")
            ),
        )
        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(
                container_window,
                width=event.width,
            ),
        )

        tk.Label(
            container,
            text="PARTICLE SOURCE",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        image_row = tk.Frame(container, bg=PANEL)
        image_row.pack(fill="x", pady=(0, 14))
        choose_image_button = flat_button(
            image_row,
            "Choose Image...",
            self._choose_image,
        )
        choose_image_button.configure(font=(FONT, 11, "bold"), padx=18, pady=10)
        choose_image_button.pack(side="left")
        self.image_label = tk.Label(
            image_row,
            text="",
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 8),
            anchor="w",
        )
        self.image_label.pack(side="left", fill="x", expand=True, padx=(10, 0))

        transform_row = tk.Frame(container, bg=PANEL)
        transform_row.pack(fill="x", pady=(0, 12))
        tk.Label(
            transform_row,
            text="SOURCE TRANSFORM",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8, "bold"),
        ).pack(anchor="w", pady=(0, 4))
        transform_controls = tk.Frame(transform_row, bg=PANEL)
        transform_controls.pack(fill="x")
        for label, properties in (
            ("Position", ("x", "y")),
            ("Size", ("scale",)),
        ):
            button = flat_button(
                transform_controls,
                "◇ " + label,
                lambda names=properties: self._toggle_transform_keyframes(
                    names
                ),
            )
            button.configure(font=(FONT, 11, "bold"), padx=16, pady=9)
            button.pack(side="left", padx=(0, 7))
            self.transform_key_buttons[label] = (button, properties)
        self.transform_readout = tk.Label(
            transform_row,
            text="",
            bg=PANEL,
            fg=TEXT_DIM,
            font=("Consolas", 8),
            anchor="w",
        )
        self.transform_readout.pack(fill="x", pady=(4, 0))

        tk.Label(
            container,
            text="EMISSION",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8, "bold"),
        ).pack(anchor="w", pady=(4, 4))

        for property_name, label, minimum, maximum, resolution, formatter in PARTICLE_CONTROLS:
            self._add_control(
                container,
                property_name,
                label,
                minimum,
                maximum,
                resolution,
                formatter,
            )

        tk.Label(
            container,
            text="Changes key existing tracks at the playhead. Use the diamond to add or remove a key.",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8),
            wraplength=410,
            justify="left",
        ).pack(anchor="w", pady=(8, 12))

        done_button = flat_button(container, "Done", self.close, accent=True)
        done_button.configure(font=(FONT, 11, "bold"), padx=20, pady=10)
        done_button.pack(anchor="e")
        # Clear the selected secondary-hand property when the user clicks
        # anywhere in this editor other than one of its value sliders.
        self.bind("<Button-1>", self._handle_hand_property_click_away, add="+")
        self.refresh()

    def _handle_hand_property_click_away(self, event):
        slider_widgets = {control[0] for control in self.controls.values()}
        if event.widget in slider_widgets:
            return
        self.active_hand_property = None
        for control in self.controls.values():
            control[0].configure(troughcolor=PANEL_LIGHT)

    def _add_control(
        self,
        parent,
        property_name,
        label,
        minimum,
        maximum,
        resolution,
        formatter,
    ):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=5)

        title_row = tk.Frame(row, bg=PANEL)
        title_row.pack(fill="x")
        tk.Label(
            title_row,
            text="●",
            bg=PANEL,
            fg=PARTICLE_KEYFRAME_COLORS[property_name],
            font=(FONT, 8, "bold"),
        ).pack(side="left", padx=(0, 5))
        tk.Label(
            title_row,
            text=label,
            bg=PANEL,
            fg=TEXT,
            font=(FONT, 9, "bold"),
        ).pack(side="left")
        value_label = tk.Label(
            title_row,
            text="",
            bg=PANEL,
            fg=TEXT_DIM,
            font=("Consolas", 9),
        )
        value_label.pack(side="right", padx=(0, 8))
        key_button = flat_button(
            title_row,
            "◇",
            lambda name=property_name: self._toggle_keyframe(name),
            width=3,
        )
        key_button.configure(font=(FONT, 11, "bold"), padx=12, pady=7)
        key_button.pack(side="right")

        scale = tk.Scale(
            row,
            from_=minimum,
            to=maximum,
            resolution=resolution,
            orient=tk.HORIZONTAL,
            showvalue=False,
            width=28,
            sliderlength=34,
            bg=PANEL,
            fg=TEXT_DIM,
            troughcolor=PANEL_LIGHT,
            highlightthickness=0,
            command=lambda raw, name=property_name: self._set_value(
                name,
                float(raw),
            ),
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
            lambda event, name=property_name: self._activate_hand_property(
                name,
                event,
            ),
            add="+",
        )
        scale.bind(
            "<FocusIn>",
            lambda event, name=property_name: self._activate_hand_property(
                name,
                event,
            ),
            add="+",
        )
        self.controls[property_name] = (
            scale,
            value_label,
            key_button,
            formatter,
        )

    def _activate_hand_property(self, property_name, event):
        scale = self.controls[property_name][0]
        if event.widget is not scale:
            return
        self.active_hand_property = property_name
        for name, control in self.controls.items():
            control[0].configure(
                troughcolor=ACCENT if name == property_name else PANEL_LIGHT
            )

    def set_hand_normalized_value(self, property_name, normalized_value):
        scale = self.controls[property_name][0]
        minimum = float(scale.cget("from"))
        maximum = float(scale.cget("to"))
        value = minimum + (maximum - minimum) * normalized_value
        current_value = self.clip.evaluate_property(
            property_name,
            self.get_current_time(),
            getattr(self.clip, property_name),
        )
        if math.isclose(current_value, value, abs_tol=1e-9):
            return False
        self._set_value(property_name, value)
        return True

    def rotate_hand_value(self, property_name, rotation_delta):
        scale = self.controls[property_name][0]
        minimum = float(scale.cget("from"))
        maximum = float(scale.cget("to"))
        current_value = self.clip.evaluate_property(
            property_name,
            self.get_current_time(),
            getattr(self.clip, property_name),
        )
        next_value = current_value + (
            rotation_delta * (maximum - minimum) / 360.0
        )
        next_value = max(minimum, min(maximum, next_value))
        return self.set_hand_normalized_value(
            property_name,
            (next_value - minimum) / (maximum - minimum),
        )

    def toggle_hand_keyframe(self, property_name):
        self._toggle_keyframe(property_name)

    def _set_value(self, property_name, value):
        if self._syncing:
            return
        current_value = self.clip.evaluate_property(
            property_name,
            self.get_current_time(),
            getattr(self.clip, property_name),
        )
        if math.isclose(current_value, value, abs_tol=1e-9):
            return
        self.clip.set_property_at_time(
            property_name,
            self.get_current_time(),
            value,
        )
        self._changed = True
        self.refresh()
        self.on_change()

    def _toggle_keyframe(self, property_name):
        current_time = self.get_current_time()
        track = self.clip.keyframe_tracks.get(property_name)
        if track is not None and track.has_keyframe(current_time):
            self.clip.remove_keyframe(property_name, current_time)
        else:
            value = self.clip.evaluate_property(
                property_name,
                current_time,
                getattr(self.clip, property_name),
            )
            self.clip.set_keyframe(property_name, current_time, value)
        self._changed = True
        self.refresh()
        self.on_change()
        self._commit_changes()

    def _toggle_transform_keyframes(self, properties):
        current_time = self.get_current_time()
        keyed_tracks = [
            self.clip.keyframe_tracks.get(property_name)
            for property_name in properties
        ]
        if all(
            track is not None and track.has_keyframe(current_time)
            for track in keyed_tracks
        ):
            for property_name in properties:
                self.clip.remove_keyframe(property_name, current_time)
        else:
            for property_name, track in zip(properties, keyed_tracks):
                if track is None or not track.has_keyframe(current_time):
                    self.clip.set_keyframe(
                        property_name,
                        current_time,
                        self.clip.evaluate_property(
                            property_name,
                            current_time,
                            getattr(self.clip, property_name),
                        ),
                    )
        self._changed = True
        self.refresh()
        self.on_change()
        self._commit_changes()

    def _choose_image(self):
        image_path = filedialog.askopenfilename(
            title="Choose Particle Image",
            filetypes=(
                ("Images", "*.png *.jpg *.jpeg *.bmp *.webp *.gif"),
                ("All Files", "*.*"),
            ),
            parent=self,
        )
        if not image_path:
            return
        try:
            with Image.open(image_path) as image:
                image.verify()
        except (OSError, ValueError) as error:
            messagebox.showerror(
                "Invalid Particle Image",
                "Could not read the selected image: {}".format(error),
                parent=self,
            )
            return

        if image_path == self.clip.file_path:
            return
        self.clip.file_path = image_path
        self._changed = True
        self.refresh()
        self.on_change()

    def refresh(self):
        self._syncing = True
        try:
            self.image_label.configure(
                text=os.path.basename(self.clip.file_path)
                if self.clip.file_path
                else "No image selected"
            )
            current_time = self.get_current_time()
            transform_values = {
                name: self.clip.evaluate_property(
                    name,
                    current_time,
                    getattr(self.clip, name),
                )
                for name in ("x", "y", "scale")
            }
            self.transform_readout.configure(
                text="X: {:.1f}   Y: {:.1f}   Scale: {:.2f}".format(
                    transform_values["x"],
                    transform_values["y"],
                    transform_values["scale"],
                )
            )
            for label, (button, properties) in self.transform_key_buttons.items():
                keyed = all(
                    self.clip.keyframe_tracks.get(name) is not None
                    and self.clip.keyframe_tracks[name].has_keyframe(
                        current_time
                    )
                    for name in properties
                )
                button.configure(
                    text=("◆ " if keyed else "◇ ") + label,
                )
            for property_name, values in self.controls.items():
                scale, value_label, key_button, formatter = values
                value = self.clip.evaluate_property(
                    property_name,
                    current_time,
                    getattr(self.clip, property_name),
                )
                scale.set(value)
                value_label.configure(text=formatter.format(value))
                track = self.clip.keyframe_tracks.get(property_name)
                has_keyframe = (
                    track is not None
                    and track.has_keyframe(current_time)
                )
                key_button.configure(
                    text="◆" if has_keyframe else "◇",
                )
        finally:
            self._syncing = False

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._commit_changes()
        if self.on_close is not None:
            self.on_close(self)
        self.destroy()

    def _commit_changes(self):
        if not self._changed:
            return
        self._changed = False
        self.on_commit()
