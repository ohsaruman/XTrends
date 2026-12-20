import io
import os
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch


class StokerTest(unittest.TestCase):
    def invoke(self, *args, status=200, data=None, **keys):
        env = {"DISCORD_WEBHOOK_URL": "https://example.invalid/hook", **keys}
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(sys, "argv", ["stoker.py", "example", *args]),
            patch.object(sys, "stdout", io.StringIO()),
            patch.object(sys, "stderr", io.StringIO()),
            patch("dotenv.load_dotenv"),
            patch("requests.get") as self.get,
            patch("requests.post") as self.post,
        ):
            self.get.return_value.status_code = status
            self.get.return_value.json.return_value = data
            self.get.return_value.text = "private diagnostic"
            self.post.return_value.status_code = 204
            runpy.run_path(str(Path(__file__).with_name("stoker.py")))

    def test_default_keeps_its_key(self):
        self.invoke(TWITTERAPI_KEY="old", BLIPBIRD_API_KEY="new", data={"tweets": []})
        url, = self.get.call_args.args
        self.assertEqual(url, "https://api.twitterapi.io/twitter/tweet/advanced_search")
        self.assertEqual(self.get.call_args.kwargs["headers"], {"X-API-Key": "old"})

    def test_one_page(self):
        data = {"tweets": [{"text": "hello"}], "has_next_page": True, "next_cursor": "p2"}
        self.invoke("--blipbird", TWITTERAPI_KEY="old", BLIPBIRD_API_KEY="new", data=data)
        self.get.assert_called_once()
        self.assertEqual(self.get.call_args.args[0], "https://api.blipbird.com/twitter/tweet/advanced_search")
        options = self.get.call_args.kwargs
        self.assertEqual(options["headers"], {"X-API-Key": "new"})
        self.assertFalse(options["allow_redirects"])
        self.assertRegex(options["params"]["query"], r"^from:example since:.*_UTC$")
        content = self.post.call_args.kwargs["json"]["content"]
        self.assertIn("hello", content)
        self.assertIn("先頭ページ", content)

    def test_empty_page_without_old_key(self):
        self.invoke("--blipbird", BLIPBIRD_API_KEY="new", data={"tweets": []})
        self.get.assert_called_once()
        self.assertIn("取得したポスト件数: 0", self.post.call_args.kwargs["json"]["content"])

    def test_no_key_substitution(self):
        with self.assertRaises(SystemExit):
            self.invoke("--blipbird", TWITTERAPI_KEY="old")
        self.get.assert_not_called()
        self.post.assert_not_called()

    def test_error_is_not_an_empty_report(self):
        with self.assertRaises(SystemExit):
            self.invoke("--blipbird", BLIPBIRD_API_KEY="new", data={"status": "error", "tweets": []})
        self.post.assert_not_called()

    def test_gone(self):
        with self.assertRaisesRegex(SystemExit, "410"):
            self.invoke(status=410, TWITTERAPI_KEY="old")
        self.get.assert_called_once()
        content = self.post.call_args.kwargs["json"]["content"]
        self.assertIn("サービス終了", content)
        self.assertNotIn("private diagnostic", content)
