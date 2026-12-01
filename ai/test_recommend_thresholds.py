import unittest

from recommend_thresholds import MIN_HOURS, mold_humidity, recommend

SETTINGS = {"humidityOn": 70, "humidityOff": 60}


def hours(temp, humidity, n=MIN_HOURS):
    return [(temp, humidity)] * n


class RecommendTest(unittest.TestCase):
    def test_needs_three_days_with_both_values(self):
        data = hours(26, 50, MIN_HOURS - 1) + [(None, 50), (26, None)]
        self.assertEqual(recommend(data, SETTINGS), ([], MIN_HOURS - 1))

    def test_mold_humidity_drops_with_temperature_and_is_clamped(self):
        self.assertEqual(mold_humidity(20), 75)
        self.assertEqual(mold_humidity(25), 70)
        self.assertEqual(mold_humidity(40), 68)
        self.assertEqual(mold_humidity(5), 80)

    def test_warm_room_starts_dehumidifier_earlier_and_keeps_gap(self):
        items, n = recommend(hours(27, 50), SETTINGS)
        self.assertEqual(n, MIN_HOURS)
        by = {i["metric"]: i for i in items}
        self.assertEqual(by["humidityHigh"]["proposed"], 63)
        self.assertEqual(by["humidityLow"]["proposed"], 53)
        self.assertEqual(by["humidityHigh"]["current"], 70)
        self.assertEqual(by["humidityHigh"]["evidenceCount"], MIN_HOURS)
        self.assertIn("27.0°C", by["humidityHigh"]["reason"])

    def test_always_humid_room_lowers_three_more_points(self):
        items, _ = recommend(hours(25, 80), SETTINGS)
        self.assertEqual({i["metric"]: i["proposed"] for i in items}, {"humidityHigh": 62, "humidityLow": 52})

    def test_cool_room_raises_threshold_within_limits(self):
        items, _ = recommend(hours(10, 40), SETTINGS)
        self.assertEqual({i["metric"]: i["proposed"] for i in items}, {"humidityHigh": 75, "humidityLow": 65})

    def test_small_difference_is_not_recommended(self):
        items, _ = recommend(hours(26, 50), {"humidityOn": 65, "humidityOff": 55})
        self.assertEqual(items, [])


if __name__ == "__main__":
    unittest.main()
