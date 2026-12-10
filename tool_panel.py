import tkinter as tk
from settings import (
    PANEL, PANEL_LIGHT, PANEL_HOVER, BORDER, TEXT, TEXT_DIM,
    ACCENT, ACCENT_HOVER, ACCENT_SOFT, BG, FONT, panel_title
)


class ToolPanel(tk.Frame):
    def __init__(self, parent, on_tool_selected=None):
        super().__init__(
            parent,
            bg=PANEL_LIGHT,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        self.current_tool = "Select"
        self.on_tool_selected = on_tool_selected
        self.buttons = {}
        self._scrollbar_visible = False

        self.canvas = tk.Canvas(
            self,
            bg=PANEL,
            highlightthickness=0,
            borderwidth=0,
        )
        self.scrollbar = tk.Scrollbar(
            self,
            orient=tk.VERTICAL,
            command=self.canvas.yview,
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)

        self.content = tk.Frame(self.canvas, bg=PANEL)
        self._content_window = self.canvas.create_window(
            (0, 0),
            window=self.content,
            anchor="nw",
        )
        self.content.bind("<Configure>", self._on_content_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        header = tk.Frame(self.content, bg=PANEL)
        header.pack(fill="x", padx=13, pady=(12, 8))
        panel_title(header, "Toolbox").pack(side="left")
        tk.Label(
            header,
            text="GESTURE MODE",
            bg=ACCENT_SOFT,
            fg=ACCENT,
            font=(FONT, 7, "bold"),
            padx=7,
            pady=3
        ).pack(side="right")

        tk.Label(
            self.content,
            text="Hold a gesture for 2 seconds to activate",
            bg=PANEL,
            fg=TEXT_DIM,
            font=(FONT, 8)
        ).pack(anchor="w", padx=13, pady=(0, 7))

        tools = [
            ("Select", "↖", "🤙", "Choose clips and layers (ASL Y)"),
            ("Move", "✥", "✊", "Move selected media"),
            ("Copy", "▣", "C", "Copy selected clip"),
            ("Paste", "▤", "👌", "Paste copied clip at the timeline cursor"),
            ("Resize", "↔", "🤞", "Scale selected media"),
            ("Cut", "✂", "✌", "Split the clip at the clicked timeline time"),
            ("Camera View", "◉", "", "Show camera monitor"),
        ]

        for name, icon, gesture, hint in tools:
            row = tk.Button(
                self.content,
                text=f"{icon}   {name}   {gesture}",
                anchor="w",
                command=lambda t=name: self.select_tool(t),
                bg=PANEL,
                fg=TEXT_DIM,
                activebackground=PANEL_HOVER,
                activeforeground=TEXT,
                relief="flat",
                bd=0,
                highlightthickness=0,
                cursor="hand2",
                font=("Segoe UI Emoji", 9, "bold"),
                padx=12,
                pady=6,
            )
            row.pack(fill="x", padx=8, pady=2)
            self.buttons[name] = row

        self._bind_mousewheel(self.content)
        self._refresh_selection()

    def _on_content_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.after_idle(self._update_scrollbar_visibility)

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._content_window, width=event.width)
        self.after_idle(self._update_scrollbar_visibility)

    def _update_scrollbar_visibility(self):
        if not self.winfo_exists():
            return
        content_height = self.content.winfo_reqheight()
        available_height = self.canvas.winfo_height()
        needs_scrollbar = available_height > 1 and content_height > available_height

        if needs_scrollbar and not self._scrollbar_visible:
            self.scrollbar.pack(side="right", fill="y")
            self._scrollbar_visible = True
        elif not needs_scrollbar and self._scrollbar_visible:
            self.scrollbar.pack_forget()
            self.canvas.yview_moveto(0.0)
            self._scrollbar_visible = False

    def _bind_mousewheel(self, widget):
        widget.bind("<Enter>", self._enable_mousewheel, add="+")
        widget.bind("<Leave>", self._disable_mousewheel, add="+")
        for child in widget.winfo_children():
            self._bind_mousewheel(child)

    def _enable_mousewheel(self, _event=None):
        self.bind_all("<MouseWheel>", self._on_mousewheel)
        self.bind_all("<Button-4>", self._on_mousewheel)
        self.bind_all("<Button-5>", self._on_mousewheel)

    def _disable_mousewheel(self, _event=None):
        self.unbind_all("<MouseWheel>")
        self.unbind_all("<Button-4>")
        self.unbind_all("<Button-5>")

    def _on_mousewheel(self, event):
        if not self._scrollbar_visible:
            return "break"
        delta = getattr(event, "delta", 0)
        if delta:
            amount = int(-delta / 120)
            if amount == 0:
                amount = -1 if delta > 0 else 1
        else:
            amount = -1 if getattr(event, "num", None) == 4 else 1
        self.canvas.yview_scroll(amount, "units")
        return "break"

    def _refresh_selection(self):
        for name, button in self.buttons.items():
            selected = name == self.current_tool
            button.configure(
                bg=ACCENT if selected else PANEL_LIGHT,
                fg=BG if selected else TEXT_DIM,
                activebackground=(
                    ACCENT_HOVER if selected else PANEL_HOVER
                ),
                activeforeground=BG if selected else TEXT,
                highlightbackground=(
                    ACCENT if selected else BORDER
                ),
                highlightcolor=ACCENT,
                highlightthickness=1,
            )

    def select_tool(self, tool):
        self.current_tool = tool
        self._refresh_selection()
        if self.on_tool_selected is not None:
            self.on_tool_selected(tool)
        print("Selected tool:", tool)

    def activate_tool(self, tool_name):
        self.current_tool = tool_name
        self.select_tool(tool_name)
