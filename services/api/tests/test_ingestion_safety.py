import unittest

from app.routers.ingestion import _safe_storage_filename


class IngestionSafetyTests(unittest.TestCase):
    def test_storage_filename_discards_path_components(self):
        self.assertEqual(_safe_storage_filename("../../secret.csv"), "secret.csv")
        self.assertEqual(_safe_storage_filename(r"C:\\temp\\assays.xlsx"), "assays.xlsx")

    def test_empty_filename_gets_safe_fallback(self):
        self.assertEqual(_safe_storage_filename(""), "unknown")
        self.assertEqual(_safe_storage_filename(None), "unknown")


if __name__ == "__main__":
    unittest.main()
