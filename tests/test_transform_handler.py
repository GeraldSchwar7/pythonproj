import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from layer import Layer
from transform_handler import TransformHandler


class FakeCanvas:
    def __init__(self):
        self.bindings = {}
        self.rectangles = []

    def bind(self, sequence, callback, add=None):
        self.bindings[sequence] = (callback, add)

    def configure(self, **kwargs):
        self.cursor = kwargs.get("cursor")

    def create_rectangle(self, *coordinates, **kwargs):
        self.rectangles.append((coordinates, kwargs))

    def delete(self, _tag):
        self.rectangles.clear()

    def tag_raise(self, _tag):
        pass


class TransformHandlerTests(unittest.TestCase):
    def make_handler(self, tool, layers, selected=None, current_time=0.0):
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
        )
        handler.set_geometry(
            1.0,
            [(layer, bounds) for layer, bounds in layers],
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

if __name__ == "__main__":
    unittest.main()
