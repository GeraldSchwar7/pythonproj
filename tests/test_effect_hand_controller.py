import unittest

from effect_hand_controller import (
    EffectHandController,
    HandLandmarkSmoother,
)


class HandLandmarkSmootherTests(unittest.TestCase):
    def test_smooths_landmark_jumps(self):
        smoother = HandLandmarkSmoother(alpha=0.25)
        smoother.update({0: (0, 0), 8: (20, 40)})

        smoothed = smoother.update({0: (100, 40), 8: (60, 80)})

        self.assertEqual(smoothed[0], (25.0, 10.0))
        self.assertEqual(smoothed[8], (30.0, 50.0))

    def test_tracking_loss_resets_smoothing_history(self):
        smoother = HandLandmarkSmoother(alpha=0.25)
        smoother.update({0: (0, 0)})

        self.assertIsNone(smoother.update(None))
        self.assertEqual(smoother.update({0: (100, 40)})[0], (100.0, 40.0))

    def test_rejects_invalid_smoothing_alpha(self):
        with self.assertRaises(ValueError):
            HandLandmarkSmoother(alpha=0)


class EffectHandControllerTests(unittest.TestCase):
    @staticmethod
    def _open_hand(pinch_distance=25, wrist_angle=0):
        wrist_x, wrist_y = 100.0, 100.0
        landmarks = {
            0: (wrist_x, wrist_y),
            2: (85.0, 90.0),
            3: (80.0, 80.0),
            4: (75.0, 75.0),
            5: (80.0, 70.0),
            6: (80.0, 50.0),
            8: (80.0 + pinch_distance, 30.0),
            9: (100.0, 65.0),
            10: (100.0, 45.0),
            12: (100.0, 20.0),
            13: (120.0, 70.0),
            14: (120.0, 52.0),
            16: (120.0, 35.0),
            17: (
                140.0,
                70.0 + wrist_angle,
            ),
            18: (140.0, 55.0),
            20: (140.0, 42.0),
        }
        landmarks[4] = (
            landmarks[8][0] + pinch_distance,
            landmarks[8][1],
        )
        return landmarks

    @classmethod
    def _fist(cls):
        landmarks = cls._open_hand(pinch_distance=0)
        for tip, pip, _mcp in (
            (8, 6, 5),
            (12, 10, 9),
            (16, 14, 13),
            (20, 18, 17),
        ):
            landmarks[tip] = landmarks[pip]
        return landmarks

    def test_open_hand_distance_controls_normalized_value(self):
        controller = EffectHandController()

        control = controller.update(
            self._open_hand(pinch_distance=25),
            current_time=1.0,
        )

        self.assertTrue(control["active"])
        self.assertEqual(control["mode"], "distance")
        self.assertGreater(control["normalized_value"], 0.0)
        self.assertLess(control["normalized_value"], 1.0)

    def test_pinched_hand_rotation_reports_wrapped_delta(self):
        controller = EffectHandController()
        first = self._open_hand(pinch_distance=0)
        second = self._open_hand(pinch_distance=0, wrist_angle=20)

        controller.update(first, current_time=1.0)
        control = controller.update(second, current_time=1.03)

        self.assertEqual(control["mode"], "rotation")
        self.assertGreater(control["rotation_delta"], 0.0)

    def test_held_fist_emits_one_keyframe_trigger(self):
        controller = EffectHandController()

        first = controller.update(self._fist(), current_time=1.0)
        held = controller.update(self._fist(), current_time=1.61)
        repeated = controller.update(self._fist(), current_time=2.0)
        controller.update(self._open_hand(), current_time=2.1)
        next_hold = controller.update(self._fist(), current_time=2.2)

        self.assertFalse(first["keyframe"])
        self.assertTrue(held["keyframe"])
        self.assertFalse(repeated["keyframe"])
        self.assertFalse(next_hold["keyframe"])


if __name__ == "__main__":
    unittest.main()
