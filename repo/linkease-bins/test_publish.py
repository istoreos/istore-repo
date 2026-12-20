import unittest

from publish import check_replacement


class ReplacementPolicyTest(unittest.TestCase):
    def test_identical_package_can_be_reused(self):
        check_replacement("luci-app-linkeasefull", "1.0.0-r3", "oldhash",
                          "1.0.0-r3", "oldhash")

    def test_changed_bytes_require_new_version(self):
        with self.assertRaisesRegex(ValueError, "without a version change"):
            check_replacement("luci-app-linkeasefull", "1.0.0-r3", "oldhash",
                              "1.0.0-r3", "newhash")

    def test_changed_bytes_with_new_version_are_allowed(self):
        check_replacement("luci-app-linkeasefull", "1.0.0-r3", "oldhash",
                          "1.0.0-r4", "newhash")


if __name__ == "__main__":
    unittest.main()
