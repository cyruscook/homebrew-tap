"""Trusted-main CloudCover release readiness; never executes PR code.

Native jobs use read-only tokens. Only publish() receives the existing updater
App token, after independently repeating all read-side admission checks.
"""
import argparse
import base64
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "cloudcover-upgrade"))
import upgrade as u
from consumer import MISSING

spec = importlib.util.spec_from_file_location("bump", HERE.parent / "bump-cloudcover.py")
bump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bump)
TAP = "cyruscook/homebrew-tap"
BOT = "cyruscook-homebrew-tap-updater[bot]"
FALLBACK_PR = 31  # Relevant release/upgrade thread; no Issues-write permission.
APP = 15368  # Configured GitHub Actions integration, not a name-only check.
TARGETS = ("aarch64-apple-darwin", "x86_64-unknown-linux-gnu")
REQUIRED = {"autobump-tests", "test-bot (macos-26)",
            "test-bot (ubuntu-latest, ghcr.io/homebrew/brew:main, --privileged)"}
KNOWN_RULES = {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def version(text):
    u.require(re.fullmatch(r"\d+\.\d+\.\d+", text or ""), "invalid-version")
    return tuple(map(int, text.split(".")))


class API:
    def __init__(self, token=None):
        self.token = token

    def request(self, path, method="GET", body=None):
        u.require(path.startswith(f"repos/{TAP}/") or path.startswith("repos/cyruscook/cloudcover/")
                  or path == "graphql", "unexpected-api-target")
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "cloudcover-readiness"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request("https://api.github.com/" + path, method=method,
                                         headers=headers, data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.build_opener(u.NoRedirect).open(request, timeout=45) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            # Do not copy response bodies, signed URLs or credentials to alerts.
            raise ValueError(f"github-http-{error.code}") from None

    def get(self, path):
        return self.request(f"repos/{TAP}/{path}")

    def pages(self, path, field=None):
        result = []
        for page in range(1, 11):
            value = self.get(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
            rows = value[field] if field else value
            result.extend(rows)
            if len(rows) < 100:
                return result
        raise ValueError("pagination-limit")


def formula_at(api, source):
    row = api.get(f"contents/Formula/cloudcover.rb?ref={source}")
    u.require(row["type"] == "file", "formula-not-regular")
    data = base64.b64decode(row["content"], validate=False)
    tree = api.get(f"git/trees/{source}?recursive=1")
    entries = [x for x in tree["tree"] if x["path"] == "Formula/cloudcover.rb"]
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    u.require(not tree["truncated"] and len(entries) == 1 and entries[0]["type"] == "blob"
              and entries[0]["mode"] == "100644" and entries[0]["sha"] == blob, "formula-mode-or-tree-mismatch")
    return data


def configured_checks(rules):
    # Changed protection semantics need review; never weaken or bypass them.
    u.require({r["type"] for r in rules} == KNOWN_RULES and len(rules) == 4, "unreviewed-rules")
    pr = next(r["parameters"] for r in rules if r["type"] == "pull_request")
    u.require(pr["required_approving_review_count"] == 0 and not pr["required_reviewers"]
              and not pr["require_code_owner_review"] and not pr["require_last_push_approval"]
              and pr["require_extra_approval_for_unattributed_changes"]
              and pr["allowed_merge_methods"] == ["squash"], "human-review-or-rule-change")
    checks = next(r["parameters"]["required_status_checks"] for r in rules if r["type"] == "required_status_checks")
    u.require(len(checks) == len(REQUIRED) and {x["context"] for x in checks} == REQUIRED
              and all(x["integration_id"] == APP for x in checks), "unreviewed-check-integrations")
    return checks


def check_state(checks, head):
    bound = []
    for name in sorted(REQUIRED):
        rows = [x for x in checks if x["name"] == name]
        if not rows:
            return "pending", []
        u.require(len(rows) == 1, "ambiguous-check")
        row = rows[0]
        u.require(row["head_sha"] == head and row["app"]["id"] == APP, "untrusted-check")
        if row["status"] != "completed":
            return "pending", []
        if row["conclusion"] != "success":
            return "failed-check", []
        bound.append({"id": row["id"], "name": name, "head": head, "app": APP})
    return "ready", bound


def release_info(api, baseline):
    pages = []
    for page in range(1, 11):
        rows = api.request(f"repos/cyruscook/cloudcover/releases?per_page=100&page={page}")
        pages.append(rows)
        if len(rows) < 100:
            break
    else:
        raise ValueError("release-pagination-limit")
    stable = [r for page in pages for r in page if r["draft"] is False and r["prerelease"] is False]
    u.require(all(not r["tag_name"].startswith("cloudcover-cli-v") or
                  re.fullmatch(r"cloudcover-cli-v\d+\.\d+\.\d+", r["tag_name"]) for r in stable), "unsupported-release-version")
    releases = [r for r in stable if re.fullmatch(r"cloudcover-cli-v\d+\.\d+\.\d+", r["tag_name"])
                and r["draft"] is False and r["prerelease"] is False]
    u.require(bool(releases), "no-stable-release")
    release = max(releases, key=lambda r: version(r["tag_name"].removeprefix("cloudcover-cli-v")))
    candidate = release["tag_name"].removeprefix("cloudcover-cli-v")
    current = set(re.findall(r"/cloudcover-cli-v(\d+\.\d+\.\d+)/", baseline.decode()))
    u.require(len(current) == 1, "inconsistent-baseline")
    if version(candidate) <= version(current.pop()):
        return None
    u.require(sum(r["tag_name"] == release["tag_name"] for r in releases) == 1, "ambiguous-release")
    u.require(bool(release.get("published_at")), "unpublished-release")
    ref = api.request(f"repos/cyruscook/cloudcover/git/ref/tags/{release['tag_name']}")["object"]
    if ref["type"] == "tag":
        ref = api.request(f"repos/cyruscook/cloudcover/git/tags/{ref['sha']}")["object"]
    u.require(ref["type"] == "commit" and re.fullmatch(r"[0-9a-f]{40}", ref["sha"]), "invalid-release-source")
    commit = api.request(f"repos/cyruscook/cloudcover/commits/{ref['sha']}")
    u.require(commit["commit"]["verification"]["verified"] is True, "unsigned-release-source")
    # Inspection/completion run on Ubuntu with Python >=3.11. Native jobs don't
    # call this parser; no extra dependency is installed into the tap package.
    import tomllib
    def cargo(path):
        row = api.request(f"repos/cyruscook/cloudcover/contents/{path}?ref={ref['sha']}")
        u.require(row["type"] == "file", "invalid-release-manifest")
        return tomllib.loads(base64.b64decode(row["content"]).decode())
    package = cargo("crates/cloudcover-cli/Cargo.toml")["package"]
    u.require(package["name"] == "cloudcover-cli", "unexpected-release-package")
    declared = package["version"]
    if declared == {"workspace": True}:
        declared = cargo("Cargo.toml")["workspace"]["package"]["version"]
    u.require(declared == candidate, "release-source-version-mismatch")
    comparison = api.request(f"repos/cyruscook/cloudcover/compare/{ref['sha']}...main")
    u.require(comparison["status"] in ("ahead", "identical") and comparison["merge_base_commit"]["sha"] == ref["sha"],
              "release-not-from-main")
    names = [a["name"] for a in release["assets"]]
    assets = {}
    pending_assets = False
    for target in u.TARGETS:
        name = f"cloudcover-cli-{target}.tar.gz"
        u.require(names.count(name) <= 1, "ambiguous-release-asset")
        if name not in names:
            pending_assets = True
            continue
        row = next(a for a in release["assets"] if a["name"] == name)
        url = f"https://github.com/cyruscook/cloudcover/releases/download/{release['tag_name']}/{name}"
        u.require(row["browser_download_url"] == url, "unexpected-release-asset-url")
        if row["state"] != "uploaded" or not row.get("digest"):
            pending_assets = True
            continue
        u.require(re.fullmatch(r"sha256:[0-9a-f]{64}", row["digest"])
                  and isinstance(row["size"], int) and 0 < row["size"] < 512 * 1024 * 1024, "incomplete-release-asset")
        assets[target] = {"url": url, "sha256": row["digest"][7:], "size": row["size"]}
    formula = None if pending_assets else bump.update(baseline.decode(), [[release]])[0]
    return {"version": candidate, "release_commit": ref["sha"], "assets": assets,
            "published_at": release["published_at"], "formula": formula, "pending_assets": pending_assets}


def validate_pr_state(detail, head, require_ready=False):
    """Draft is an admission state, not evidence that protection rules passed."""
    u.require(detail["head"]["sha"] == head and detail["mergeable"] is True,
              "stale-or-conflicting-pr")
    if require_ready:
        u.require(detail["draft"] is False and detail["mergeable_state"] == "clean",
                  "post-ready-protections-not-clean")
    else:
        allowed = {"clean", "blocked", "draft"} if detail["draft"] is True else {"clean"}
        u.require(detail["mergeable_state"] in allowed, "unrecognized-pr-state")


def decide(api, source, now=None, require_ready=False):
    """Pure reads, including exact current-main/PR/merge/formula/check bindings."""
    now = now or dt.datetime.now(dt.timezone.utc)
    u.require(re.fullmatch(r"[0-9a-f]{40}", source), "invalid-source")
    u.require(api.get("branches/main")["commit"]["sha"] == source, "stale-main")
    baseline = formula_at(api, source)
    release = release_info(api, baseline)
    if release is None:
        return {"phase": "idle", "source": source}
    version(release["version"])
    plan = {**release, "source": source, "baseline": baseline.decode(), "phase": "pending", "alert": False,
            "pr": FALLBACK_PR, "head": None, "reason": "awaiting-publication"}
    age = now - dt.datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))
    if release["pending_assets"]:
        plan.update(reason="awaiting-complete-homebrew-assets", alert=age >= dt.timedelta(hours=2))
        return plan
    prs = api.pages(f"pulls?state=open&head=cyruscook:bump-cloudcover-{release['version']}")
    if not prs:
        plan["alert"] = age >= dt.timedelta(hours=2)
        return plan
    u.require(len(prs) == 1, "ambiguous-bump-pr")
    pr = prs[0]
    u.require(pr["user"]["login"] == BOT and pr["user"]["type"] == "Bot"
              and pr["head"]["repo"]["full_name"] == TAP and pr["base"]["ref"] == "main"
              and pr["head"]["ref"] == f"bump-cloudcover-{release['version']}", "untrusted-bump-pr")
    plan.update(pr=pr["number"], head=pr["head"]["sha"])
    files = api.pages(f"pulls/{pr['number']}/files")
    u.require(len(files) == 1 and files[0]["filename"] == "Formula/cloudcover.rb"
              and files[0]["status"] == "modified", "not-formula-only")
    u.require(formula_at(api, plan["head"]) == release["formula"].encode(), "unexpected-formula")
    configured_checks(api.get("rules/branches/main"))
    reviews = api.pages(f"pulls/{pr['number']}/reviews")
    latest = {}
    for row in reviews:
        if row["state"] in ("APPROVED", "CHANGES_REQUESTED"):
            latest[row["user"]["login"]] = row["state"]
    u.require("CHANGES_REQUESTED" not in latest.values(), "changes-requested")
    # REST review comments cannot prove resolution. Query every thread; do not
    # silently ignore pagination or substitute comment absence for resolution.
    threads = api.request("graphql", "POST", {"query": "query($n:Int!){repository(owner:\"cyruscook\",name:\"homebrew-tap\"){pullRequest(number:$n){reviewThreads(first:100){nodes{isResolved} pageInfo{hasNextPage}}}}}",
                                               "variables": {"n": pr["number"]}})
    rows = threads["data"]["repository"]["pullRequest"]["reviewThreads"]
    u.require(not rows["pageInfo"]["hasNextPage"] and all(x["isResolved"] for x in rows["nodes"]), "unresolved-or-unbounded-threads")
    state, bound = check_state(api.pages(f"commits/{plan['head']}/check-runs", "check_runs"), plan["head"])
    if state != "ready":
        plan.update(reason=state, alert=state == "failed-check" or age >= dt.timedelta(hours=2))
        return plan
    detail = api.get(f"pulls/{pr['number']}")
    validate_pr_state(detail, plan["head"], require_ready)
    merge = detail["merge_commit_sha"]
    comparison = api.get(f"compare/{source}...{merge}")
    changed = comparison["files"]
    u.require(comparison["merge_base_commit"]["sha"] == source and len(changed) == 1
              and changed[0]["filename"] == "Formula/cloudcover.rb" and changed[0]["status"] == "modified"
              and formula_at(api, merge) == release["formula"].encode(), "untrusted-merge-tree")
    plan.update(phase="native", reason="checks-passed", checks=bound, merge=merge)
    return plan


def native(plan, target, output):
    """Only trusted main code plus validated official release data is executed."""
    u.require(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REPOSITORY") == TAP
              and os.environ.get("GITHUB_REF") == "refs/heads/main", "native-main-ci-only")
    u.require(plan["phase"] == "native" and target in TARGETS and u.native_target() == target, "invalid-native-plan")
    temporary = Path(os.environ["RUNNER_TEMP"]).resolve()
    u.require(output.resolve().is_relative_to(temporary), "receipt-outside-runner-temp")
    client, binaries = u.PublicRelease(), {}
    for arch, row in plan["assets"].items():
        binaries[arch] = u.archive_binary(client.archive(row["url"], row["sha256"], temporary / "release-cache", row["size"]), arch)
    brew = u.Brew(plan["source"], target)
    baseline = plan["baseline"].encode()
    original = brew.formula.read_bytes()
    u.require(original == baseline, "baseline-source-mismatch")
    matches = re.findall(r'url "([^"]+/cloudcover-cli-' + re.escape(target) + r'\.tar\.gz)"\s+(?:version "[^"]+"\s+)?sha256 "([0-9a-f]{64})"', plan["baseline"])
    u.require(len(matches) == 1, "ambiguous-baseline-archive")
    url, digest = matches[0]
    old_version = re.search(r"/cloudcover-cli-v(\d+\.\d+\.\d+)/", url)[1]
    u.require(version(old_version) >= version("0.5.2") and version(plan["version"]) > version(old_version), "unsupported-upgrade-baseline")
    old_binary = u.archive_binary(client.archive(url, digest, temporary / "release-cache"), target)
    try:
        brew.install()
        old = brew.observe(old_version, old_binary, "new")
        brew.formula.write_text(plan["formula"])
        brew.upgrade()
        new = brew.observe(plan["version"], binaries[target], "new")
    finally:
        brew.formula.write_bytes(original)
    output.write_text(json.dumps({"source": plan["source"], "head": plan["head"], "release_commit": plan["release_commit"],
                                  "version": plan["version"], "target": target, "old": old, "new": new,
                                  "formula_sha256": sha(plan["formula"].encode()), "formula_restored": brew.formula.read_bytes() == original,
                                  "driver": brew.kind,
                                  "homebrew_upgrade_verified": brew.kind == "native-homebrew-observation"}) + "\n")


def native_receipts(api, plan, run_id):
    run = api.get(f"actions/runs/{run_id}")
    u.require(run["head_sha"] == plan["source"] and run["path"] == ".github/workflows/cloudcover-readiness.yml"
              and run["head_repository"]["full_name"] == TAP, "untrusted-native-workflow")
    jobs = api.pages(f"actions/runs/{run_id}/jobs", "jobs")
    for target in TARGETS:
        matches = [j for j in jobs if j["name"] == f"trusted-native-{target}"]
        u.require(len(matches) == 1 and matches[0]["status"] == "completed"
                  and matches[0]["conclusion"] == "success", "native-job-not-successful")
    artifacts = api.pages(f"actions/runs/{run_id}/artifacts", "artifacts")
    for target in TARGETS:
        rows = [a for a in artifacts if a["name"] == f"trusted-upgrade-{target}"]
        u.require(len(rows) == 1 and not rows[0]["expired"], "missing-native-receipt")
        row = rows[0]
        # gh follows GitHub's artifact redirect. Its read-only token is isolated
        # from the App token and never passed to a PR executable.
        env = dict(os.environ, GH_TOKEN=os.environ["READ_TOKEN"])
        env.pop("PUBLISH_TOKEN", None)
        data = subprocess.check_output(["gh", "api", f"repos/{TAP}/actions/artifacts/{row['id']}/zip"], env=env, timeout=60)
        u.require(len(data) < 1024 * 1024 and "sha256:" + sha(data) == row["digest"], "invalid-native-artifact")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            u.require(len(names) == 1 and archive.getinfo(names[0]).file_size < 256 * 1024, "unbounded-native-receipt")
            receipt = json.loads(archive.read(names[0]))
        validate_receipt(receipt, plan, target)


def validate_receipt(receipt, plan, target):
    for key in ("source", "head", "release_commit", "version"):
        u.require(receipt[key] == plan[key], "stale-native-receipt")
    baseline = set(re.findall(r"/cloudcover-cli-v(\d+\.\d+\.\d+)/", plan["baseline"]))
    path = "/opt/homebrew/bin/cloudcover" if target.endswith("darwin") else "/home/linuxbrew/.linuxbrew/bin/cloudcover"
    u.require(len(baseline) == 1 and receipt["old"]["version"] == baseline.pop()
              and receipt["target"] == target and receipt["driver"] == "native-homebrew-observation"
              and receipt["homebrew_upgrade_verified"] is True
              and receipt["formula_restored"] is True
              and receipt["formula_sha256"] == sha(plan["formula"].encode())
              and receipt["new"]["version"] == plan["version"]
              and receipt["new"]["path_executable"] == path and receipt["old"]["path_executable"] == path,
              "invalid-native-evidence")
    expected = {(case, fmt, conditional) for case in ("full", "multi-gap", "update-only", "held-675")
                for fmt in ("json", "terraform") for conditional in (False, True)}
    for stage in ("old", "new"):
        checks = receipt[stage]["consumer"]["checks"]
        u.require(len(checks) == 16 and {(c["case"], c["format"], c["conditional"]) for c in checks} == expected,
                  "incomplete-native-consumer-coverage")
        for check in checks:
            u.require(type(check["conditional"]) is bool, "invalid-native-conditional-mode")
            if check["case"] == "full":
                u.require(re.fullmatch(r"[0-9a-f]{64}", check["stdout_sha256"]), "invalid-native-full-output")
            else:
                u.require(check["stdout_empty"] is True, "native-partial-output")
            if check["case"] == "multi-gap":
                u.require(check["missing"] == MISSING, "incomplete-native-gap-diagnostics")


def alert(api, plan):
    # At most one mention per release/head per UTC day, including pre-PR errors.
    # The daily bound permits a later failure episode without hourly spam.
    day = dt.datetime.now(dt.timezone.utc).date().isoformat()
    marker = f"<!-- cloudcover-readiness:{plan.get('version', 'unknown')}:{plan.get('head') or plan['source']}:{day} -->"
    comments = api.pages(f"issues/{plan['pr']}/comments")
    if any(x.get("user", {}).get("login") == BOT and x["user"].get("type") == "Bot"
           and marker in x["body"] for x in comments):
        return
    api.request(f"repos/{TAP}/issues/{plan['pr']}/comments", "POST", {
        "body": f"{marker}\n@cyruscook CloudCover Homebrew update held: {plan['reason']}. "
                "Inspect the linked run and live PR for the action outcome before retrying. "
                f"https://github.com/{TAP}/actions/runs/{os.environ['GITHUB_RUN_ID']}"})


def publish(read, write, plan, run_id):
    u.require(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REF") == "refs/heads/main"
              and os.environ.get("GITHUB_REPOSITORY") == TAP, "publish-main-ci-only")
    fresh = decide(read, plan["source"])
    u.require(fresh == plan, "changed-after-preparation")
    if plan.get("alert"):
        alert(write, plan)
        return
    u.require(plan["phase"] == "native", "not-ready")
    native_receipts(read, plan, run_id)
    # Native execution may take minutes. Check main/head/release/checks again;
    # expected-head merge and GitHub's current rules remain the final boundary.
    u.require(decide(read, plan["source"]) == plan, "changed-during-native-tests")
    pr = read.get(f"pulls/{plan['pr']}")
    u.require(pr["head"]["sha"] == plan["head"], "head-drift")
    if pr["draft"]:
        result = write.request("graphql", "POST", {"query": "mutation($id:ID!){markPullRequestReadyForReview(input:{pullRequestId:$id}){pullRequest{isDraft}}}",
                                                   "variables": {"id": pr["node_id"]}})
        u.require(not result.get("errors") and result["data"]["markPullRequestReadyForReview"]["pullRequest"]["isDraft"] is False, "ready-transition-rejected")
    # Ready can change protection evaluation. Re-read rules, review threads,
    # exact head checks, main and merge tree after that mutation, requiring a
    # non-draft clean state. No merge on blocked/unknown/stale results.
    u.require(decide(read, plan["source"], require_ready=True) == plan,
              "changed-after-ready-transition")
    result = write.request(f"repos/{TAP}/pulls/{plan['pr']}/merge", "PUT", {"sha": plan["head"], "merge_method": "squash"})
    u.require(result.get("merged") is True, "protected-merge-rejected")
    # Preserve the actual response before any follow-up request can fail.
    print(json.dumps({"merge_confirmed": result["sha"], "head": plan["head"]}), flush=True)
    merged = read.get(f"commits/{result['sha']}")
    expected = read.get(f"commits/{plan['merge']}")
    u.require(merged["commit"]["tree"]["sha"] == expected["commit"]["tree"]["sha"], "merged-tree-needs-review")
    print(json.dumps({"merged": result["sha"], "head": plan["head"], "version": plan["version"]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "native", "publish"))
    parser.add_argument("--source", default=os.environ.get("GITHUB_SHA"))
    parser.add_argument("--target", choices=TARGETS)
    parser.add_argument("--native-result")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    read = API(os.environ.get("READ_TOKEN"))
    if args.mode == "plan":
        try:
            plan = decide(read, args.source)
        except (ValueError, KeyError, TypeError, OSError) as error:
            # No permissive recovery from malformed evidence. A bounded fallback
            # alert uses only a fixed reason, not potentially sensitive bodies.
            stale = isinstance(error, ValueError) and str(error) == "stale-main"
            code = str(error) if re.fullmatch(r"[a-z][a-z0-9-]{0,79}", str(error)) else "readiness-evidence-rejected"
            plan = {"phase": "pending" if stale else "blocked", "alert": not stale, "source": args.source,
                    "pr": FALLBACK_PR, "head": None, "reason": code}
            print(type(error).__name__ + ": " + code, file=sys.stderr)
        args.output.write_text(json.dumps(plan))
        print(json.dumps({k: plan.get(k) for k in ("phase", "reason", "source", "version", "pr")}))
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            output.write("plan=" + base64.b64encode(json.dumps(plan).encode()).decode() + "\n")
            output.write("native=" + str(plan["phase"] == "native").lower() + "\n")
            output.write("alert=" + str(plan.get("alert", False)).lower() + "\n")
    else:
        plan = json.loads(base64.b64decode(os.environ["PLAN"]))
        if args.mode == "native":
            native(plan, args.target, args.output)
        else:
            # Blocked input never reaches a merge, and doesn't need to rerun a
            # failing parser in order to deliver its one bounded alert.
            write = API(os.environ["PUBLISH_TOKEN"])
            try:
                if plan["phase"] == "blocked":
                    alert(write, plan)
                    raise ValueError("readiness-evidence-rejected")
                if plan["phase"] == "native" and args.native_result != "success":
                    alert(write, {**plan, "reason": "native-upgrade-failed-or-stalled"})
                    raise ValueError("native-upgrade-failed-or-stalled")
                publish(read, write, plan, int(os.environ["GITHUB_RUN_ID"]))
            except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
                if isinstance(error, ValueError) and str(error) == "stale-main":
                    print("Main advanced; no merge. Retry with fresh evidence on the next poll.")
                    return
                alert(write, {**plan, "reason": "readiness-or-protected-merge-rejected"})
                raise


if __name__ == "__main__":
    main()
