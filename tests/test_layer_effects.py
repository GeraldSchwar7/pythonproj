import unittest

import numpy as np
from PIL import Image

from display_panel import apply_hsv_adjustment


class HueSaturationValueTests(unittest.TestCase):
    def test_hue_shift_preserves_alpha(self):
        image = Image.new("RGBA", (1, 1), (255, 0, 0, 91))

        adjusted = apply_hsv_adjustment(image, hue_shift=120)

        self.assertEqual(adjusted.getpixel((0, 0)), (0, 255, 0, 91))

    def test_saturation_and_value_adjustments_are_multiplicative(self):
        image = Image.new("RGBA", (1, 1), (64, 128, 192, 123))

        adjusted = apply_hsv_adjustment(
            image,
            saturation=0,
            value=0.5,
        )

        np.testing.assert_array_equal(
            np.asarray(adjusted),
            np.asarray([[[96, 96, 96, 123]]], dtype=np.uint8),
        )


if __name__ == "__main__":
    unittest.main()
