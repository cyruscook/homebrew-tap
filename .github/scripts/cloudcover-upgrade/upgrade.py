"""Ephemeral, read-only-token CI check for CloudCover 0.3.6 -> 0.5.2.

Never publishes, commits, changes Git refs, changes permissions or applies IAM.
Command receipts describe observations; they are not build attestations.
"""
import sys
sys.dont_write_bytecode = True
import argparse
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import tarfile
import urllib.error
import urllib.request

from consumer import require, verify

HERE = Path(__file__).resolve().parent
TAP = "cyruscook/tap"
FORMULA = f"{TAP}/cloudcover"
REPO = "cyruscook/cloudcover"
VERSION = "0.5.2"
TARGETS = ("aarch64-apple-darwin", "x86_64-apple-darwin",
           "aarch64-unknown-linux-gnu", "x86_64-unknown-linux-gnu")
TRUSTED = {"Formula/cloudcover.rb": "5c89201b60632d293bdafcf6e17c1649ecd75e0d",
           ".github/scripts/bump-cloudcover.py": "3c00c2cbb059b411d92f17f75a798da2c6c3cb9a"}


def pinned(path):
    data = (HERE / "reference" / path).read_bytes()
    actual = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    require(actual == TRUSTED[path], "pinned tap reference changed")
    return data


def candidate_formula(release):
    pinned(".github/scripts/bump-cloudcover.py")
    spec = importlib.util.spec_from_file_location("reference_bump", HERE / "reference/.github/scripts/bump-cloudcover.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    candidate, version = module.update(pinned("Formula/cloudcover.rb").decode(), [[release]])
    require(version == VERSION, "unexpected formula version")
    return candidate.encode()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("unexpected redirect for GitHub metadata")


class PublicRelease:
    def api(self, path):
        headers = {"User-Agent": "cloudcover-homebrew-upgrade-check", "Accept": "application/vnd.github+json"}
        # Only the ordinary read-only job token; never attach it to asset URLs.
        token = os.environ.get("GH_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}", headers=headers)
        try:
            with urllib.request.build_opener(NoRedirect).open(request, timeout=45) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            raise ValueError(f"GitHub metadata unavailable (HTTP {error.code}); nothing is approved or installed") from None

    def archive(self, url, digest, cache, size=None):
        require(re.fullmatch(r"[0-9a-f]{64}", digest) is not None, "invalid asset SHA-256")
        require(url.startswith(f"https://github.com/{REPO}/releases/download/cloudcover-cli-v"), "unexpected archive origin")
        file = cache / digest
        cache.mkdir(parents=True, exist_ok=True)
        if not file.exists():
            temporary = file.with_suffix(".part")
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cloudcover-homebrew-upgrade-check"}), timeout=90) as source, temporary.open("wb") as dest:
                    total = 0
                    while block := source.read(1024 * 1024):
                        total += len(block)
                        require(total <= 512 * 1024 * 1024, "unexpected archive size")
                        dest.write(block)
                require(sha256_file(temporary) == digest, "download checksum mismatch")
                if size is not None:
                    require(temporary.stat().st_size == size, "release asset size changed")
                temporary.replace(file)
            finally:
                temporary.unlink(missing_ok=True)
        require(sha256_file(file) == digest, "cached archive checksum mismatch")
        if size is not None:
            require(file.stat().st_size == size, "cached asset size mismatch")
        return file


def sha256_file(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as file:
        while block := file.read(1024 * 1024):
            result.update(block)
    return result.hexdigest()


def archive_binary(path, target):
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        require(len(members) == 1 and members[0].name == "cloudcover" and members[0].isfile(), "unexpected archive contents")
        require(members[0].mode & 0o111, "archive binary is not executable")
        file = archive.extractfile(members[0])
        header = file.read(32)
        digest = hashlib.sha256(header)
        while block := file.read(1024 * 1024):
            digest.update(block)
    require(len(header) == 32, "truncated binary")
    if target.endswith("apple-darwin"):
        require(header[:4] == b"\xcf\xfa\xed\xfe", "expected native 64-bit Mach-O")
        expected = 0x0100000C if target.startswith("aarch64") else 0x01000007
        require(struct.unpack_from("<I", header, 4)[0] == expected, "Mach-O architecture mismatch")
    else:
        require(header[:6] == b"\x7fELF\x02\x01", "expected 64-bit little-endian ELF")
        require(struct.unpack_from("<H", header, 18)[0] == (183 if target.startswith("aarch64") else 62), "ELF architecture mismatch")
    return digest.hexdigest()


def native_target():
    targets = {("Darwin", "arm64"): "aarch64-apple-darwin", ("Linux", "x86_64"): "x86_64-unknown-linux-gnu"}
    target = targets.get((platform.system(), platform.machine()))
    require(target is not None, "this check requires native macOS ARM64 or Linux x86_64")
    return target


@dataclass(frozen=True)
class Prepared:
    old_formula: bytes
    new_formula: bytes
    target: str
    old_binary_sha256: str
    new_binary_sha256: str
    release_commit: str
    archive_sha256: dict


def prepare(client, expected_commit, cache, target):
    """Finish public release + all four archive validation before formula writes."""
    require(re.fullmatch(r"[0-9a-f]{40}", expected_commit) is not None, "expected published tag commit is required")
    release = client.api(f"releases/tags/cloudcover-cli-v{VERSION}")
    require(release.get("tag_name") == f"cloudcover-cli-v{VERSION}" and release.get("draft") is False
            and release.get("prerelease") is False and bool(release.get("published_at")), "release is not published/stable")
    ref = client.api(f"git/ref/tags/cloudcover-cli-v{VERSION}")["object"]
    require(re.fullmatch(r"[0-9a-f]{40}", ref.get("sha", "")) is not None, "invalid tag object SHA")
    if ref["type"] == "tag":
        ref = client.api(f"git/tags/{ref['sha']}")["object"]
    require(ref["type"] == "commit" and ref["sha"] == expected_commit, "published tag/source commit mismatch")
    names = [a.get("name") for a in release.get("assets", [])]
    expected = [f"cloudcover-cli-{target}.tar.gz" for target in TARGETS]
    require(all(names.count(name) == 1 for name in expected), "missing or ambiguous Homebrew assets")
    binaries, digests = {}, {}
    for target_name in TARGETS:
        name = f"cloudcover-cli-{target_name}.tar.gz"
        asset = next(a for a in release["assets"] if a["name"] == name)
        url = f"https://github.com/{REPO}/releases/download/cloudcover-cli-v{VERSION}/{name}"
        digest = asset.get("digest", "")
        require(asset.get("state") == "uploaded" and re.fullmatch(r"sha256:[0-9a-f]{64}", digest or "") is not None, "incomplete asset/digest")
        require(asset.get("browser_download_url") == url and isinstance(asset.get("size"), int) and asset["size"] > 0, "unexpected asset URL/size")
        file = client.archive(url, digest[7:], cache, asset["size"])
        binaries[target_name] = archive_binary(file, target_name)
        digests[name] = digest[7:]
    old = pinned("Formula/cloudcover.rb")
    pattern = re.compile(r'url "(https://github\.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0\.3\.6/cloudcover-cli-' + re.escape(target) + r'\.tar\.gz)"\s+(?:version "0\.3\.6"\s+)?sha256 "([0-9a-f]{64})"')
    matches = pattern.findall(old.decode())
    require(len(matches) == 1, "old native archive is not bound to the pinned formula")
    url, digest = matches[0]
    old_binary = archive_binary(client.archive(url, digest, cache), target)
    return Prepared(old, candidate_formula(release), target, old_binary, binaries[target], expected_commit, digests)


class Brew:
    kind = "native-homebrew-observation"

    def __init__(self, expected_head, target):
        self.commands = []
        self.env = dict(os.environ, HOMEBREW_NO_AUTO_UPDATE="1", HOMEBREW_NO_INSTALL_FROM_API="1",
                        HOMEBREW_NO_INSTALL_CLEANUP="1", HOMEBREW_NO_ANALYTICS="1", GIT_OPTIONAL_LOCKS="0")
        self.executable = shutil.which("brew")
        require(self.executable is not None, "Homebrew is not installed")
        prefix = self.run("--prefix").stdout.strip()
        require(prefix == ("/opt/homebrew" if target.endswith("darwin") else "/home/linuxbrew/.linuxbrew"), "unsupported/non-native Homebrew prefix")
        self.prefix = Path(prefix)
        self.tap = Path(self.run("--repository", TAP).stdout.strip()).resolve(strict=True)
        self.formula = self.tap / "Formula/cloudcover.rb"
        require(self.formula.is_file() and not self.formula.is_symlink() and not self.formula.stat().st_mode & 0o111, "formula is not regular/non-executable")
        git = lambda *args: subprocess.check_output(["git", "-c", "core.fsmonitor=false", "-C", str(self.tap), *args], env=self.env, text=True).strip()
        require(git("rev-parse", "HEAD") == expected_head, "tap checkout/source head mismatch")
        require(git("status", "--porcelain") == "", "tap checkout is dirty")
        require(self.run("list", "--versions", "--formula", FORMULA, allowed=(0, 1)).stdout.strip() == "", "use a fresh CI prefix; CloudCover is already installed")

    def run(self, *args, allowed=(0,)):
        self.commands.append(["brew", *args])
        result = subprocess.run([self.executable, *args], env=self.env, capture_output=True, text=True, timeout=900)
        require(result.returncode in allowed, f"brew {args[0]} failed: {result.stderr}")
        return result

    def install(self):
        self.run("install", "--formula", FORMULA)

    def upgrade(self):
        self.run("upgrade", "--formula", FORMULA)

    def observe(self, version, digest, stage):
        info = json.loads(self.run("info", "--json=v2", "--formula", FORMULA).stdout)["formulae"]
        require(len(info) == 1 and info[0].get("full_name") == FORMULA and info[0].get("version_scheme") == 1, "wrong formula identity/version scheme")
        require(info[0]["versions"]["stable"] == version, "wrong formula version")
        require(any(row["version"] == version for row in info[0]["installed"]), "expected version is not installed")
        prefix = Path(self.run("--prefix", FORMULA).stdout.strip()).resolve(strict=True)
        require(prefix.parent.name == "cloudcover" and prefix.name == version, "opt prefix does not select the expected keg")
        binary = (prefix / "bin/cloudcover").resolve(strict=True)
        path_binary = shutil.which("cloudcover", path=self.env.get("PATH"))
        require(path_binary is not None and Path(path_binary).resolve(strict=True) == binary, "PATH shadows the upgraded Homebrew executable")
        require(sha256_file(binary) == digest, "installed executable differs from the validated native release asset")
        result = verify(path_binary, stage)
        return {"version": version, "keg": str(prefix), "path_executable": path_binary, "consumer": result}


def exercise(brew, prepared):
    """Only this transaction mutates the ephemeral local formula; always restore."""
    original = brew.formula.read_bytes()
    require(original in (prepared.old_formula, prepared.new_formula), "tap formula differs from the exact bounded bump; review rather than overwrite")
    try:
        brew.formula.write_bytes(prepared.old_formula)
        brew.install()
        old = brew.observe("0.3.6", prepared.old_binary_sha256, "old")
        brew.formula.write_bytes(prepared.new_formula)
        brew.upgrade()
        new = brew.observe(VERSION, prepared.new_binary_sha256, "new")
    finally:
        brew.formula.write_bytes(original)
    require(brew.formula.read_bytes() == original, "formula restoration failed")
    return {"kind": brew.kind, "publish_allowed": False, "release_commit": prepared.release_commit, "target": prepared.target,
            "archive_sha256": prepared.archive_sha256, "old": old, "new": new,
            "formula_restored_sha256": hashlib.sha256(original).hexdigest(), "commands": brew.commands}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-release-commit", required=True)
    parser.add_argument("--expected-tap-head", required=True)
    parser.add_argument("--target", choices=[TARGETS[0], TARGETS[3]], required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    require(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REPOSITORY") == "cyruscook/homebrew-tap", "run only in the ephemeral tap CI job, never an existing user installation")
    require(re.fullmatch(r"[0-9a-f]{40}", args.expected_tap_head) is not None, "expected immutable tap source head is required")
    require(native_target() == args.target, "runner is not the requested native architecture")
    temporary = Path(os.environ["RUNNER_TEMP"]).resolve()
    workspace = Path(os.environ["GITHUB_WORKSPACE"]).resolve()
    require(not temporary.is_relative_to(workspace), "cache/receipts must be outside the tap checkout")
    require(args.receipt.resolve().is_relative_to(temporary), "receipt must be in RUNNER_TEMP")
    prepared = prepare(PublicRelease(), args.expected_release_commit, temporary / "cloudcover-upgrade-assets", args.target)
    brew = Brew(args.expected_tap_head, args.target)
    result = exercise(brew, prepared)
    result["tap_source_head"] = args.expected_tap_head
    result["homebrew_upgrade_verified"] = True
    args.receipt.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Verified native {args.target}: Homebrew 0.3.6 -> {VERSION}; formula restored; no publication performed")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(f"Upgrade verification unavailable/failed: {error}", file=sys.stderr)
        raise SystemExit(1)
