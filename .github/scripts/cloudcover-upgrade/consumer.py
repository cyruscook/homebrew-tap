"""Synthetic CLI contracts; this module alone never claims a Homebrew upgrade."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ACTIONS = ["iam:AttachRolePolicy", "iam:DetachRolePolicy", "iam:ListAttachedRolePolicies"]
ROLE_ARN = "arn:${Partition}:iam::${Account}:role/${RoleNameWithPath}"
HCL = '''data "aws_iam_policy_document" "cloudcover" {
  statement {
    effect = "Allow"
    actions = [
      "iam:AttachRolePolicy",
      "iam:DetachRolePolicy",
      "iam:ListAttachedRolePolicies"
    ]
    resources = [
      "arn:$${Partition}:iam::$${Account}:role/$${RoleNameWithPath}"
    ]
  }
}'''
ROLE = '''resource "aws_iam_role_policy_attachment" "example" {
  role = "example-role"
  policy_arn = "arn:aws:iam::111122223333:policy/example"
}
'''
GAPS = ROLE + '''resource "aws_iam_user_policy_attachment" "example" {
  user = "example-user"
  policy_arn = "arn:aws:iam::111122223333:policy/example"
}
resource "aws_acm_certificate_validation" "one" {
  certificate_arn = "arn:aws:acm:us-east-1:111122223333:certificate/example-one"
}
resource "aws_acm_certificate_validation" "two" {
  certificate_arn = "arn:aws:acm:us-east-1:111122223333:certificate/example-two"
}
resource "aws_s3_bucket" "example" { bucket = "example-review" }
'''
MISSING = ["resource aws_acm_certificate_validation update", "resource aws_iam_user_policy_attachment update"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def invoke(binary, root, *options):
    env = dict(os.environ, AWS_EC2_METADATA_DISABLED="true")
    # CLI source analysis has no need for CI publication/API tokens.
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "HOMEBREW_GITHUB_API_TOKEN"):
        env.pop(key, None)
    return subprocess.run([str(binary), "policy", "--language", "terraform", *options, str(root)],
                          capture_output=True, text=True, env=env, timeout=120)


def fixtures(parent):
    roots = {}
    for name, version, text in [("role-674", "6.74.0", ROLE), ("role-673", "6.73.0", ROLE),
                                ("gaps-674", "6.74.0", GAPS), ("held-675", "6.75.0", ROLE)]:
        root = parent / name
        root.mkdir()
        (root / ".terraform.lock.hcl").write_text(
            f'provider "registry.terraform.io/hashicorp/aws" {{\n version = "{version}"\n}}\n')
        (root / "main.tf").write_text(text)
        roots[name] = root
    return roots


def verify(binary, stage):
    """Check supplied executable behavior, not its release/install provenance."""
    binary = Path(binary).resolve(strict=True)
    results = []
    with tempfile.TemporaryDirectory(prefix="cloudcover brew contracts ") as temporary:
        roots = fixtures(Path(temporary))
        before = {str(p): p.read_bytes() for root in roots.values() for p in root.iterdir()}
        if stage == "old":
            for name, fragment in [("role-674", "unsupported"),
                                   ("role-673", "resource aws_iam_role_policy_attachment update")]:
                result = invoke(binary, roots[name])
                require(result.returncode == 1 and result.stdout == "", "old version unexpectedly emitted policy")
                require(fragment in result.stderr, "unexpected old-version diagnostic")
                results.append({"case": name, "exit": result.returncode, "stdout_empty": True})
        else:
            require(stage == "new", "unknown contract stage")
            for output in ("json", "terraform"):
                for include in (False, True):
                    options = ["--format", output] + (["--include-conditional"] if include else [])
                    result = invoke(binary, roots["role-674"], *options)
                    require(result.returncode == 0, f"full attachment failed: {result.stderr}")
                    if output == "json":
                        expected = {"Version": "2012-10-17", "Statement": [
                            {"Effect": "Allow", "Action": ACTIONS, "Resource": ROLE_ARN}]}
                        require(json.loads(result.stdout) == expected, "unexpected full policy grants/scope")
                    else:
                        # Exact bounded renderer golden, not a general HCL parser.
                        require(result.stdout.strip() == HCL, "unexpected HCL grants/scope")
                    require("lifecycle not applicable" in result.stderr, "missing applicability diagnostic")
                    results.append({"case": "full", "format": output, "conditional": include,
                                    "stdout_sha256": hashlib.sha256(result.stdout.encode()).hexdigest()})
                    gaps = invoke(binary, roots["gaps-674"], *options)
                    require(gaps.returncode == 1 and gaps.stdout == "", "mixed gaps emitted partial policy")
                    missing = re.findall(r"Terraform reference is not mapped by AWS provider data: ([^\r\n]+)", gaps.stderr)
                    require(missing == MISSING, f"missing diagnostics are not complete, unique and ordered: {missing}")
                    results.append({"case": "multi-gap", "format": output, "conditional": include,
                                    "stdout_empty": True, "missing": missing})
                    update = invoke(binary, roots["role-674"], *options, "--lifecycle", "update")
                    require(update.returncode == 1 and update.stdout == "", "update-only permissionless success")
                    require("no applicable provider handlers" in update.stderr, "unexpected update-only error")
                    held = invoke(binary, roots["held-675"], *options)
                    require(held.returncode == 1 and held.stdout == "", "held provider version became usable")
                    require("unsupported" in held.stderr and "6.75.0" in held.stderr, "unexpected held-version error")
                    results.extend([{"case": "update-only", "format": output, "conditional": include, "stdout_empty": True},
                                    {"case": "held-675", "format": output, "conditional": include, "stdout_empty": True}])
        require(all(Path(path).read_bytes() == content for path, content in before.items()), "fixture bytes changed")
        require(all(not (root / ".terraform").exists() for root in roots.values()), "analysis initialized Terraform")
    return {"kind": "consumer-contract-only", "binary": str(binary),
            "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(), "stage": stage,
            "checks": results, "homebrew_upgrade_verified": False, "release_provenance_verified": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True)
    parser.add_argument("--stage", choices=["old", "new"], required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.binary, args.stage), indent=2))
