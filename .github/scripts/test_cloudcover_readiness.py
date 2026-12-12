"""Controlled future-release evidence. No real App merge or future binary claim."""
import base64
from contextlib import chdir
import copy
import datetime as dt
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / "cloudcover-readiness"))
import readiness as r

SOURCE, HEAD, MERGE, RELEASE, MERGED = [x * 40 for x in "abcde"]
NOW = dt.datetime(2026, 12, 6, 12, tzinfo=dt.timezone.utc)


def observation(target, version):
    checks = []
    for case in ("full", "multi-gap", "update-only", "held-675"):
        for fmt in ("json", "terraform"):
            for conditional in (False, True):
                row = {"case": case, "format": fmt, "conditional": conditional}
                if case == "full": row["stdout_sha256"] = "1" * 64
                else: row["stdout_empty"] = True
                if case == "multi-gap": row["missing"] = r.MISSING
                checks.append(row)
    return {"version": version, "consumer": {"checks": checks},
            "path_executable": "/opt/homebrew/bin/cloudcover" if target.endswith("darwin") else "/home/linuxbrew/.linuxbrew/bin/cloudcover"}


def release_fixture(version, first_digest):
    tag = f"cloudcover-cli-v{version}"
    assets = []
    for i, target in enumerate(r.u.TARGETS, first_digest):
        name = f"cloudcover-cli-{target}.tar.gz"
        assets.append({"name": name, "state": "uploaded", "size": 32,
                       "digest": "sha256:" + str(i) * 64,
                       "browser_download_url": f"https://github.com/cyruscook/cloudcover/releases/download/{tag}/{name}"})
    return {"tag_name": tag, "draft": False, "prerelease": False,
            "published_at": "2026-12-06T11:30:00Z", "assets": assets}


class Evidence:
    def __init__(self):
        # PR CI checks out the candidate, not the simulated main branch.
        baseline = r.u.candidate_formula(release_fixture("0.5.2", 5))
        self.release = release_fixture("0.5.3", 1)
        candidate = r.bump.update(baseline.decode(), [[self.release]])[0].encode()
        contents = lambda b: {"type": "file", "content": base64.b64encode(b).decode()}
        def tree(data):
            blob = r.hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            return {"truncated": False, "tree": [{"path": "Formula/cloudcover.rb", "type": "blob", "mode": "100644", "sha": blob}]}
        self.pr = {"number": 99, "user": {"login": r.BOT, "type": "Bot"}, "draft": True,
                   "node_id": "synthetic-pr-id", "head": {"sha": HEAD, "repo": {"full_name": r.TAP},
                   "ref": "bump-cloudcover-0.5.3"}, "base": {"ref": "main"},
                   "mergeable": True, "mergeable_state": "blocked", "merge_commit_sha": MERGE}
        self.rules = [{"type": "deletion"}, {"type": "non_fast_forward"},
                      {"type": "pull_request", "parameters": {"required_approving_review_count": 0,
                       "required_reviewers": [], "require_code_owner_review": False, "require_last_push_approval": False,
                       "require_extra_approval_for_unattributed_changes": True, "allowed_merge_methods": ["squash"]}},
                      {"type": "required_status_checks", "parameters": {"required_status_checks": [
                       {"context": name, "integration_id": r.APP} for name in sorted(r.REQUIRED)]}}]
        self.routes = {
            "branches/main": {"commit": {"sha": SOURCE}},
            f"contents/Formula/cloudcover.rb?ref={SOURCE}": contents(baseline),
            f"contents/Formula/cloudcover.rb?ref={HEAD}": contents(candidate),
            f"contents/Formula/cloudcover.rb?ref={MERGE}": contents(candidate),
            f"git/trees/{SOURCE}?recursive=1": tree(baseline),
            f"git/trees/{HEAD}?recursive=1": tree(candidate),
            f"git/trees/{MERGE}?recursive=1": tree(candidate),
            "rules/branches/main": self.rules,
            "pulls/99": self.pr,
            f"compare/{SOURCE}...{MERGE}": {"merge_base_commit": {"sha": SOURCE},
                                           "files": [{"filename": "Formula/cloudcover.rb", "status": "modified"}]},
            f"commits/{MERGE}": {"commit": {"tree": {"sha": "f" * 40}}},
            f"commits/{MERGED}": {"commit": {"tree": {"sha": "f" * 40}}},
        }
        self.rows = {
            "pulls?state=open&head=cyruscook:bump-cloudcover-0.5.3": [self.pr],
            "pulls/99/files": [{"filename": "Formula/cloudcover.rb", "status": "modified"}],
            "pulls/99/reviews": [],
            f"commits/{HEAD}/check-runs": [{"id": i, "name": name, "head_sha": HEAD, "app": {"id": r.APP},
                                           "status": "completed", "conclusion": "success"}
                                          for i, name in enumerate(sorted(r.REQUIRED), 1)],
            "issues/99/comments": [],
        }
        self.threads = {"nodes": [], "pageInfo": {"hasNextPage": False}}
        self.calls, self.reads = [], []
        self.ready_state, self.ready_edit = "clean", None

    def get(self, path):
        self.reads.append((path, self.pr["draft"]))
        return copy.deepcopy(self.routes[path])

    def pages(self, path, field=None):
        self.reads.append((path, self.pr["draft"]))
        return copy.deepcopy(self.rows[path])

    def request(self, path, method="GET", body=None):
        self.calls.append((path, method, body))
        if path == "graphql":
            if body["query"].startswith("mutation"):
                self.pr.update(draft=False, mergeable_state=self.ready_state)
                if self.ready_edit:
                    self.ready_edit(self)
                return {"data": {"markPullRequestReadyForReview": {"pullRequest": {"isDraft": False}}}}
            return {"data": {"repository": {"pullRequest": {"reviewThreads": copy.deepcopy(self.threads)}}}}
        if method == "PUT":
            return {"merged": True, "sha": MERGED}
        if method == "POST":
            self.rows[path.split(r.TAP + "/", 1)[1]].append({"body": body["body"], "user": {"login": r.BOT, "type": "Bot"}})
            return {}
        suffix = path.split("repos/cyruscook/cloudcover/", 1)[1]
        if suffix.startswith("releases?"):
            return [copy.deepcopy(self.release)]
        if suffix.startswith("git/ref/"):
            return {"object": {"type": "commit", "sha": RELEASE}}
        if suffix.startswith("commits/"):
            return {"commit": {"verification": {"verified": True}}}
        if suffix.startswith("contents/"):
            data = ('[package]\nname="cloudcover-cli"\nversion.workspace=true\n' if 'crates/' in suffix else
                    '[workspace.package]\nversion="0.5.3"\n')
            return {"type": "file", "content": base64.b64encode(data.encode()).decode()}
        if suffix.startswith("compare/"):
            return {"status": "ahead", "merge_base_commit": {"sha": RELEASE}}
        raise AssertionError(path)


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.api = Evidence()

    def plan(self):
        return r.decide(self.api, SOURCE, NOW)

    def test_controlled_upgrade_is_independent_of_a_bumped_checkout(self):
        with tempfile.TemporaryDirectory() as root, chdir(root):
            formula = Path("Formula/cloudcover.rb")
            formula.parent.mkdir()
            formula.write_bytes(r.formula_at(self.api, HEAD))
            self.api = Evidence()
            self.assertEqual(self.plan()["phase"], "native")
            # A genuinely current main must still short-circuit.
            self.api.routes["branches/main"]["commit"]["sha"] = HEAD
            self.assertEqual(r.decide(self.api, HEAD, NOW)["phase"], "idle")

    def test_exact_reviewed_candidate_only_reaches_native_phase(self):
        p = self.plan()
        self.assertEqual(p["phase"], "native")
        self.assertEqual((p["source"], p["head"], p["merge"]), (SOURCE, HEAD, MERGE))
        self.assertFalse(any(method != "GET" and path != "graphql" for path, method, _ in self.api.calls))

    def test_observed_public_drafts_checks_rules_and_artifact_digests(self):
        evidence = json.loads(Path('.github/scripts/cloudcover-readiness/observed-github.json').read_text())
        self.assertEqual(evidence['pr28']['head']['sha'], 'd0bc5a369703d394ac4f412d9fbbd446bdb89666')
        self.assertEqual(evidence['pr28']['mergeable_state'], 'dirty')
        state, bound = r.check_state(evidence['checks'], evidence['pr28']['head']['sha'])
        self.assertEqual(state, 'ready')
        self.assertEqual(len(bound), 3)
        r.configured_checks(evidence['rules'])
        # Real green head checks do not waive the real draft's current conflict.
        with self.assertRaises(ValueError):
            r.validate_pr_state(evidence['pr28'], evidence['pr28']['head']['sha'])
        # Current #32's real draft=true / clean / mergeable=true is positive.
        r.validate_pr_state(evidence['pr32'], evidence['pr32']['head']['sha'])
        with self.assertRaises(ValueError):
            r.validate_pr_state(evidence['pr32'], evidence['pr32']['head']['sha'], require_ready=True)
        self.assertEqual(len(evidence['artifacts']), 2)
        for row in evidence['artifacts']:
            self.assertRegex(row['digest'], r'^sha256:[0-9a-f]{64}$')
            self.assertFalse(row['expired'])
            self.assertEqual(row['workflow_run']['head_sha'], 'c6cf289957fa2231ada71e0cdbcce908050b0cc0')

    def test_draft_state_admission_is_separate_from_post_ready_protections(self):
        # The literal "draft" state is controlled API coverage, not an observed
        # claim about #28. Both fetched drafts are retained exactly in the fixture.
        for state in ('clean', 'blocked', 'draft'):
            with self.subTest(state=state):
                self.api = Evidence()
                self.api.pr['mergeable_state'] = state
                self.assertEqual(self.plan()['phase'], 'native')
                with self.assertRaises(ValueError):
                    r.decide(self.api, SOURCE, NOW, require_ready=True)
                self.api.pr.update(draft=False, mergeable_state='clean')
                self.assertEqual(r.decide(self.api, SOURCE, NOW, require_ready=True)['phase'], 'native')
        for state in ('blocked', 'draft', 'dirty', 'unknown', 'unstable'):
            with self.subTest(non_draft_state=state):
                detail = {**self.api.pr, 'draft': False, 'mergeable_state': state}
                with self.assertRaises(ValueError): r.validate_pr_state(detail, HEAD, require_ready=True)

    def test_missing_pr_or_queued_checks_wait_then_alert_without_grants(self):
        for missing in (True, False):
            with self.subTest(missing=missing):
                self.api = Evidence()
                if missing:
                    self.api.rows["pulls?state=open&head=cyruscook:bump-cloudcover-0.5.3"] = []
                else:
                    self.api.rows[f"commits/{HEAD}/check-runs"] = []
                p = self.plan()
                self.assertEqual(p["phase"], "pending")
                self.assertFalse(p["alert"])
                p = r.decide(self.api, SOURCE, NOW + dt.timedelta(hours=3))
                self.assertTrue(p["alert"])

    def test_failed_required_check_alerts_immediately(self):
        self.api.rows[f"commits/{HEAD}/check-runs"][0]["conclusion"] = "failure"
        p = self.plan()
        self.assertEqual(p["phase"], "pending")
        self.assertTrue(p["alert"])

    def test_source_pr_formula_threads_context_and_integration_drift_are_rejected(self):
        mutations = [
            lambda a: a.routes["branches/main"]["commit"].update(sha=HEAD),
            lambda a: a.pr["user"].update(login="untrusted[bot]"),
            lambda a: a.pr["head"]["repo"].update(full_name="fork/homebrew-tap"),
            lambda a: a.rows["pulls/99/files"].append({"filename": "untrusted.py", "status": "added"}),
            lambda a: a.routes[f"contents/Formula/cloudcover.rb?ref={HEAD}"].update(content=base64.b64encode(b"unexpected Ruby").decode()),
            lambda a: a.routes[f"git/trees/{HEAD}?recursive=1"]["tree"][0].update(mode="100755"),
            lambda a: a.routes[f"git/trees/{HEAD}?recursive=1"].update(truncated=True),
            lambda a: a.rules[2]["parameters"].update(required_approving_review_count=1),
            lambda a: a.rules[3]["parameters"]["required_status_checks"][0].update(integration_id=1),
            lambda a: a.rules.append({"type": "unreviewed-rule"}),
            lambda a: a.rows[f"commits/{HEAD}/check-runs"][0]["app"].update(id=1),
            lambda a: a.rows[f"commits/{HEAD}/check-runs"][0].update(head_sha=SOURCE),
            lambda a: a.rows[f"commits/{HEAD}/check-runs"].append(copy.deepcopy(a.rows[f"commits/{HEAD}/check-runs"][0])),
            lambda a: a.rows["pulls/99/reviews"].append({"user": {"login": "reviewer"}, "state": "CHANGES_REQUESTED"}),
            lambda a: a.threads["nodes"].append({"isResolved": False}),
            lambda a: a.threads["pageInfo"].update(hasNextPage=True),
            lambda a: a.routes[f"compare/{SOURCE}...{MERGE}"]["files"].append({"filename": "workflow.yml", "status": "modified"}),
            lambda a: a.routes[f"compare/{SOURCE}...{MERGE}"]["merge_base_commit"].update(sha=HEAD),
        ]
        for i, mutate in enumerate(mutations):
            with self.subTest(mutation=i):
                self.api = Evidence()
                mutate(self.api)
                with self.assertRaises(ValueError):
                    self.plan()

    def test_incomplete_duplicate_and_noncanonical_assets_never_reach_native(self):
        for kind in ("missing", "duplicate", "url", "digest", "state", "size"):
            with self.subTest(kind=kind):
                self.api = Evidence()
                row = self.api.release["assets"][0]
                if kind == "missing": self.api.release["assets"].pop()
                elif kind == "duplicate": self.api.release["assets"].append(copy.deepcopy(row))
                elif kind == "url": row["browser_download_url"] += "?untrusted"
                elif kind == "digest": row["digest"] = None
                elif kind == "state": row["state"] = "new"
                else: row["size"] = -1
                if kind in ("missing", "digest", "state"):
                    p = self.plan()
                    self.assertEqual(p["phase"], "pending")
                    self.assertFalse(p["alert"])
                    self.assertTrue(r.decide(self.api, SOURCE, NOW + dt.timedelta(hours=3))["alert"])
                else:
                    with self.assertRaises((ValueError, KeyError)):
                        self.plan()

    def test_release_must_be_signed_and_reachable_from_main(self):
        original = self.api.request
        for kind in ("unsigned", "history", "tag", "version"):
            def request(path, method="GET", body=None):
                value = original(path, method, body)
                if kind == "unsigned" and "/commits/" in path:
                    value["commit"]["verification"]["verified"] = False
                if kind == "history" and "/compare/" in path:
                    value["merge_base_commit"]["sha"] = HEAD
                if kind == "tag" and "/git/ref/" in path:
                    value["object"]["type"] = "tree"
                if kind == "version" and "/contents/Cargo.toml" in path:
                    value["content"] = base64.b64encode(b'[workspace.package]\nversion="0.5.2"\n').decode()
                return value
            with self.subTest(kind=kind), patch.object(self.api, "request", side_effect=request):
                with self.assertRaises(ValueError): self.plan()

    def test_native_receipt_cannot_be_substitute_stale_or_partial(self):
        p = self.plan()
        receipt = {"source": SOURCE, "head": HEAD, "release_commit": RELEASE, "version": "0.5.3",
                   "target": r.TARGETS[0], "driver": "native-homebrew-observation", "homebrew_upgrade_verified": True,
                   "formula_restored": True, "formula_sha256": r.sha(p["formula"].encode()),
                   "new": observation(r.TARGETS[0], "0.5.3"), "old": observation(r.TARGETS[0], "0.5.2")}
        r.validate_receipt(receipt, p, r.TARGETS[0])
        for key, value in [("source", HEAD), ("head", SOURCE), ("release_commit", SOURCE), ("version", "0.5.2"),
                           ("target", r.TARGETS[1]), ("driver", "controlled-substitute"), ("formula_restored", False),
                           ("formula_sha256", "0" * 64), ("homebrew_upgrade_verified", False)]:
            with self.subTest(key=key):
                altered = copy.deepcopy(receipt); altered[key] = value
                with self.assertRaises(ValueError): r.validate_receipt(altered, p, r.TARGETS[0])
        receipt["new"]["consumer"]["checks"].pop()
        with self.assertRaises(ValueError): r.validate_receipt(receipt, p, r.TARGETS[0])

    def test_alert_once_per_head_and_no_mention_spam(self):
        p = self.plan(); p["reason"] = "failed-check"
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "123"}):
            r.alert(self.api, p); r.alert(self.api, p)
        self.assertEqual(len(self.api.rows["issues/99/comments"]), 1)
        self.api.rows["issues/99/comments"][0]["user"]["login"] = "untrusted-commenter"
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "124"}): r.alert(self.api, p)
        self.assertEqual(len(self.api.rows["issues/99/comments"]), 2)

    def test_workflow_keeps_write_identity_in_trusted_main_completion_only(self):
        text = Path('.github/workflows/cloudcover-readiness.yml').read_text()
        before, complete = text.split('  complete:\n', 1)
        self.assertNotIn('PUBLISH_TOKEN', before)
        self.assertNotIn('private-key:', before)
        self.assertIn("github.ref == 'refs/heads/main'", complete)
        self.assertIn('environment: homebrew-tap-updater', complete)
        self.assertIn("!(github.event_name == 'workflow_dispatch' && inputs.observe_only)", complete)
        self.assertIn('default: true', before)
        self.assertIn('name: readiness-plan', before)
        self.assertIn('repositories: homebrew-tap', complete)
        self.assertEqual(text.count('permission-contents: write'), 1)
        self.assertEqual(text.count('permission-pull-requests: write'), 1)
        self.assertNotIn('pull_request_target', text)

    def test_readiness_callbacks_cannot_cancel_the_scheduled_publisher(self):
        readiness = Path('.github/workflows/cloudcover-readiness.yml').read_text()
        publisher = Path('.github/workflows/autobump.yml').read_text()
        self.assertIn("branches: ['bump-cloudcover-*']", readiness)
        self.assertIn('group: cloudcover-readiness\n', readiness)
        self.assertIn('group: cloudcover-autobump\n', publisher)
        self.assertNotIn('group: cloudcover-autobump\n', readiness)
        for file in ('cloudcover-readiness.yml', 'cloudcover-upgrade.yml'):
            text = Path('.github/workflows', file).read_text()
            self.assertNotRegex(text, r'(?m)^\s+container:')
            self.assertNotIn('ghcr.io/', text)
            self.assertNotIn('--privileged', text)

    def test_native_artifacts_bind_trusted_run_jobs_digest_and_both_targets(self):
        p = self.plan()
        self.api.routes["actions/runs/123"] = {"head_sha": SOURCE, "path": ".github/workflows/cloudcover-readiness.yml",
                                              "head_repository": {"full_name": r.TAP}}
        self.api.rows["actions/runs/123/jobs"] = [{"name": f"trusted-native-{t}",
                                                  "status": "completed", "conclusion": "success"} for t in r.TARGETS]
        archives = {}
        artifacts = []
        for i, target in enumerate(r.TARGETS):
            receipt = {"source": SOURCE, "head": HEAD, "release_commit": RELEASE, "version": "0.5.3", "target": target,
                       "driver": "native-homebrew-observation", "homebrew_upgrade_verified": True, "formula_restored": True,
                       "formula_sha256": r.sha(p["formula"].encode()), "new": observation(target, "0.5.3"),
                       "old": observation(target, "0.5.2")}
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as archive: archive.writestr("receipt.json", json.dumps(receipt))
            archives[i] = data.getvalue()
            artifacts.append({"id": i, "name": "trusted-upgrade-" + target, "expired": False,
                              "digest": "sha256:" + r.sha(archives[i])})
        self.api.rows["actions/runs/123/artifacts"] = artifacts
        def download(command, **kwargs):
            self.assertNotIn("PUBLISH_TOKEN", kwargs["env"])
            self.assertEqual(kwargs["env"]["GH_TOKEN"], "controlled-read-only-token")
            return archives[int(command[-1].split("/")[-2])]
        with patch.dict(os.environ, {"READ_TOKEN": "controlled-read-only-token", "PUBLISH_TOKEN": "must-not-reach-download"}), \
             patch.object(r.subprocess, "check_output", side_effect=download):
            r.native_receipts(self.api, p, 123)
            for kind in ("run", "job", "missing", "duplicate", "digest"):
                with self.subTest(kind=kind):
                    original_routes, original_rows = copy.deepcopy(self.api.routes), copy.deepcopy(self.api.rows)
                    if kind == "run": self.api.routes["actions/runs/123"]["head_sha"] = HEAD
                    elif kind == "job": self.api.rows["actions/runs/123/jobs"][0]["conclusion"] = "failure"
                    elif kind == "missing": self.api.rows["actions/runs/123/artifacts"].pop()
                    elif kind == "duplicate": self.api.rows["actions/runs/123/artifacts"].append(copy.deepcopy(artifacts[0]))
                    else: self.api.rows["actions/runs/123/artifacts"][0]["digest"] = "sha256:" + "0" * 64
                    with self.assertRaises(ValueError): r.native_receipts(self.api, p, 123)
                    self.api.routes, self.api.rows = original_routes, original_rows

    def test_native_transaction_is_upgrade_and_restores_on_failure(self):
        p = self.plan()
        # Deliberately replace network, binary and Brew boundaries. This does
        # not claim a new release/native result; real 0.5.2 receipts are separate.
        class Driver:
            kind = "controlled-substitute"
            def __init__(self, formula, fail): self.formula, self.fail, self.commands = formula, fail, []
            def install(self): self.commands.append("install")
            def upgrade(self):
                self.commands.append("upgrade")
                if self.fail: raise ValueError("controlled-upgrade-failure")
            def observe(self, version, digest, stage): return {"version": version, "consumer": {"checks": [{}] * 16}}
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); formula = root / "formula.rb"; formula.write_text(p["baseline"])
            env = {"GITHUB_ACTIONS": "true", "GITHUB_REF": "refs/heads/main", "GITHUB_REPOSITORY": r.TAP, "RUNNER_TEMP": name}
            for fail in (False, True):
                d = Driver(formula, fail)
                with self.subTest(fail=fail), patch.dict(os.environ, env), patch.object(r.u, "Brew", return_value=d), \
                     patch.object(r.u, "native_target", return_value=r.TARGETS[0]), \
                     patch.object(r.u.PublicRelease, "archive", return_value=root / "controlled.tar.gz"), \
                     patch.object(r.u, "archive_binary", return_value="1" * 64):
                    if fail:
                        with self.assertRaises(ValueError): r.native(p, r.TARGETS[0], root / "out.json")
                    else:
                        r.native(p, r.TARGETS[0], root / "out.json")
                        receipt = json.loads((root / "out.json").read_text())
                        self.assertFalse(receipt["homebrew_upgrade_verified"])
                    self.assertEqual(formula.read_text(), p["baseline"])
                    self.assertEqual(d.commands, ["install", "upgrade"])

    def test_publish_rechecks_then_uses_only_expected_head_normal_squash(self):
        p = self.plan()
        env = {"GITHUB_ACTIONS": "true", "GITHUB_REF": "refs/heads/main", "GITHUB_REPOSITORY": r.TAP}
        with patch.dict(os.environ, env), patch.object(r, "decide", return_value=p) as decisions, patch.object(r, "native_receipts") as native:
            r.publish(self.api, self.api, p, 123)
        native.assert_called_once_with(self.api, p, 123)
        self.assertEqual(decisions.call_args.kwargs, {'require_ready': True})
        writes = [(path, method, body) for path, method, body in self.api.calls if method == "PUT"]
        self.assertEqual(writes, [(f"repos/{r.TAP}/pulls/99/merge", "PUT", {"sha": HEAD, "merge_method": "squash"})])

    def test_actual_decision_path_revalidates_after_controlled_ready_transition(self):
        for state in ('clean', 'draft', 'blocked'):
            with self.subTest(state=state):
                self.api = Evidence(); self.api.pr['mergeable_state'] = state
                p = self.plan()
                env = {'GITHUB_ACTIONS': 'true', 'GITHUB_REF': 'refs/heads/main', 'GITHUB_REPOSITORY': r.TAP}
                with patch.dict(os.environ, env), patch.object(r, 'native_receipts'):
                    r.publish(self.api, self.api, p, 123)
                after = [path for path, draft in self.api.reads if draft is False]
                self.assertIn('rules/branches/main', after)
                self.assertIn(f'commits/{HEAD}/check-runs', after)
                self.assertIn('pulls/99', after)
                self.assertEqual(len([m for _, m, _ in self.api.calls if m == 'PUT']), 1)

    def test_post_ready_drift_or_blocked_protections_never_reaches_merge(self):
        edits = [
            lambda a: a.pr.update(mergeable_state='blocked'),
            lambda a: a.pr.update(mergeable_state='unknown'),
            lambda a: a.pr.update(mergeable=None),
            lambda a: a.pr['head'].update(sha=SOURCE),
            lambda a: a.rules[2]['parameters'].update(required_approving_review_count=1),
            lambda a: a.rows[f'commits/{HEAD}/check-runs'][0]['app'].update(id=1),
            lambda a: a.rows[f'commits/{HEAD}/check-runs'][0].update(conclusion='failure'),
            lambda a: a.threads['nodes'].append({'isResolved': False}),
            lambda a: a.routes['branches/main']['commit'].update(sha=HEAD),
        ]
        for i, edit in enumerate(edits):
            with self.subTest(mutation=i):
                self.api = Evidence(); self.api.ready_edit = edit
                p = self.plan()
                env = {'GITHUB_ACTIONS': 'true', 'GITHUB_REF': 'refs/heads/main', 'GITHUB_REPOSITORY': r.TAP}
                with patch.dict(os.environ, env), patch.object(r, 'native_receipts'):
                    with self.assertRaises(ValueError): r.publish(self.api, self.api, p, 123)
                self.assertTrue(any(path == 'graphql' and body['query'].startswith('mutation')
                                    for path, _, body in self.api.calls))
                self.assertFalse(any(method == 'PUT' for _, method, _ in self.api.calls))

    def test_drift_missing_native_and_non_main_cannot_write(self):
        p = self.plan()
        env = {"GITHUB_ACTIONS": "true", "GITHUB_REF": "refs/heads/main", "GITHUB_REPOSITORY": r.TAP}
        for kind in ("drift", "native", "ref"):
            with self.subTest(kind=kind), patch.dict(os.environ, env):
                self.api.calls = []
                if kind == "ref": os.environ["GITHUB_REF"] = "refs/pull/99/merge"
                with patch.object(r, "decide", return_value={**p, "head": SOURCE} if kind == "drift" else p), \
                     patch.object(r, "native_receipts", side_effect=ValueError("missing-native")):
                    with self.assertRaises(ValueError): r.publish(self.api, self.api, p, 123)
                self.assertFalse(any(method == "PUT" for _, method, _ in self.api.calls))


if __name__ == "__main__":
    unittest.main()
