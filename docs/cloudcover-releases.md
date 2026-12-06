# CloudCover release admission

CloudCover's formula publisher and its readiness gate have separate jobs. The
publisher polls hourly for stable official release metadata, checks the existing
formula-only publication contract and creates a draft. It cannot publish CI or
other source files. The readiness workflow uses the same repository-scoped App
and protected main-only environment; no new App rights or credentials are needed.

A completed `brew test-bot` run prompts readiness, and an hourly read-only poll
catches missing or stalled checks. The callback filters to
`bump-cloudcover-*` branch completions; unrelated PR/main
completions do not. Readiness has its own concurrency group, so it cannot replace
a pending scheduled publisher in GitHub's single-pending-run queue.
Only the canonical updater App's current
`bump-cloudcover-VERSION` PR is eligible. Old draft PRs are not promoted or edited.
The proposed formula must exactly match the trusted updater's output from the
published tag and four complete POSIX archives. The release commit must be
signed, declare the matching CLI version and be reachable from CloudCover main. An executable/symlink formula,
additional file, conflicting review, unresolved thread, changed protection rule,
missing check, wrong integration or ambiguous evidence holds the candidate.

The native jobs execute code from the protected tap main, never PR code. They
validate all four downloaded archive digests, sizes, layouts and architectures
before changing an ephemeral formula. On native macOS ARM64 and Linux x86-64,
they install the current main version and perform a normal Homebrew upgrade to
the candidate. These are separate fresh hosted VMs, with no job container or
privileged container option. Native jobs have only read scopes and no updater
environment or App key; completion runs on a separate Ubuntu VM. The real
PATH/keg/payload must match. Synthetic CLI contracts
exercise the 6.74 role attachment, complete multi-gap errors, JSON/HCL and both
conditional modes, update-only rejection, and the retained 6.75 safety hold.
There is no Terraform initialization or AWS operation. Formula bytes are restored
on failure as well as success. A future intentional CLI contract change needs
its own source review; this gate cannot infer that a failure is safe.

Native receipts are read only from this trusted workflow run, bounded and
checksum-checked, and bound to source/head/release/formula/architecture and
successful jobs. Read-side admission repeats after native execution. Only then
can the existing App mark the draft ready and request an expected-head normal
squash. Draft `clean`, `blocked` and `draft` states can proceed to native tests
only when REST says the tree is mergeable and all other evidence passes. After
ready, admission repeats with fresh rules, reviews, exact-head checks and merge
tree, requiring a non-draft `clean` state. Dirty, unknown or blocked post-ready
states never reach the merge call. GitHub's current protection rules still decide whether it may merge.
There is no admin flag, approval forgery, auto-merge setting change or bypass.
The merged tree is checked against the tested merge tree. A concurrent main
change holds admission for a fresh run; a post-merge tree mismatch is reported
for review, never overwritten or rolled back automatically.

Incomplete uploads and queued checks remain pending. At two hours since release
publication they become alertable; failed checks or rejected evidence alert
immediately. Alerts use PR comments through the existing PR-write permission,
with at most one owner mention per release/head per UTC day. Before a PR exists,
the relevant 0.5.2 upgrade thread (#31) receives the alert. No Issues-write scope
is added. Failed admission never becomes a permissive success or a forced merge.

GitHub schedules are best effort. This workflow cannot detect a total outage of
its own scheduler while it is not running. An independent ownership monitor
should check the latest successful readiness poll against published CloudCover
and tap versions, and alert if no poll arrives for two hours. That monitor only
needs existing public/read-only access. Do not expand publisher credentials or
relax repository protections to work around a scheduler or runner outage.

Tests use labelled future-release boundary substitutes. The 0.3.6 to 0.5.2
native upgrade receipts prove the existing runner/install paths. Before the
first later release, the future App ready/merge calls and the generic current-main
to-candidate transaction have not been exercised in production. Keep this source
change separately reviewed from any formula bump.

## No-write activation validation

Before activation, the readiness PR's ordinary read-only consumer workflow
replays the real 0.3.6 to 0.5.2 upgrade on macOS ARM64 and a fresh Ubuntu x86-64
host. It cannot authorize completion: its workflow path and source binding differ
from trusted readiness receipts. No fake later release, PR or ref is required.
The live `plan` CLI can also be run read-only against exact current main; with
0.5.2 already current it returns idle and selects no older draft.

After independent review and protected source merge, an eligible maintainer can
manually run this workflow with `observe_only: true` (the default). Its complete
job is skipped before entering the updater environment or creating the App token,
even if evidence fails. Read the saved `readiness-plan` artifact, exact source,
check bindings and any native receipts. There are no comments, ready transitions,
merges or repository/publication writes in that mode. CI logs and evidence
artifacts, and temporary local test kegs, are still produced. Do not dispatch without that flag to
claim a no-write validation. Schedule/event runs retain the reviewed normal path.
Keep the independent scheduler-outage watcher in place. A future real App ready
transition remains unverified until an actual eligible release reaches it.

GitHub documents the [default-branch `workflow_run` security boundary](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run)
and permits [PR comments with existing Pull requests write access](https://docs.github.com/en/rest/issues/comments#create-an-issue-comment).
