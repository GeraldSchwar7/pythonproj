import math


class TransformHandler:
    HANDLE_SIZE = 8
    HANDLE_HIT_RADIUS = 12
    MIN_SCALE = 0.05
    MAX_SCALE = 10.0
    ACTIVE_TOOLS = {"Select", "Move", "Resize"}

    def __init__(
        self,
        canvas,
        get_tool,
        get_selected_layer,
        get_current_time,
        select_layer,
        on_transform_changed,
        on_transform_finished,
    ):
        self.canvas = canvas
        self.get_tool = get_tool
        self.get_selected_layer = get_selected_layer
        self.get_current_time = get_current_time
        self.select_layer = select_layer
        self.on_transform_changed = on_transform_changed
        self.on_transform_finished = on_transform_finished
        self.preview_scale = 1.0
        self.layer_bounds = []
        self.drag = None

        canvas.bind("<ButtonPress-1>", self._on_pointer_press, add="+")
        canvas.bind("<B1-Motion>", self._on_pointer_drag, add="+")
        canvas.bind("<ButtonRelease-1>", self._on_pointer_release, add="+")
        canvas.bind("<Motion>", self._on_pointer_move, add="+")

    def set_geometry(self, preview_scale, layer_bounds):
        self.preview_scale = max(float(preview_scale), 1e-9)
        self.layer_bounds = list(layer_bounds)
        self.draw_overlay()

    def draw_overlay(self):
        self.canvas.delete("transform-overlay")
        if self.get_tool() not in self.ACTIVE_TOOLS:
            return

        layer = self.get_selected_layer()
        bounds = self._bounds_for(layer)
        if bounds is None:
            return

        left, top, right, bottom = bounds
        self.canvas.create_rectangle(
            left,
            top,
            right,
            bottom,
            outline="#66D9EF",
            width=2,
            tags="transform-overlay",
        )
        if self.get_tool() == "Resize":
            half_handle = self.HANDLE_SIZE / 2
            for x, y in self._corners(bounds):
                self.canvas.create_rectangle(
                    x - half_handle,
                    y - half_handle,
                    x + half_handle,
                    y + half_handle,
                    fill="#66D9EF",
                    outline="#18212B",
                    width=1,
                    tags="transform-overlay",
                )
        self.canvas.tag_raise("transform-overlay")

    def _bounds_for(self, layer):
        if layer is None:
            return None
        for item_layer, bounds in self.layer_bounds:
            if item_layer is layer:
                return bounds
        return None

    @staticmethod
    def _corners(bounds):
        left, top, right, bottom = bounds
        return (
            (left, top),
            (right, top),
            (left, bottom),
            (right, bottom),
        )

    def _layer_at(self, x, y):
        for layer, bounds in reversed(self.layer_bounds):
            left, top, right, bottom = bounds
            if left <= x <= right and top <= y <= bottom:
                return layer
        return None

    def _handle_at(self, layer, x, y):
        bounds = self._bounds_for(layer)
        if bounds is None:
            return False
        return any(
            math.hypot(x - corner_x, y - corner_y)
            <= self.HANDLE_HIT_RADIUS
            for corner_x, corner_y in self._corners(bounds)
        )

    def _on_pointer_press(self, event):
        tool = self.get_tool()
        if tool not in self.ACTIVE_TOOLS:
            return None

        x = float(event.x)
        y = float(event.y)

        if tool == "Select":
            self.select_layer(self._layer_at(x, y))
            self.draw_overlay()
            return "break"

        if tool == "Move":
            layer = self._layer_at(x, y)
            if layer is None:
                return "break"
            self.select_layer(layer)
            self.drag = {
                "mode": "move",
                "layer": layer,
                "start_x": x,
                "start_y": y,
                "layer_x": self._property_value(layer, "x"),
                "layer_y": self._property_value(layer, "y"),
                "changed": False,
            }
            return "break"

        selected_layer = self.get_selected_layer()
        if self._handle_at(selected_layer, x, y):
            self._begin_resize(selected_layer, x, y)
            return "break"

        layer = self._layer_at(x, y)
        if layer is not None:
            self.select_layer(layer)
            if self._handle_at(layer, x, y):
                self._begin_resize(layer, x, y)
        return "break"

    def _begin_resize(self, layer, x, y):
        if layer is None:
            return
        bounds = self._bounds_for(layer)
        if bounds is None:
            return
        center_x = (bounds[0] + bounds[2]) / 2
        center_y = (bounds[1] + bounds[3]) / 2
        start_distance = math.hypot(x - center_x, y - center_y)
        if start_distance <= 0:
            return
        self.drag = {
            "mode": "resize",
            "layer": layer,
            "center_x": center_x,
            "center_y": center_y,
            "start_distance": start_distance,
            "scale": self._property_value(layer, "scale"),
            "changed": False,
        }

    def _on_pointer_drag(self, event):
        if self.drag is None:
            return None

        layer = self.drag["layer"]
        if self.drag["mode"] == "move":
            changes = {
                "x": self.drag["layer_x"]
                + (float(event.x) - self.drag["start_x"]) / self.preview_scale,
                "y": self.drag["layer_y"]
                + (float(event.y) - self.drag["start_y"]) / self.preview_scale,
            }
        else:
            distance = math.hypot(
                float(event.x) - self.drag["center_x"],
                float(event.y) - self.drag["center_y"],
            )
            scale = self.drag["scale"] * distance / self.drag["start_distance"]
            changes = {
                "scale": min(self.MAX_SCALE, max(self.MIN_SCALE, scale))
            }

        if self._set_properties(layer, changes):
            self.drag["changed"] = True
            self.on_transform_changed()
        return "break"

    def _on_pointer_release(self, _event):
        if self.drag is None:
            return None
        changed = self.drag["changed"]
        self.drag = None
        if changed:
            self.on_transform_finished()
        return "break"

    def _on_pointer_move(self, event):
        tool = self.get_tool()
        cursor = ""
        if tool == "Move" and self._layer_at(event.x, event.y) is not None:
            cursor = "fleur"
        elif tool == "Resize":
            selected = self.get_selected_layer()
            if self._handle_at(selected, event.x, event.y):
                cursor = "sizing"
        elif tool == "Select" and self._layer_at(event.x, event.y) is not None:
            cursor = "hand2"
        self.canvas.configure(cursor=cursor)

    def _property_value(self, layer, name):
        default = getattr(layer, name)
        evaluator = getattr(layer, "evaluate_property", None)
        if evaluator is None:
            return default
        return evaluator(name, self.get_current_time(), default)

    def _set_properties(self, layer, changes):
        changed = False
        current_time = self.get_current_time()
        tracks = getattr(layer, "keyframe_tracks", {})
        for name, value in changes.items():
            track = tracks.get(name)
            if track is not None and track.keyframes:
                existing = track.get_keyframe(current_time)
                interpolation = (
                    existing["interpolation"]
                    if existing is not None
                    else "linear"
                )
                previous = self._property_value(layer, name)
                if math.isclose(previous, value, abs_tol=1e-9):
                    continue
                layer.set_keyframe(
                    name,
                    current_time,
                    value,
                    interpolation,
                )
                changed = True
            else:
                previous = getattr(layer, name)
                if math.isclose(previous, value, abs_tol=1e-9):
                    continue
                setattr(layer, name, value)
                changed = True
        return changed
