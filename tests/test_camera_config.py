"""Check per-connector installation and rollback on a two-camera QNX config."""

import unittest

from scripts.configure_ov5647 import block, transform


def connector(unit, bus, tuning):
    return f"""begin SENSOR_UNIT_{unit}
    type = external_camera
    name = imx708
    address = /usr/lib/libimx708_external_camera.so,1
    use_hardware_capture = true
    i2c_path = /dev/i2c{bus}
    default_video_resolution = 2304, 1296
    default_video_format = nv12
    default_video_framerate = 30
    algorithm_config = /etc/config/sensor/rpi5/rpi5_algorithm_imx708.json, imx708
end SENSOR_UNIT_{unit}
begin ISP_TUNING_{tuning}
    sensor_units = SENSOR_UNIT_{unit}
end ISP_TUNING_{tuning}
"""


STOCK = connector(3, 6, 1) + connector(4, 4, 2)


class CameraConfigTest(unittest.TestCase):
    def test_select_one_connector_and_preserve_other(self):
        for unit, other in ((3, 4), (4, 3)):
            with self.subTest(unit=unit):
                result = transform(STOCK, STOCK, unit)
                active = block(result, f"SENSOR_UNIT_{unit}").group()
                self.assertIn("address = /usr/lib/libov5647_external_camera.so,1", active)
                self.assertIn("1536, 864", active)
                self.assertNotIn("algorithm_config", active)
                self.assertNotIn(f"begin ISP_TUNING_{unit - 2}", result)
                for name in (f"SENSOR_UNIT_{other}", f"ISP_TUNING_{other - 2}"):
                    self.assertEqual(block(STOCK, name).group(), block(result, name).group())
                self.assertEqual(transform(result, STOCK, unit), result)
                self.assertEqual(transform(result, STOCK, unit, rollback=True), STOCK)

    def test_upgrades_and_rollback_preserve_other_edits(self):
        first = transform(STOCK, STOCK, 4)
        second = transform(first, first, 3)
        current = "# local operator comment\n" + second
        reset4 = transform(current, STOCK, 4, rollback=True)
        self.assertEqual(reset4, "# local operator comment\n" + transform(STOCK, STOCK, 3))
        self.assertEqual(transform(reset4, first, 3, rollback=True), "# local operator comment\n" + STOCK)

    def test_reject_unknown_connector_or_tuning(self):
        bad_bus = STOCK.replace("/dev/i2c4", "/dev/i2c99")
        with self.assertRaises(ValueError):
            transform(bad_bus, bad_bus, 4)
        custom = STOCK.replace("sensor_units = SENSOR_UNIT_4", "sensor_units = SENSOR_UNIT_4,SENSOR_UNIT_3")
        with self.assertRaises(ValueError):
            transform(custom, custom, 4)
        active = transform(STOCK, STOCK, 4).replace("name = ov5647", "name = local")
        with self.assertRaises(ValueError):
            transform(active, STOCK, 4, rollback=True)
