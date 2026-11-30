import tkinter as tk

from settings import (
    BORDER, PANEL, PANEL_LIGHT, ACCENT, ACCENT_SOFT,
    TEXT_DIM, TEXT, FONT, flat_button, panel_title,
)


class LayerEffectsPanel(tk.Frame):
    def __init__(
        self,
        parent,
        on_scene_separation=None,
        on_hue_saturation=None,
        on_particles=None,
        on_swap_hands=None,
    ):
        super().__init__(
            parent,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.on_scene_separation = on_scene_separation
        self.on_hue_saturation = on_hue_saturation
        self.on_particles = on_particles
        self.on_swap_hands = on_swap_hands
        self.selected_layer = None
        self._scrollbar_visible = False

        self.scroll_canvas = tk.Canvas(
            self,
            bg=PANEL,
            highlightthickness=0,
            bd=0,
        )
        self.scrollbar = tk.Scrollbar(
            self,
            orient=tk.VERTICAL,
            command=self.scroll_canvas.yview,
        )
        self.scroll_canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scroll_canvas.pack(side="left", fill="both", expand=True)

        self.content = tk.Frame(self.scroll_canvas, bg=PANEL)
        self._content_window = self.scroll_canvas.create_window(
            (0, 0), window=self.content, anchor="nw"
        )
        self.content.bind("<Configure>", self._update_scroll_region, add="+")
        self.scroll_canvas.bind("<Configure>", self._resize_scroll_content, add="+")
        self.scroll_canvas.bind("<Enter>", self._bind_mousewheel, add="+")
        self.scroll_canvas.bind("<Leave>", self._unbind_mousewheel, add="+")

        header = tk.Frame(self.content, bg=PANEL)
        header.pack(fill="x", padx=13, pady=(12, 9))
        panel_title(header, "Inspector").pack(side="left")
        tk.Label(
            header, text="EFFECTS", bg=ACCENT_SOFT, fg=ACCENT,
            font=(FONT, 7, "bold"), padx=7, pady=3,
        ).pack(side="right")

        tk.Label(
            self.content, text="ACTIVE LAYER", bg=PANEL, fg=TEXT_DIM,
            font=(FONT, 7, "bold"),
        ).pack(anchor="w", padx=13, pady=(0, 5))

        self.selected_layer_label = tk.Label(
            self.content,
            text="No layer selected",
            bg=PANEL_LIGHT,
            fg=TEXT,
            font=(FONT, 10, "bold"),
            anchor="w",
            padx=10,
            pady=9,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.selected_layer_label.pack(fill="x", padx=13, pady=(0, 13))

        tk.Label(
            self.content, text="HAND ROLES", bg=PANEL, fg=TEXT_DIM,
            font=(FONT, 7, "bold"),
        ).pack(anchor="w", padx=13, pady=(0, 6))

        self.swap_hands_button = flat_button(
            self.content,
            "Swap Hands (Normal: L / Effects: R)",
            self._swap_hands,
        )
        self.swap_hands_button.pack(fill="x", padx=13, pady=(0, 13))

        tk.Label(
            self.content, text="QUICK ACTIONS", bg=PANEL, fg=TEXT_DIM,
            font=(FONT, 7, "bold"),
        ).pack(anchor="w", padx=13, pady=(0, 6))

        flat_button(self.content, "Scene Separation", self._open_scene_separation).pack(
            fill="x", padx=13, pady=(0, 7)
        )
        flat_button(self.content, "Hue/Saturation", self._open_hue_saturation).pack(
            fill="x", padx=13, pady=(0, 7)
        )
        flat_button(self.content, "Particles", self._open_particles).pack(
            fill="x", padx=13, pady=(0, 7)
        )

        self.effects_container = tk.Frame(self.content, bg=PANEL)
        self.effects_container.pack(fill="both", expand=True, padx=13, pady=(8, 12))
        self.placeholder_label = tk.Label(
            self.effects_container,
            text="Select a layer to explore its available effect controls.",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 9),
            wraplength=190,
            justify="left",
            anchor="nw",
        )
        self.placeholder_label.pack(anchor="nw")

    def _update_scroll_region(self, _event=None):
        self.scroll_canvas.configure(scrollregion=self.scroll_canvas.bbox("all"))
        self.after_idle(self._update_scrollbar_visibility)

    def _resize_scroll_content(self, event):
        self.scroll_canvas.itemconfigure(self._content_window, width=event.width)
        self.after_idle(self._update_scrollbar_visibility)

    def _update_scrollbar_visibility(self):
        required = self.content.winfo_reqheight()
        available = self.scroll_canvas.winfo_height()
        should_show = available > 1 and required > available
        if should_show and not self._scrollbar_visible:
            self.scrollbar.pack(side="right", fill="y")
            self._scrollbar_visible = True
        elif not should_show and self._scrollbar_visible:
            self.scrollbar.pack_forget()
            self.scroll_canvas.yview_moveto(0.0)
            self._scrollbar_visible = False

    def _bind_mousewheel(self, _event=None):
        self.scroll_canvas.bind_all("<MouseWheel>", self._on_mousewheel, add="+")

    def _unbind_mousewheel(self, _event=None):
        self.scroll_canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event):
        if not self._scrollbar_visible:
            return None
        self.scroll_canvas.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _open_scene_separation(self):
        if self.on_scene_separation is not None:
            self.on_scene_separation()

    def _open_hue_saturation(self):
        if self.on_hue_saturation is not None:
            self.on_hue_saturation()

    def _open_particles(self):
        if self.on_particles is not None:
            self.on_particles()

    def _swap_hands(self):
        if self.on_swap_hands is not None:
            self.on_swap_hands()

    def set_hand_roles(self, normal_hand, effect_hand):
        self.swap_hands_button.configure(
            text="Swap Hands (Normal: {} / Effects: {})".format(
                normal_hand[0].upper(), effect_hand[0].upper()
            )
        )

    def set_layer(self, layer):
        self.selected_layer = layer
        self.selected_layer_label.configure(
            text=layer.name if layer is not None else "No layer selected"
        )
        self.placeholder_label.configure(
            text="" if layer is not None
            else "Select a layer to explore its available effect controls."
        )
        self.after_idle(self._update_scroll_region)
