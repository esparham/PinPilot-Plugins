import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.support import driver

PLUGIN_DIR = Path(driver("ftp").__file__).parent


class _FakeContext:
    def __init__(self):
        self.published = []

    def publish(self, data):
        self.published.append(data)


class _FakeFTP:
    def __init__(self, *args, **kwargs):
        self.welcome = "220 Fake FTP ready"
        self.connected = None
        self.logged_in = None
        self.pasv = None
        self.auth_called = False
        self.prot_p_called = False
        self.cwd_target = "/"
        self.files = {"/hello.txt": b'{"ok": true}', "/notes/readme.txt": b"hello world"}
        self.dirs = {"/", "/notes"}
        self.mlsd_entries = [
            ("notes", {"type": "dir", "modify": "20261223120000"}),
            ("hello.txt", {"type": "file", "size": "12", "modify": "20261223120100"}),
        ]
        self.mlsd_error = None

    def connect(self, host="", port=0, timeout=-999, source_address=None):
        self.connected = (host, port, timeout)
        return self.welcome

    def auth(self):
        self.auth_called = True

    def login(self, user="", passwd=""):
        self.logged_in = (user, passwd)

    def prot_p(self):
        self.prot_p_called = True

    def set_pasv(self, val):
        self.pasv = val

    def cwd(self, path):
        self.cwd_target = path

    def pwd(self):
        return self.cwd_target

    def mlsd(self, path):
        if self.mlsd_error:
            raise self.mlsd_error
        return iter(self.mlsd_entries)

    def retrlines(self, cmd, callback):
        callback("drwxr-xr-x 2 user group 4096 Dec 23 12:00 notes")
        callback("-rw-r--r-- 1 user group 12 Dec 23 12:01 hello.txt")

    def retrbinary(self, cmd, callback):
        target = cmd.split(" ", 1)[1]
        callback(self.files[target])

    def storbinary(self, cmd, fp):
        target = cmd.split(" ", 1)[1]
        self.files[target] = fp.read()

    def mkd(self, path):
        self.dirs.add(path)
        return path

    def rename(self, from_path, to_path):
        self.files[to_path] = self.files.pop(from_path)

    def delete(self, path):
        self.files.pop(path)

    def rmd(self, path):
        self.dirs.remove(path)

    def quit(self):
        pass

    def close(self):
        pass


class FTPPluginTests(unittest.TestCase):
    def test_manifest_and_locales_are_valid(self):
        manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["protocol"], 2)
        self.assertEqual(manifest["plugin_id"], "pinpilot-ftp")
        device = manifest["devices"][0]
        self.assertEqual(device["kind"], "ftp")
        self.assertEqual(device["category"], "source")
        self.assertEqual(device["direction"], "source")
        self.assertEqual(device["panels"], {"source": "index.html"})

        en = json.loads((PLUGIN_DIR / "locales" / "en.json").read_text(encoding="utf-8"))
        de = json.loads((PLUGIN_DIR / "locales" / "de.json").read_text(encoding="utf-8"))
        self.assertEqual(set(en.keys()), set(de.keys()))
        for key in en:
            self.assertTrue(isinstance(en[key], str) and en[key])
            self.assertTrue(isinstance(de[key], str) and de[key])

    def test_path_sanitization_and_injection_guard(self):
        mod = driver("ftp")
        self.assertEqual(mod._sanitize_remote_path("", "/data"), "/data")
        self.assertEqual(mod._sanitize_remote_path("sub/file.txt", "/data"), "/data/sub/file.txt")
        self.assertEqual(mod._sanitize_remote_path("/abs/file.txt", "/data"), "/abs/file.txt")
        with self.assertRaises(ValueError):
            mod._sanitize_remote_path("bad\r\nQUIT", "/")
        with self.assertRaises(ValueError):
            mod._sanitize_remote_path("ok", "/bad\npath")

    def test_actions_against_mocked_ftps_client(self):
        mod = driver("ftp")
        fake = _FakeFTP()
        context = _FakeContext()
        options = {
            "host": "ftp.example.com",
            "port": 21,
            "security": "ftps_explicit",
            "username": "alice",
            "password": "secret",
            "base_path": "/",
            "passive": True,
            "verify_tls": True,
            "timeout_seconds": 10,
        }
        with patch.object(mod.ftplib, "FTP_TLS", return_value=fake):
            client = mod.open_device("ftp", options, context)

            res = client.run("test_connection", {})
            self.assertTrue(res["ok"])
            self.assertTrue(fake.auth_called)
            self.assertTrue(fake.prot_p_called)
            self.assertEqual(fake.logged_in, ("alice", "secret"))

            listed = client.run("list_directory", {"path": "/"})
            self.assertEqual(listed["count"], 2)
            self.assertEqual(listed["entries"][0]["type"], "dir")
            self.assertEqual(listed["entries"][1]["name"], "hello.txt")

            read_json = client.run("read_file", {"path": "/hello.txt", "decode": "json"})
            self.assertEqual(read_json["contents"], {"ok": True})

            read_b64 = client.run("read_file", {"path": "/notes/readme.txt", "decode": "base64"})
            self.assertEqual(base64.b64decode(read_b64["contents"]), b"hello world")

            wrote = client.run("write_file", {"path": "/new.txt", "contents": "abc", "encoding": "utf-8"})
            self.assertEqual(wrote["size"], 3)
            self.assertEqual(fake.files["/new.txt"], b"abc")

            client.run("make_directory", {"path": "/archive"})
            self.assertIn("/archive", fake.dirs)

            client.run("rename", {"from_path": "/new.txt", "to_path": "/moved.txt"})
            self.assertIn("/moved.txt", fake.files)
            self.assertNotIn("/new.txt", fake.files)

            client.run("delete_file", {"path": "/moved.txt"})
            self.assertNotIn("/moved.txt", fake.files)

            client.run("delete_directory", {"path": "/archive"})
            self.assertNotIn("/archive", fake.dirs)

        self.assertEqual(len(context.published), 9)

    def test_download_file_to_custom_host_path(self):
        mod = driver("ftp")
        fake = _FakeFTP()
        context = _FakeContext()
        with TemporaryDirectory() as tmpdir:
            options = {"host": "ftp.example.com", "security": "ftp", "download_dir": tmpdir}
            with patch.object(mod.ftplib, "FTP", return_value=fake):
                client = mod.open_device("ftp", options, context)
                # Uses default download_dir when local_path is omitted
                res1 = client.run("download_file", {"remote_path": "/hello.txt"})
                self.assertTrue(res1["ok"])
                self.assertEqual(Path(res1["local_path"]).read_bytes(), b'{"ok": true}')

                # Uses custom nested local_path and creates parent dirs
                custom_dest = Path(tmpdir) / "nested" / "custom.txt"
                res2 = client.run("download_file", {"remote_path": "/notes/readme.txt", "local_path": str(custom_dest)})
                self.assertTrue(res2["ok"])
                self.assertEqual(custom_dest.read_bytes(), b"hello world")

                # Respects overwrite=False
                with self.assertRaises(ValueError):
                    client.run("download_file", {"remote_path": "/notes/readme.txt", "local_path": str(custom_dest), "overwrite": False})

    def test_list_fallback_to_unix_list(self):
        mod = driver("ftp")
        fake = _FakeFTP()
        fake.mlsd_error = mod.ftplib.error_perm("500 MLSD not supported")
        context = _FakeContext()
        options = {"host": "ftp.example.com", "security": "ftp"}
        with patch.object(mod.ftplib, "FTP", return_value=fake):
            client = mod.open_device("ftp", options, context)
            listed = client.run("list_directory", {"path": "/"})
            self.assertEqual(listed["count"], 2)
            self.assertEqual(listed["entries"][0]["name"], "notes")
            self.assertEqual(listed["entries"][0]["type"], "dir")
            self.assertEqual(listed["entries"][1]["name"], "hello.txt")
            self.assertEqual(listed["entries"][1]["size"], 12)


if __name__ == "__main__":
    unittest.main()
