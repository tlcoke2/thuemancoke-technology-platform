import unittest

from app.security import HSTS_RECOMMENDED, ScanError, _hsts_result, normalise_target


class HstsGradingTests(unittest.TestCase):
    def test_max_age_zero_fails(self):
        passed, why, earned = _hsts_result("max-age=0", "", 20)
        self.assertIs(passed, False)
        self.assertEqual(earned, 0)
        self.assertIn("switched off", why)

    def test_missing_max_age_fails(self):
        self.assertIs(_hsts_result("includeSubDomains", "", 20)[0], False)

    def test_short_max_age_is_partial(self):
        passed, why, earned = _hsts_result("max-age=2592000", "", 20)
        self.assertIsNone(passed)
        self.assertEqual(earned, 10)
        self.assertIn("30 day", why)

    def test_long_max_age_passes(self):
        passed, _, earned = _hsts_result(f"max-age={HSTS_RECOMMENDED}; includeSubDomains", "ok", 20)
        self.assertIs(passed, True)
        self.assertEqual(earned, 20)


class TargetValidationTests(unittest.TestCase):
    def test_rejects_unsafe_targets(self):
        for target in ["http://127.0.0.1", "8.8.8.8", "http://[::1]/", "localhost",
                       "https://example.com:8443", "file:///etc/passwd", "https://user:pw@example.com"]:
            with self.subTest(target=target), self.assertRaises(ScanError):
                normalise_target(target)

    def test_normalises_bare_domain(self):
        self.assertEqual(normalise_target("Example.com"), "https://example.com/")


if __name__ == "__main__":
    unittest.main()
