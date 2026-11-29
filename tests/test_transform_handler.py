import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from layer import Layer
from particle_clip import ParticleClip
from transform_handler import TransformHandler


class FakeCanvas:
    def __init__(self):
        self.bindings = {}
        self.rectangles = []
        self.lines = []

    def bind(self, sequence, callback, add=None):
        self.bindings[sequence] = (callback, add)

    def configure(self, **kwargs):
        self.cursor = kwargs.get("cursor")

    def create_rectangle(self, *coordinates, **kwargs):
        self.rectangles.append((coordinates, kwargs))

    def create_line(self, *coordinates, **kwargs):
        self.lines.append((coordinates, kwargs))

    def delete(self, _tag):
        self.rectangles.clear()
        self.lines.clear()

    def tag_raise(self, _tag):
        pass


class TransformHandlerTests(unittest.TestCase):
    def make_handler(
        self,
        tool,
        layers,
        selected=None,
        current_time=0.0,
        particle=None,
        particle_bounds=None,
    ):
        canvas = FakeCanvas()
        selected_layer = [selected]
        changed = Mock()
        finished = Mock()
        handler = TransformHandler(
            canvas,
            get_tool=lambda: tool[0],
            get_selected_layer=lambda: selected_layer[0],
            get_current_time=lambda: current_time,
            select_layer=lambda layer: selected_layer.__setitem__(0, layer),
            on_transform_changed=changed,
            on_transform_finished=finished,
            get_selected_particle_clip=lambda: particle,
        )
        handler.set_geometry(
            1.0,
            [(layer, bounds) for layer, bounds in layers],
            particle_bounds,
        )
        return handler, selected_layer, changed, finished

    def test_select_clicks_topmost_layer_and_blank_area_clears_selection(self):
        lower = Layer("Lower")
        upper = Layer("Upper")
        handler, selected, _changed, _finished = self.make_handler(
            ["Select"],
            [
                (lower, (0, 0, 100, 100)),
                (upper, (25, 25, 75, 75)),
            ],
        )

        handler._on_pointer_press(SimpleNamespace(x=50, y=50))
        self.assertIs(selected[0], upper)
        handler._on_pointer_press(SimpleNamespace(x=150, y=150))
        self.assertIsNone(selected[0])

    def test_move_drag_converts_preview_delta_and_finishes_one_edit(self):
        layer = Layer("Video")
        handler, selected, changed, finished = self.make_handler(
            ["Move"],
            [(layer, (90, 90, 110, 110))],
        )
        handler.set_geometry(0.5, [(layer, (90, 90, 110, 110))])

        handler._on_pointer_press(SimpleNamespace(x=100, y=100))
        self.assertIs(selected[0], layer)
        handler._on_pointer_drag(SimpleNamespace(x=110, y=105))
        handler._on_pointer_release(SimpleNamespace(x=110, y=105))

        self.assertEqual((layer.x, layer.y), (20.0, 10.0))
        changed.assert_called_once_with()
        finished.assert_called_once_with()

    def test_drag_target_hit_testing_matches_move_and_resize_controls(self):
        layer = Layer("Video")
        move_handler, _selected, _changed, _finished = self.make_handler(
            ["Move"],
            [(layer, (90, 90, 110, 110))],
        )
        resize_handler, _selected, _changed, _finished = self.make_handler(
            ["Resize"],
            [(layer, (90, 90, 110, 110))],
            selected=layer,
        )

        self.assertTrue(move_handler.contains_drag_target(100, 100))
        self.assertFalse(move_handler.contains_drag_target(150, 150))
        self.assertTrue(resize_handler.contains_drag_target(110, 110))
        self.assertFalse(resize_handler.contains_drag_target(100, 100))

    def test_resize_drag_scales_selected_layer_uniformly(self):
        layer = Layer("Still")
        handler, selected, changed, finished = self.make_handler(
            ["Resize"],
            [(layer, (90, 90, 110, 110))],
            selected=layer,
        )

        handler._on_pointer_press(SimpleNamespace(x=110, y=110))
        handler._on_pointer_drag(SimpleNamespace(x=120, y=120))
        handler._on_pointer_release(SimpleNamespace(x=120, y=120))

        self.assertIs(selected[0], layer)
        self.assertAlmostEqual(layer.scale, 2.0)
        changed.assert_called_once_with()
        finished.assert_called_once_with()

    def test_move_updates_existing_keyframe_track_at_playhead(self):
        layer = Layer("Animated")
        layer.set_keyframe("x", 0.0, 0.0)
        layer.set_keyframe("x", 2.0, 20.0)
        handler, _selected, _changed, _finished = self.make_handler(
            ["Move"],
            [(layer, (90, 90, 110, 110))],
            current_time=1.0,
        )

        handler._on_pointer_press(SimpleNamespace(x=100, y=100))
        handler._on_pointer_drag(SimpleNamespace(x=110, y=100))

        self.assertEqual(layer.x, 0)
        self.assertEqual(layer.evaluate_property("x", 1.0), 20.0)
        self.assertEqual(
            layer.keyframe_tracks["x"].get_keyframe(1.0)["interpolation"],
            "linear",
        )

    def test_selected_particle_source_is_highlighted_with_direction_ray(self):
        clip = ParticleClip(seed=1)
        handler, _selected, _changed, _finished = self.make_handler(
            ["Select"],
            [],
            particle=clip,
            particle_bounds=[
                (clip, (80, 80, 120, 120), (100, 100), (100, 50))
            ],
        )

        self.assertTrue(
            any(
                options.get("fill") == "#ff8ab5"
                for _coordinates, options in handler.canvas.rectangles
            )
        )
        self.assertEqual(len(handler.canvas.lines), 1)

    def test_move_drag_moves_selected_particle_source_in_project_units(self):
        clip = ParticleClip(seed=1)
        bounds = (90, 90, 110, 110)
        handler, _selected, changed, finished = self.make_handler(
            ["Move"],
            [],
            particle=clip,
            particle_bounds=[
                (clip, bounds, (100, 100), (100, 50))
            ],
        )
        handler.set_geometry(
            0.5,
            [],
            [(clip, bounds, (100, 100), (100, 50))],
        )

        handler._on_pointer_press(SimpleNamespace(x=100, y=100))
        handler._on_pointer_drag(SimpleNamespace(x=110, y=105))
        handler._on_pointer_release(SimpleNamespace(x=110, y=105))

        self.assertEqual((clip.x, clip.y), (20.0, 10.0))
        changed.assert_called_once_with()
        finished.assert_called_once_with()

    def test_dragging_particle_direction_ray_updates_angle(self):
        clip = ParticleClip(seed=1)
        geometry = (clip, (90, 90, 110, 110), (100, 100), (100, 50))
        handler, _selected, changed, finished = self.make_handler(
            ["Move"],
            [],
            particle=clip,
            particle_bounds=[geometry],
        )

        handler._on_pointer_press(SimpleNamespace(x=100, y=50))
        handler._on_pointer_drag(SimpleNamespace(x=150, y=150))
        handler._on_pointer_release(SimpleNamespace(x=150, y=150))

        self.assertAlmostEqual(clip.angle, 45.0)
        changed.assert_called_once_with()
        finished.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
