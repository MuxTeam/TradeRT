# GitHub workflow — common first, parallel second

## Phase 0: one shared baseline

If starting from the ZIP, extract once; from its root run `git init -b main`, `git add .`, `git commit -m "chore: establish TradeRT baseline"`. If using the provided Git bundle instead, `git clone -b main TradeRT_baseline.bundle TradeRT` already restores the verified candidate commit and tag. Do not do both. For an existing repository, inspect `git status`, `git remote -v`, and `git log -5` before copying; never overwrite unrelated changes.

Create an **empty** GitHub repository (no generated README, license or gitignore). Set its URL using `git remote add origin <repo-url>` for a ZIP initialization or `git remote set-url origin <repo-url>` for a bundle clone. Confirm remote URL, then `git push -u origin main` and `git push origin --tags` if using the bundle. Invite the second teammate. No repository URL or credentials are assumed.

One person operates the shared integration branch `feat/common-foundation`; the other reviews or pairs rather than writing overlapping files. Run `python scripts/verify_host.py`. Confirm architecture, target access, data scale and API contract. Open PR to main. Merge only after review and host CI. Tag the agreed commit `v0.2.0-foundation` if not already tagged. No feature branches yet.

## Phase 1: split after explicit approval

Both clone/pull latest main. Person 1 creates `feat/core-data-qnx`; Person 2 creates `feat/benchmark-dashboard`. Each commits independently and opens a PR to main. Use `git fetch origin` and `git merge origin/main` on feature branches; no force-push. Review each other's PR and merge after required checks. Do not push directly to main after setup. Delete merged branches. Shared contract changes require joint approval and one coordinated PR. See ROADMAP for ownership.

## Repository settings (maintainer, GitHub UI)
- Default branch main; prefer squash merge and auto-delete head branches.
- If repository plan supports rulesets/protection: main requires PR, 1 approval and passing `host (ubuntu-latest)` and `host (windows-latest)` checks (select actual check names after first run). Block force pushes and deletion. If unavailable, manually enforce review and CI.
- Add collaborators and assign issues; labels optional: `P0`, `P1`, `core-qnx`, `data-dashboard`, `blocked`.
- No PAT, passwords, raw broker data, QNX SDK or local build files committed. Publish only licensed data/evidence. Host CI is not QNX CI.
- Do not auto-submit to Devpost. Maintainer checks rules, final source, target evidence and video.

## Common Codex prompt
Read AGENTS.md, README.md, docs/ARCHITECTURE.md, docs/ROADMAP.md, docs/API_CONTRACT.md and docs/GITHUB_WORKFLOW.md. Work in Phase 0 only. Inspect local and remote Git state before changes. Use feat/common-foundation if a Git repository exists. Verify the entire pipeline and target-access prerequisites; fix only blocking defects. Preserve v1 contracts. Run python scripts/verify_host.py. Push a reviewed PR only if the remote is configured and authorized. Do not split tasks or begin Phase 1 until the user approves the foundation. Report commands, exact evidence and blockers. No force-push or fabricated results.
