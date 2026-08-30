# ToYouGen GitHub Recovery Qualification — 2026-08-30

## 1. Decision

**QUALIFIED WITH PROJECT-DATA LIMITATIONS.** GitHub was verified as an
off-machine recovery point for the current ToYouGen source code, published
milestone history, recovery refs, and permanent recovery instructions. A direct
fresh clone independently installed its dependencies, passed the complete
offline regression suite, started the application, returned a healthy local
HTTP response, and stopped safely.

GitHub is not a backup for `%LOCALAPPDATA%\ToYouGen`, private projects, generated
media, exports, API secrets, or locally installed tools. Those items require a
separate off-machine backup plan.

## 2. Repository identity and starting state

| Item | Evidence |
| --- | --- |
| Repository/worktree | `C:\Users\QBIT PC\.codex\worktrees\2a45\ToYouGen` |
| Repository root | `C:\Users\QBIT PC\.codex\worktrees\2a45\ToYouGen` |
| Trusted origin | `https://github.com/RevEtern1ty/ToYouGen.git` |
| Git version | `2.49.0.windows.1` |
| Starting branch | `Development-step-25-full-project-audit-hardening` |
| Starting HEAD | `785a10e85e50464a59fc4601703e682e0f6d10dc` |
| Starting status | clean; no upstream configured |
| Historical Step 24 | `e2db9f9dd4fcf11bbeff0863d6f3ba5c86924c46` |
| Step 25 application/audit baseline | `785a10e85e50464a59fc4601703e682e0f6d10dc` |
| Step 24 to baseline | valid ancestor relationship; 8 commits |

`git ls-remote origin` and `git fetch origin --prune` both succeeded. Remote
HEAD resolves to `main`; this task did not modify, merge, or push `main`.

## 3. Why committed branches were absent from GitHub

The local Step 22–25 milestone branches were committed but had never been
pushed. A commit writes objects and advances a branch ref only in the local Git
repository. GitHub can show that branch only after `git push origin <branch>`
publishes the ref. This was the direct reason the GitHub Branches page stopped
at Step 21 even though later local commits existed.

The preservation task pushed the missing refs without changing any commit,
rebasing, force-pushing, or merging them. After each push, `git ls-remote
--heads` returned the exact local SHA.

## 4. Worktree, stash, and valuable-work audit

The current Step 25 worktree was clean. Linked worktrees and seven existing
stashes were inventoried without deletion or mutation.

| Location/state | Classification and disposition |
| --- | --- |
| Main `Development` worktree | Four small untracked files under `data/`; machine-local runtime/project input, ignored by current Step 25, not uploaded |
| Step 10 worktree | Two modified tracked regression-test files plus generated `.s10all` output |
| Step 21 worktree | Generated pytest/runtime fixture directories only |
| Other feature/milestone worktrees | clean |
| Existing stash list | seven entries preserved unchanged |
| Existing `recovery/*` commits | unique historical WIP; published as explicit recovery refs |

The two tracked Step 10 test changes were not discarded or mixed into current
Step 25. `git stash create` produced a non-destructive snapshot commit while the
worktree and stash list remained unchanged (`7` entries before and after). The
snapshot was published as:

```text
recovery/step10-uncommitted-tests-20260830
81c7330c52cf09fe81165590b21ac95b974d296b
```

Only the two tracked test files are in that snapshot. Generated `.s10all`
artifacts were intentionally excluded.

The older stashes remain local safety evidence. Their relevant large WIP source
states are also protected by the published `recovery/codex-2804`,
`recovery/codex-2b2a`, and `recovery/editable-artifacts-da16` refs. Stashes that
represent old rollback/split states were not uploaded as raw stash commits,
because they also contain obsolete or runtime-oriented tree state and are not
required to reconstruct the current working version.

## 5. Commits created by this task

| SHA | Commit | Reason for separation |
| --- | --- | --- |
| `f44cb4ec401b8a04c997f0cf661c109f70a60628` | `docs(audit): restore repository language compliance` | Removes one permanent Cyrillic literal from the English Step 25 audit report; isolated policy correction |
| `7e1e6db2ac34308e58f149da14c9300f96abaddc` | `docs(recovery): document GitHub disaster recovery` | Adds the operator recovery runbook without mixing it with the policy fix |
| tag target | `docs(audit): publish GitHub recovery qualification` | This report is the only final publication delta; its exact commit is the remote `step25-audit-qualified` target |

No application source was changed by this Git preservation task.

## 6. Milestone inventory and local/remote SHA evidence

The Step 6 through Step 25 milestone history is linear. The Step 10 local branch
pointer is an intentional exception in ref freshness, not history integrity:
the linked Step 10 worktree is at `a16517b`, while the remote milestone is three
commits ahead at `439c27c`. The local pointer has zero unique commits, the
remote tip is an ancestor of Step 11, and the same remote tip exists locally as
`codex/step10-integration-verification`. It was not moved because its linked
worktree contains preserved uncommitted tests.

| Step | Local branch SHA | Remote SHA after publication | Status |
| --- | --- | --- | --- |
| 6 | `e018067cb7e71868e3c1f9e928a6f4c0fed0bbb1` | `e018067cb7e71868e3c1f9e928a6f4c0fed0bbb1` | MATCH |
| 7 | `c7b9fce2761cf2c542f3e76fb507bba3d769264b` | `c7b9fce2761cf2c542f3e76fb507bba3d769264b` | MATCH |
| 8 | `33073c9611d433529f4ccbcbdd218a79d6b8c787` | `33073c9611d433529f4ccbcbdd218a79d6b8c787` | MATCH |
| 9 | `29784f2182f9bf70cc1af27e4652df6bc8241846` | `29784f2182f9bf70cc1af27e4652df6bc8241846` | MATCH |
| 10 | `a16517b0b19bd0a32d00e22ac170fd2931ef0dc4` | `439c27c9fe1e18fd6126738a1b699e84d349087d` | REMOTE AHEAD 3; local has no unique commit |
| 11 | `3820e7b597c1b53717fee7d52aca56393db5166c` | `3820e7b597c1b53717fee7d52aca56393db5166c` | MATCH |
| 12 | `aa11845cba82d764b6f0e37dae9caa64a4fb2e1f` | `aa11845cba82d764b6f0e37dae9caa64a4fb2e1f` | MATCH |
| 13 | `79c836a9e765225236df2a74cb3b65b0cbc528f1` | `79c836a9e765225236df2a74cb3b65b0cbc528f1` | MATCH |
| 14 | `8e1a191afb54008524f052ede947ff09adeda629` | `8e1a191afb54008524f052ede947ff09adeda629` | MATCH |
| 15 | `b28e59d2fb8a4b32254b0edc216c46ba0dfb5065` | `b28e59d2fb8a4b32254b0edc216c46ba0dfb5065` | MATCH |
| 16 | `d4e6a2f9a42faa144aaf71c148c1d1a80267553d` | `d4e6a2f9a42faa144aaf71c148c1d1a80267553d` | MATCH |
| 17 | `7e912ea7ab3d7c656a676345b741eccd05b7e42c` | `7e912ea7ab3d7c656a676345b741eccd05b7e42c` | MATCH |
| 18 | `07ca368503fbe3f7e1869f7f3f0eeda5c7a86ccf` | `07ca368503fbe3f7e1869f7f3f0eeda5c7a86ccf` | MATCH |
| 19 | `0a17345152a993a4042013fe0c637e9f62ce961a` | `0a17345152a993a4042013fe0c637e9f62ce961a` | MATCH |
| 20 | `39f8e2db42d13ad410b121dba8c87340757f3bfb` | `39f8e2db42d13ad410b121dba8c87340757f3bfb` | MATCH |
| 21 | `221957f3ca86cf44a94755641d11a6c4f1d86455` | `221957f3ca86cf44a94755641d11a6c4f1d86455` | MATCH |
| 22 | `a3fd47b5513651d204af57b7d69e4664682a1627` | `a3fd47b5513651d204af57b7d69e4664682a1627` | MATCH; newly pushed |
| 23 | `0aeef1ebbd7445d1caa514149eff995b49611908` | `0aeef1ebbd7445d1caa514149eff995b49611908` | MATCH; newly pushed |
| 24 | `e2db9f9dd4fcf11bbeff0863d6f3ba5c86924c46` | `e2db9f9dd4fcf11bbeff0863d6f3ba5c86924c46` | MATCH; newly pushed |
| 25 at first publication | `7e1e6db2ac34308e58f149da14c9300f96abaddc` | `7e1e6db2ac34308e58f149da14c9300f96abaddc` | MATCH; newly pushed |
| 25 final | `step25-audit-qualified^{commit}` | same remote branch SHA | MATCH after report publication |

## 7. Branches published

Milestones were pushed in chronological order:

1. `Development-step-22-etsy-repurpose-studio`
2. `Development-step-23-repurpose-quality-ux-hardening`
3. `Development-step-24-digital-product-engine-2.0`
4. `Development-step-25-full-project-audit-hardening`

Historical safety refs were then pushed explicitly:

| Recovery branch | Verified local/remote SHA |
| --- | --- |
| `recovery/codex-2804` | `44a6c32f2b5329309216b5be646ac458bc81adbc` |
| `recovery/codex-2b2a` | `cfd4860963ca983cea996fe1794559ca835bf2d2` |
| `recovery/editable-artifacts-da16` | `a369008bb4d0403191b1c7b0df1254f43037fc47` |
| `recovery/legacy-step3` | `b84321f04302300e7b4d0701600310d738d696fc` |
| `recovery/step10-uncommitted-tests-20260830` | `81c7330c52cf09fe81165590b21ac95b974d296b` |

The secret-pattern filename scan across all published milestone and recovery
trees returned zero matches for common OpenAI/GitHub/AWS token and private-key
patterns. No private runtime directory was pushed.

## 8. Pre-publication qualification

| Gate | Result |
| --- | --- |
| Dependency lock | expected and actual SHA-256 `aa9427c041856d4c080eae009bce215c465086867a8b49894fa4fd7bb280a63f` |
| Python compile | PASS: `core`, `cli`, `ui`, `scripts`, `tests` |
| Frontend JavaScript | PASS: all top-level `ui/frontend/*.js` with Node `v24.12.0` |
| Repository language policy | PASS: 558 checked, 34 explicitly localized skipped |
| Dependency consistency | PASS: no broken requirements |
| Full pytest | `837 passed, 5 skipped in 118.31s` |
| Git diff/status | clean before publication |

The five skips are explicit and unchanged: paid ElevenLabs smoke, paid OpenAI
smoke, two real FFmpeg/ffprobe cases because the tools are absent, and the
opt-in local visual-provider smoke. No paid provider call was made.

Two qualification harness mistakes were retained in the evidence rather than
hidden:

- An initially overlong temp root caused 29 Windows path-related failures
  (`808 passed, 5 skipped`). Re-running the unchanged source with the documented
  short basetemp `C:\tgq25-20260830` passed fully.
- A second all-test pass reached 100%, but pytest could not write a JUnit file
  directly under `C:\`. Re-running without that inaccessible report path
  produced the formal zero exit code above.

These were environment/output-path errors, not source failures.

## 9. Fresh-clone disaster-recovery qualification

| Item | Evidence |
| --- | --- |
| Clone source | direct HTTPS clone from trusted origin |
| Clone path | `C:\Users\QBIT PC\AppData\Local\Temp\toyougen-github-recovery-20260830` |
| Checked-out branch | `Development-step-25-full-project-audit-hardening` |
| Candidate clone HEAD | `7e1e6db2ac34308e58f149da14c9300f96abaddc` |
| Candidate remote SHA | same |
| Required files | README, installer, lock/checksum, Step 24/25 reports, recovery runbook present |
| Independent environment | clone-local `.venv`; no original `.runtime-step24-deps` used |
| Isolated runtime | `C:\Users\QBIT PC\AppData\Local\Temp\toyougen-github-recovery-runtime-20260830` |
| Installer/Doctor | PASS; schema migrated to compatible version 1; first-run `READY_WITH_WARNINGS` because optional tools/providers were absent |
| Clone compile/JS/language/pip | PASS |
| Clone full pytest | `837 passed, 5 skipped in 118.65s` |
| Application launch | PASS on `127.0.0.1:8897` |
| HTTP health | `READY`, application `ToYouGen`, version `1.0.0-rc.1` |
| Safe stop | PASS |
| Clone worktree | clean; `.venv` and compiled caches are ignored |

After this report is committed and the recovery tag is published, the same
independent clone fetches the tag, checks out its exact target, and reruns the
focused recovery/document gates. The only source-tree delta from the fully
tested candidate is this Markdown report.

## 10. Recovery anchor

The final publication creates and pushes only this annotated tag:

```text
step25-audit-qualified
ToYouGen Step 25 qualified audit and recovery checkpoint
```

The tag points to the commit containing this report. Because a Git commit cannot
embed its own cryptographic SHA, the authoritative exact final SHA is the tag
target and is verified with:

```powershell
git rev-list -n 1 step25-audit-qualified
git rev-parse origin/Development-step-25-full-project-audit-hardening
git ls-remote --tags origin step25-audit-qualified
git ls-remote --tags origin "step25-audit-qualified^{}"
```

The peeled tag target and the remote Step 25 branch must be identical. The final
operator summary records that exact value.

## 11. Git integrity and safety

`git fsck --full --no-progress` returned exit code 0. It reported only dangling
blobs/trees created by normal staging, stash, and preservation operations; it
reported no corrupt or missing object.

No destructive or history-rewriting command was used. Specifically, this task
performed no reset, clean, rebase, squash, branch deletion, tag deletion,
force-push, merge, or main-branch change.

## 12. Non-Git data audit

The managed `%LOCALAPPDATA%\ToYouGen` root existed during qualification. Only
aggregate metadata was inspected; no content or secret was printed.

| Managed directory | Files | Bytes | GitHub protection |
| --- | ---: | ---: | --- |
| `backups` | 17 | 28,645 | No |
| `cache` | 0 | 0 | No; rebuildable |
| `config` | 1 | 675 | No |
| `exports` | 0 | 0 | No |
| `logs` | 6 | 9,004 | No |
| `outputs` | 1 | 235 | No |
| `projects` | 1 | 172 | No |
| `runtime` | 2 | 430 | No |
| `secrets` | 0 | 0 | No; never commit secrets |

ToYouGen backup archives protect selected project state only while the archive
itself survives. Existing `.tygbackup` files must be copied to a separately
secured off-machine location. GitHub also does not restore API keys, DPAPI
secrets, provider authorization, generated media, FFmpeg, Node.js, Python, or a
virtual environment.

## 13. Findings and remaining risks

| Severity | Finding | Disposition |
| --- | --- | --- |
| P1 | Step 22–25 were committed but local-only | RESOLVED: branches pushed and exact SHA verified |
| P1 | Unique historical recovery commits and two Step 10 test edits were local-only | RESOLVED: five recovery refs pushed and verified |
| P2 | No permanent GitHub recovery procedure | RESOLVED: `docs/GITHUB_RECOVERY.md` committed |
| P2 | Current language gate failed on one Cyrillic audit-report literal | RESOLVED: isolated correction; gate passes |
| P2 | Managed project/runtime data is not protected by GitHub | OPEN BY DESIGN: requires separate encrypted/off-machine backups |
| P3 | Local Step 10 milestone pointer is three commits behind remote | DOCUMENTED: remote has the correct recoverable milestone; local pointer was not moved because its worktree has preserved edits |
| Environmental | FFmpeg/ffprobe and opt-in provider prerequisites absent | DOCUMENTED: source/app recovery succeeds; real media and paid-provider claims are not made |

## 14. Exact source recovery commands

```powershell
Set-Location C:\Path\Where\You\Keep\Source
git clone https://github.com/RevEtern1ty/ToYouGen.git ToYouGen
Set-Location .\ToYouGen
git fetch --all --tags --prune
git checkout --detach step25-audit-qualified
$expected = git rev-list -n 1 step25-audit-qualified
$actual = git rev-parse HEAD
if ($actual -ne $expected) { throw "Recovery SHA mismatch" }
git status --short --branch

$qualificationRoot = Join-Path $env:TEMP ("toyougen-recovery-" + [guid]::NewGuid())
$dataRoot = Join-Path $qualificationRoot "runtime"
$testRoot = "C:\tgy-tests"
New-Item -ItemType Directory -Path $qualificationRoot | Out-Null
.\install.ps1 -DataRoot $dataRoot -LegacyMode Skip
.\.venv\Scripts\python.exe -m compileall -q core cli ui scripts tests
.\.venv\Scripts\python.exe scripts\check_repository_language.py
.\.venv\Scripts\python.exe -m pytest -q -rs -p no:cacheprovider `
  --basetemp $testRoot
```

Use a new, empty, short `--basetemp` path for each qualification. See
`docs/GITHUB_RECOVERY.md` for Node syntax, launch, health, and stop commands.

## 15. Historical inspection and safe continuation commands

Inspect the previous product-engine milestone without moving a branch:

```powershell
git switch --detach origin/Development-step-24-digital-product-engine-2.0
git rev-parse HEAD
```

Return to the qualified checkpoint:

```powershell
git switch --detach step25-audit-qualified
```

Continue development safely on a new branch:

```powershell
git switch -c Development-step-26-<descriptive-name> step25-audit-qualified
```

Inspect the preserved old Step 10 test work without merging it:

```powershell
git show --stat origin/recovery/step10-uncommitted-tests-20260830
git diff origin/Development-step-10-integration-verification `
  origin/recovery/step10-uncommitted-tests-20260830 -- tests
```

## 16. Final status contract

The original Step 25 worktree must end clean and tracking the exact remote Step
25 SHA. The fresh clone must end at the exact peeled recovery-tag target with a
clean status. Publication is complete only after those SHA comparisons and the
focused post-tag clone check succeed.
