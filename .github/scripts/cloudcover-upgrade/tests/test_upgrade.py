"""Controlled boundary substitutes, not evidence of a native Homebrew run."""
import copy
import io
import json
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import upgrade as u

COMMIT = "a" * 40


def archive(path, target):
    if target.endswith("darwin"):
        data = b"\xcf\xfa\xed\xfe" + struct.pack("<I", 0x0100000C if target.startswith("aarch64") else 0x01000007) + b"\0" * 24
    else:
        data = bytearray(32)
        data[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<H", data, 18, 183 if target.startswith("aarch64") else 62)
        data = bytes(data)
    with tarfile.open(path, "w:gz") as t:
        info = tarfile.TarInfo("cloudcover")
        info.size, info.mode = len(data), 0o755
        t.addfile(info, io.BytesIO(data))


class Client:
    """Synthetic public-metadata/download boundary. No network or native Brew."""
    def __init__(self, directory):
        self.directory, self.downloads = directory, []
        assets = []
        for target in u.TARGETS:
            file = directory / (target + ".tgz")
            archive(file, target)
            name = f"cloudcover-cli-{target}.tar.gz"
            assets.append({"name": name, "state": "uploaded", "size": file.stat().st_size,
                           "digest": "sha256:" + u.sha256_file(file),
                           "browser_download_url": f"https://github.com/{u.REPO}/releases/download/cloudcover-cli-v0.5.2/{name}"})
        self.release = {"tag_name": "cloudcover-cli-v0.5.2", "draft": False, "prerelease": False,
                        "published_at": "2026-12-06T00:00:00Z", "assets": assets}
        self.commit = COMMIT

    def api(self, path):
        if path.startswith("releases/"):
            return copy.deepcopy(self.release)
        return {"object": {"type": "commit", "sha": self.commit}}

    def archive(self, url, digest, cache, size=None):
        # Deliberately substitutes the download boundary. Its old payload is
        # synthetic too; the production downloader separately verifies hashes.
        self.downloads.append(url)
        target = next(t for t in u.TARGETS if f"cloudcover-cli-{t}.tar.gz" in url)
        return self.directory / (target + ".tgz")


class Driver:
    kind = "controlled-substitute-not-native-homebrew"
    def __init__(self, directory, prepared, fail=False):
        self.formula = directory / "cloudcover.rb"
        self.formula.write_bytes(prepared.old_formula)
        self.prepared, self.fail, self.commands = prepared, fail, []

    def install(self):
        u.require(self.formula.read_bytes() == self.prepared.old_formula, "wrong old formula")
        self.commands.append(["model", "install"])

    def upgrade(self):
        u.require(self.formula.read_bytes() == self.prepared.new_formula, "wrong new formula")
        self.commands.append(["model", "upgrade"])
        if self.fail:
            raise ValueError("controlled upgrade failure")

    def observe(self, version, digest, stage):
        self.commands.append(["model", "observe", stage])
        return {"version": version, "consumer": {"kind": "controlled-substitute"}}


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.client = Client(self.root)

    def prepare(self):
        return u.prepare(self.client, COMMIT, self.root / "cache", u.TARGETS[3])

    def test_complete_bound_release_produces_only_expected_formula_bump(self):
        p = self.prepare()
        self.assertNotEqual(p.old_formula, p.new_formula)
        self.assertIn(b"version_scheme 1", p.new_formula)
        self.assertEqual(p.new_formula.count(b"cloudcover-cli-v0.5.2/"), 4)
        self.assertEqual(len(p.archive_sha256), 4)
        self.assertEqual(len(self.client.downloads), 5)

    def test_unpublished_partial_ambiguous_or_changed_release_is_not_prepared(self):
        for mutation in ("draft", "prerelease", "unpublished", "missing", "duplicate", "digest", "commit", "url"):
            with self.subTest(mutation=mutation):
                self.client = Client(self.root)
                r = self.client.release
                if mutation in ("draft", "prerelease"):
                    r[mutation] = True
                elif mutation == "unpublished":
                    r["published_at"] = None
                elif mutation == "missing":
                    r["assets"].pop()
                elif mutation == "duplicate":
                    r["assets"].append(r["assets"][0])
                elif mutation == "digest":
                    r["assets"][0]["digest"] = None
                elif mutation == "commit":
                    self.client.commit = "b" * 40
                else:
                    r["assets"][0]["browser_download_url"] += "?different"
                with self.assertRaises(ValueError):
                    self.prepare()
                self.assertFalse((self.root / "cloudcover.rb").exists())

    def test_real_cached_download_checksum_and_size_checks(self):
        client = u.PublicRelease()
        cache = self.root / "real-cache"
        cache.mkdir()
        source = self.root / (u.TARGETS[3] + ".tgz")
        digest = u.sha256_file(source)
        file = cache / digest
        file.write_bytes(source.read_bytes())
        url = self.client.release["assets"][3]["browser_download_url"]
        self.assertEqual(client.archive(url, digest, cache, file.stat().st_size), file)
        with self.assertRaises(ValueError):
            client.archive(url, digest, cache, file.stat().st_size + 1)
        file.write_bytes(b"different controlled cache contents")
        with self.assertRaises(ValueError):
            client.archive(url, digest, cache)

    def test_actual_upgrade_sequence_restores_exact_original_bytes(self):
        p = self.prepare()
        d = Driver(self.root, p)
        result = u.exercise(d, p)
        self.assertEqual(d.commands, [["model", "install"], ["model", "observe", "old"],
                                      ["model", "upgrade"], ["model", "observe", "new"]])
        self.assertEqual(d.formula.read_bytes(), p.old_formula)
        self.assertEqual(result["kind"], "controlled-substitute-not-native-homebrew")
        self.assertNotIn("homebrew_upgrade_verified", result)

    def test_upgrade_failure_also_restores_formula_without_reinstall_fallback(self):
        p = self.prepare()
        d = Driver(self.root, p, fail=True)
        with self.assertRaisesRegex(ValueError, "controlled upgrade failure"):
            u.exercise(d, p)
        self.assertEqual(d.formula.read_bytes(), p.old_formula)
        self.assertEqual(d.commands[-1], ["model", "upgrade"])

    def test_unreviewed_formula_cannot_be_overwritten(self):
        p = self.prepare()
        d = Driver(self.root, p)
        d.formula.write_bytes(b"unreviewed formula content")
        with self.assertRaisesRegex(ValueError, "review rather than overwrite"):
            u.exercise(d, p)
        self.assertEqual(d.formula.read_bytes(), b"unreviewed formula content")
        self.assertEqual(d.commands, [])

    def test_native_archives_cannot_be_mistaken_for_other_architectures(self):
        for target in u.TARGETS:
            source = self.root / (target + ".tgz")
            self.assertEqual(len(u.archive_binary(source, target)), 64)
        with self.assertRaises(ValueError):
            u.archive_binary(self.root / (u.TARGETS[0] + ".tgz"), u.TARGETS[1])

    def test_missing_homebrew_is_a_precise_external_boundary(self):
        with patch("upgrade.shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "Homebrew is not installed"):
                u.Brew(COMMIT, u.TARGETS[3])

    def test_path_shadow_and_wrong_payload_cannot_pass_installed_observation(self):
        keg = self.root / "Cellar/cloudcover/0.5.2"
        (keg / "bin").mkdir(parents=True)
        executable = keg / "bin/cloudcover"
        executable.write_bytes(b"controlled native payload substitute")
        executable.chmod(0o755)
        shadow = self.root / "shadow"
        shadow.mkdir()
        (shadow / "cloudcover").write_text("#!/bin/sh\nexit 0\n")
        (shadow / "cloudcover").chmod(0o755)
        brew = u.Brew.__new__(u.Brew)
        brew.env = {"PATH": str(shadow)}
        brew.run = lambda *args: type("Result", (), {"stdout": json.dumps({"formulae": [
            {"full_name": u.FORMULA, "version_scheme": 1, "versions": {"stable": "0.5.2"}, "installed": [{"version": "0.5.2"}]}]}) if args[0] == "info" else str(keg)})()
        with self.assertRaisesRegex(ValueError, "PATH shadows"):
            brew.observe("0.5.2", u.sha256_file(executable), "new")
        brew.env["PATH"] = str(keg / "bin")
        with self.assertRaisesRegex(ValueError, "differs from the validated"):
            brew.observe("0.5.2", "0" * 64, "new")
        with patch("upgrade.verify", return_value={"kind": "controlled-substitute"}):
            self.assertEqual(brew.observe("0.5.2", u.sha256_file(executable), "new")["version"], "0.5.2")


if __name__ == "__main__":
    unittest.main()
