import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from wanit_flasher import github

FIRMWARE_REPO = "Math0XK/wanit-gateway-releases"
BIN = "wanit-gateway-v2.1.0-full.bin"


def release(tag="v2.1.0", repo=FIRMWARE_REPO, assets=(BIN, github.MANIFEST_ASSET, github.SIGNATURE_ASSET)):
    return github.Release.from_api({
        "tag_name": tag,
        "published_at": "2026-11-20T10:00:00Z",
        "prerelease": False,
        "html_url": f"https://github.com/{repo}/releases/tag/{tag}",
        "assets": [
            {"name": name, "browser_download_url": f"https://github.com/{repo}/releases/download/{tag}/{name}",
             "size": 1000, "digest": None}
            for name in assets
        ],
    })


def canonical(document) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def serve(files: dict[str, bytes]):
    """Remplace github._open : renvoie le contenu associé à la fin de l'URL demandée."""
    def fake_open(request):
        name = request.full_url.rsplit("/", 1)[-1]
        if name not in files:
            raise github.urllib.error.URLError(f"404 {name}")
        return FakeResponse(files[name])
    return mock.patch.object(github, "_open", fake_open)


class ParsingTest(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(github.parse_version("v2.1.0"), (2, 1, 0))
        self.assertEqual(github.parse_version(" 1.10.3-rc1 "), (1, 10, 3))
        self.assertGreater(github.parse_version("v1.10.0"), github.parse_version("v1.9.9"))
        self.assertEqual(github.parse_version("latest"), ())

    def test_asset_digest(self):
        asset = github.Asset.from_api({"name": "a.bin", "browser_download_url": "https://x/a.bin", "size": 3,
                                       "digest": "sha256:ABCDEF"})
        self.assertEqual(asset.sha256, "abcdef")
        asset = github.Asset.from_api({"name": "a.bin", "browser_download_url": "https://x/a.bin", "size": 3,
                                       "digest": "md5:1234"})
        self.assertIsNone(asset.sha256)

    def test_release_from_api(self):
        rel = release()
        self.assertEqual(rel.published, "2026-11-20")
        self.assertIn(BIN, rel.assets)

    def test_safe_name(self):
        self.assertEqual(github._safe_name("v2.1.0"), "v2.1.0")
        for bad in ("", ".", "..", "../x", "a/b", "a\\b", "C:", "a\x00b"):
            with self.assertRaises(github.GitHubError, msg=bad):
                github._safe_name(bad)


class DownloadTest(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.dest = Path(self._dir.name) / "fw" / BIN
        self.content = b"\xe9" + b"firmware" * 100
        self.asset = github.Asset(BIN, f"https://github.com/x/{BIN}", len(self.content), None)
        self.sha = hashlib.sha256(self.content).hexdigest()

    def tearDown(self):
        self._dir.cleanup()

    def test_downloads_and_checks_the_hash(self):
        progress = []
        with serve({BIN: self.content}):
            github.download(self.asset, self.dest, self.sha, lambda done, total: progress.append(done))
        self.assertEqual(self.dest.read_bytes(), self.content)
        self.assertEqual(progress[-1], len(self.content))
        self.assertFalse(self.dest.with_name(BIN + ".part").exists())

    def test_reuses_a_valid_file_without_network(self):
        self.dest.parent.mkdir(parents=True)
        self.dest.write_bytes(self.content)
        with serve({}):
            github.download(self.asset, self.dest, self.sha)

    def test_wrong_hash_is_refused_and_nothing_is_kept(self):
        with serve({BIN: self.content}), self.assertRaises(github.GitHubError):
            github.download(self.asset, self.dest, "0" * 64)
        self.assertFalse(self.dest.exists())
        self.assertFalse(self.dest.with_name(BIN + ".part").exists())

    def test_missing_hash_is_refused(self):
        with self.assertRaises(github.GitHubError):
            github.download(self.asset, self.dest, "")

    def test_larger_than_announced(self):
        with serve({BIN: self.content + b"x"}), self.assertRaises(github.GitHubError):
            github.download(self.asset, self.dest, self.sha)

    def test_truncated(self):
        with serve({BIN: self.content[:-1]}), self.assertRaises(github.GitHubError):
            github.download(self.asset, self.dest, self.sha)

    def test_plain_http_is_refused(self):
        request = github._request("http://example.com/a.bin")
        with self.assertRaises(github.urllib.error.URLError):
            github._open(request)


class SignedManifestTest(unittest.TestCase):
    """expected_sha256 : manifeste canonique signé ECDSA par une clé épinglée."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.key = ec.generate_private_key(ec.SECP256R1())
        pem = self.key.public_key().public_bytes(serialization.Encoding.PEM,
                                                 serialization.PublicFormat.SubjectPublicKeyInfo)
        self.pem = Path(self._dir.name) / "key.pem"
        self.pem.write_bytes(pem)
        patcher = mock.patch("wanit_flasher.paths.resource", lambda name: self.pem)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sha = "ab" * 32
        self.document = {"assets": [{"name": BIN, "size": 1000, "sha256": self.sha}],
                         "repository": FIRMWARE_REPO, "tag": "v2.1.0"}

    def tearDown(self):
        self._dir.cleanup()

    def files(self, raw: bytes, key=None):
        signature = (key or self.key).sign(raw, ec.ECDSA(hashes.SHA256()))
        return {github.MANIFEST_ASSET: raw, github.SIGNATURE_ASSET: signature}

    def expected(self, files, rel=None):
        rel = rel or release()
        with serve(files):
            return github.expected_sha256(rel, rel.assets[BIN])

    def test_valid_manifest(self):
        self.assertEqual(self.expected(self.files(canonical(self.document))), self.sha)

    def test_signature_from_another_key(self):
        other = ec.generate_private_key(ec.SECP256R1())
        with self.assertRaisesRegex(github.GitHubError, "signature"):
            self.expected(self.files(canonical(self.document), other))

    def test_tampered_manifest(self):
        files = self.files(canonical(self.document))
        files[github.MANIFEST_ASSET] = files[github.MANIFEST_ASSET].replace(b"ab", b"cd", 1)
        with self.assertRaises(github.GitHubError):
            self.expected(files)

    def test_non_canonical_json(self):
        with self.assertRaisesRegex(github.GitHubError, "canonique"):
            self.expected(self.files(json.dumps(self.document, indent=2).encode()))

    def test_manifest_of_another_tag(self):
        self.document["tag"] = "v2.0.0"
        with self.assertRaisesRegex(github.GitHubError, "version"):
            self.expected(self.files(canonical(self.document)))

    def test_manifest_of_another_repository(self):
        self.document["repository"] = "someone/else"
        with self.assertRaisesRegex(github.GitHubError, "dépôt"):
            self.expected(self.files(canonical(self.document)))

    def test_size_mismatch(self):
        self.document["assets"][0]["size"] = 999
        with self.assertRaisesRegex(github.GitHubError, "incohérent"):
            self.expected(self.files(canonical(self.document)))

    def test_unsigned_release(self):
        rel = release(assets=(BIN,))
        with self.assertRaisesRegex(github.GitHubError, "non signée"):
            github.expected_sha256(rel, rel.assets[BIN])


if __name__ == "__main__":
    unittest.main()
