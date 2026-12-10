import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import sa3_document_manager_api as api


class StatusManifestTestCase(unittest.TestCase):
    def setUp(self):
        self._original_cwd = Path.cwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(os.chdir, self._original_cwd)
        self.client = api.app.test_client()

    def _write_index(self, name, mtime):
        path = Path(name)
        path.write_bytes(b"cached index placeholder")
        os.utime(path, (mtime, mtime))

    def _get_status(self):
        # The status route must never contact the FTP server.
        with mock.patch.object(
            api.manager,
            "connect_ftp",
            side_effect=AssertionError("status route attempted a network call"),
        ):
            return self.client.get("/api/status")

    def test_manifest_shape_and_cached_index_summary(self):
        older = 1_700_000_000
        newer = older + 60
        self._write_index("meeting_index_TSGS3_998_Test.xlsx", older)
        self._write_index("meeting_index_TSGS3_999_Test.xlsx", newer)
        Path("notes.txt").write_text("not an index")
        Path("other.xlsx").write_text("also not an index")

        response = self._get_status()

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(
            set(payload),
            {"name", "version", "health", "data", "capabilities", "links"},
        )
        self.assertEqual(payload["name"], "SA3 Document Manager")
        self.assertTrue(payload["version"])
        self.assertEqual(payload["version"], api.APP_VERSION)
        self.assertIs(payload["health"]["ok"], True)
        self.assertIn("2 cached meeting indexes", payload["health"]["detail"])
        self.assertEqual(payload["data"]["counts"], {"indexes": 2})
        self.assertEqual(
            payload["data"]["updated_at"],
            datetime.fromtimestamp(newer, tz=timezone.utc).isoformat(),
        )
        self.assertEqual(payload["capabilities"], [])
        self.assertEqual(
            payload["links"],
            {
                "home": "/",
                "meetings": "/meetings",
                "filter_options": "/filter_options",
            },
        )

    def test_no_cached_index_is_still_healthy(self):
        response = self._get_status()

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertIs(payload["health"]["ok"], True)
        self.assertIn("no cached meeting index", payload["health"]["detail"].lower())
        self.assertEqual(payload["data"]["counts"], {"indexes": 0})
        self.assertIsNone(payload["data"]["updated_at"])


if __name__ == "__main__":
    unittest.main()
