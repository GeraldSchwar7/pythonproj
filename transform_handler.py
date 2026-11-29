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
        get_selected_particle_clip=None,
    ):
        self.canvas = canvas
        self.get_tool = get_tool
        self.get_selected_layer = get_selected_layer
        self.get_current_time = get_current_time
        self.select_layer = select_layer
        self.on_transform_changed = on_transform_changed
        self.on_transform_finished = on_transform_finished
        self.get_selected_particle_clip = (
            get_selected_particle_clip or (lambda: None)
        )
        self.preview_scale = 1.0
        self.layer_bounds = []
        self.particle_bounds = []
        self.drag = None

        canvas.bind("<ButtonPress-1>", self._on_pointer_press, add="+")
        canvas.bind("<B1-Motion>", self._on_pointer_drag, add="+")
        canvas.bind("<ButtonRelease-1>", self._on_pointer_release, add="+")
        canvas.bind("<Motion>", self._on_pointer_move, add="+")

    def set_geometry(self, preview_scale, layer_bounds, particle_bounds=None):
        self.preview_scale = max(float(preview_scale), 1e-9)
        self.layer_bounds = list(layer_bounds)
        self.particle_bounds = list(particle_bounds or [])
        self.draw_overlay()

    def draw_overlay(self):
        self.canvas.delete("transform-overlay")
        tool = self.get_tool()
        particle_clip = self.get_selected_particle_clip()
        particle_geometry = self._particle_geometry_for(particle_clip)
        if particle_geometry is not None:
            _clip, bounds, center, ray_end = particle_geometry
            left, top, right, bottom = bounds
            self.canvas.create_rectangle(
                left,
                top,
                right,
                bottom,
                fill="#ff8ab5",
                stipple="gray50",
                outline="#ff8ab5",
                width=2,
                tags="transform-overlay",
            )
            self.canvas.create_line(
                center[0],
                center[1],
                ray_end[0],
                ray_end[1],
                fill="#ffd1e1",
                width=3,
                arrow="last",
                tags="transform-overlay",
            )
            if tool == "Resize":
                half_handle = self.HANDLE_SIZE / 2
                for x, y in self._corners(bounds):
                    self.canvas.create_rectangle(
                        x - half_handle,
                        y - half_handle,
                        x + half_handle,
                        y + half_handle,
                        fill="#ffd1e1",
                        outline="#a8275b",
                        width=1,
                        tags="transform-overlay",
                    )
            self.canvas.tag_raise("transform-overlay")
            return

        if tool not in self.ACTIVE_TOOLS:
            return

        bounds = self._bounds_for(self.get_selected_layer())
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
        if tool == "Resize":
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

    def _particle_geometry_for(self, clip):
        if clip is None:
            return None
        return next(
            (
                geometry
                for geometry in self.particle_bounds
                if geometry[0] is clip
            ),
            None,
        )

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
            if self._inside_bounds(bounds, x, y):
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

    def _particle_handle_at(self, clip, x, y):
        geometry = self._particle_geometry_for(clip)
        if geometry is None:
            return False
        return any(
            math.hypot(x - corner_x, y - corner_y)
            <= self.HANDLE_HIT_RADIUS
            for corner_x, corner_y in self._corners(geometry[1])
        )

    @staticmethod
    def _inside_bounds(bounds, x, y):
        left, top, right, bottom = bounds
        return left <= x <= right and top <= y <= bottom

    def _particle_ray_hit(self, geometry, x, y):
        ray_end = geometry[3]
        return (
            math.hypot(x - ray_end[0], y - ray_end[1])
            <= self.HANDLE_HIT_RADIUS
        )

    def contains_drag_target(self, x, y):
        tool = self.get_tool()
        if tool not in self.ACTIVE_TOOLS:
            return False

        particle_clip = self.get_selected_particle_clip()
        particle_geometry = self._particle_geometry_for(particle_clip)
        if particle_geometry is not None and self._particle_ray_hit(
            particle_geometry,
            x,
            y,
        ):
            return True

        if tool == "Move":
            return (
                particle_geometry is not None
                and self._inside_bounds(particle_geometry[1], x, y)
            ) or self._layer_at(x, y) is not None

        if tool != "Resize":
            return False
        if self._particle_handle_at(particle_clip, x, y):
            return True

        selected_layer = self.get_selected_layer()
        if self._handle_at(selected_layer, x, y):
            return True
        layer = self._layer_at(x, y)
        return layer is not None and self._handle_at(layer, x, y)

    def _on_pointer_press(self, event):
        tool = self.get_tool()
        if tool not in self.ACTIVE_TOOLS:
            return None

        x = float(event.x)
        y = float(event.y)
        particle_clip = self.get_selected_particle_clip()
        particle_geometry = self._particle_geometry_for(particle_clip)
        if particle_geometry is not None:
            if self._particle_ray_hit(particle_geometry, x, y):
                center = particle_geometry[2]
                self.drag = {
                    "mode": "particle_angle",
                    "clip": particle_clip,
                    "center_x": center[0],
                    "center_y": center[1],
                    "changed": False,
                }
                return "break"

            if tool == "Select" and self._inside_bounds(
                particle_geometry[1],
                x,
                y,
            ):
                return "break"

            if tool == "Move" and self._inside_bounds(
                particle_geometry[1],
                x,
                y,
            ):
                self.drag = {
                    "mode": "particle_move",
                    "clip": particle_clip,
                    "start_x": x,
                    "start_y": y,
                    "clip_x": self._property_value(particle_clip, "x"),
                    "clip_y": self._property_value(particle_clip, "y"),
                    "changed": False,
                }
                return "break"

            if tool == "Resize" and self._particle_handle_at(
                particle_clip,
                x,
                y,
            ):
                self._begin_particle_resize(
                    particle_clip,
                    particle_geometry,
                    x,
                    y,
                )
                return "break"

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

    def _begin_particle_resize(self, clip, geometry, x, y):
        center = geometry[2]
        start_distance = math.hypot(x - center[0], y - center[1])
        if start_distance <= 0:
            return
        self.drag = {
            "mode": "particle_resize",
            "clip": clip,
            "center_x": center[0],
            "center_y": center[1],
            "start_distance": start_distance,
            "scale": self._property_value(clip, "scale"),
            "changed": False,
        }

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

        mode = self.drag["mode"]
        if mode == "move":
            target = self.drag["layer"]
            changes = {
                "x": self.drag["layer_x"]
                + (float(event.x) - self.drag["start_x"]) / self.preview_scale,
                "y": self.drag["layer_y"]
                + (float(event.y) - self.drag["start_y"]) / self.preview_scale,
            }
        elif mode == "resize":
            target = self.drag["layer"]
            distance = math.hypot(
                float(event.x) - self.drag["center_x"],
                float(event.y) - self.drag["center_y"],
            )
            scale = self.drag["scale"] * distance / self.drag["start_distance"]
            changes = {
                "scale": min(self.MAX_SCALE, max(self.MIN_SCALE, scale))
            }
        elif mode == "particle_move":
            target = self.drag["clip"]
            changes = {
                "x": self.drag["clip_x"]
                + (float(event.x) - self.drag["start_x"]) / self.preview_scale,
                "y": self.drag["clip_y"]
                + (float(event.y) - self.drag["start_y"]) / self.preview_scale,
            }
        elif mode == "particle_resize":
            target = self.drag["clip"]
            distance = math.hypot(
                float(event.x) - self.drag["center_x"],
                float(event.y) - self.drag["center_y"],
            )
            scale = self.drag["scale"] * distance / self.drag["start_distance"]
            changes = {
                "scale": min(self.MAX_SCALE, max(self.MIN_SCALE, scale))
            }
        else:
            target = self.drag["clip"]
            changes = {
                "angle": math.degrees(
                    math.atan2(
                        float(event.y) - self.drag["center_y"],
                        float(event.x) - self.drag["center_x"],
                    )
                )
            }

        if self._set_properties(target, changes):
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
        particle_clip = self.get_selected_particle_clip()
        particle_geometry = self._particle_geometry_for(particle_clip)
        if particle_geometry is not None and self._particle_ray_hit(
            particle_geometry,
            event.x,
            event.y,
        ):
            cursor = "exchange"
        elif (
            tool == "Move"
            and particle_geometry is not None
            and self._inside_bounds(
                particle_geometry[1],
                event.x,
                event.y,
            )
        ):
            cursor = "fleur"
        elif (
            tool == "Resize"
            and self._particle_handle_at(particle_clip, event.x, event.y)
        ):
            cursor = "sizing"
        elif tool == "Move" and self._layer_at(event.x, event.y) is not None:
            cursor = "fleur"
        elif (
            tool == "Resize"
            and self._handle_at(self.get_selected_layer(), event.x, event.y)
        ):
            cursor = "sizing"
        elif tool == "Select" and self._layer_at(event.x, event.y) is not None:
            cursor = "hand2"
        self.canvas.configure(cursor=cursor)

    def _property_value(self, item, name):
        default = getattr(item, name)
        evaluator = getattr(item, "evaluate_property", None)
        if evaluator is None:
            return default
        return evaluator(name, self.get_current_time(), default)

    def _set_properties(self, item, changes):
        changed = False
        current_time = self.get_current_time()
        tracks = getattr(item, "keyframe_tracks", {})
        for name, value in changes.items():
            track = tracks.get(name)
            if track is not None and track.keyframes:
                existing = track.get_keyframe(current_time)
                interpolation = (
                    existing["interpolation"]
                    if existing is not None
                    else "linear"
                )
                previous = self._property_value(item, name)
                if math.isclose(previous, value, abs_tol=1e-9):
                    continue
                item.set_keyframe(
                    name,
                    current_time,
                    value,
                    interpolation,
                )
                changed = True
            else:
                previous = getattr(item, name)
                if math.isclose(previous, value, abs_tol=1e-9):
                    continue
                setattr(item, name, value)
                changed = True
        return changed
