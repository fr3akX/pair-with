# Separate pairs in one repo

## Why

The user wants more than one pair running in the same repo at once: for example one pair on the app and another on the backend. Today a second run collides with the first:

- All live state (`state.json`, locks, events, `supervisor.log`) is in `<git common dir>/backlog-duo/`, which every worktree shares. Both runs use agent names such as `claude` and `codex`, so `next --agent claude` from the second run returns the first run's item.
- Agents are found by the labels `pair.repo=<common dir>` and `pair.agent=<name>`. Starting the second run closes the first run's agents, or stops because the first has work active.
- Settings come from the first worktree's root, items are read from `main`, and every merge fast-forwards `main`.

## Goals

- Several pairs run at once in one repo, each fully separate: its own worktree, branch, settings, backlog, state, agents, supervisor and report.
- Setup for a named pair creates its worktree and its own settings.
- A pair's work lands on `main` only when the user says so.
- A run with no pair named behaves exactly as today.

## Non-goals

- Coordination between pairs: no shared backlog, no `depends` across pairs, no overlap check across pairs. The user chose "completely separate for now".
- Landing on `main` automatically or on a schedule.
- A command to delete a pair. The user can remove its worktree and branch with git (see **Known limits**).

## Anti-goals

- A pair's run touching another pair's items, agents, state or branch.
- Starting one pair closing another pair's agents.
- Breaking the existing single-run setup, or changing its settings format.
- Two pairs running checks on the same test machine at once. A machine checkout is dedicated and reset on every run, so machine locks stay shared across the repo.

## Decided by the user

- **Fully separate pairs** (approach A below), not one shared backlog with tagged pairs.
- **Each pair works on its own branch**, `pair/<pair>`, not on `main`.
- **The user decides when a pair's branch merges into `main`.** The agents never do it on their own.

## Approaches considered

- **A. Own worktree and own branch per pair (chosen).** Setup creates a worktree on `pair/<pair>`. The pair's settings name that branch as its main branch, so `pair.py` reads items from it and its merges fast-forward it. Everything that assumes one run per repo gets scoped to the pair. Smallest change, and nothing a pair does reaches `main` until the user asks. Trade-off: each pair drifts from `main`, and clashes between pairs show up when the user lands them.
- **B. Own worktree and settings, but both merge into `main`.** Work reaches `main` continuously, but the pairs then share `main`: separate backlog folders on `main`, rebasing on each other's merges, and one pair's change can break the other's checks partway through its run. Rejected: that's the interaction the user doesn't want.
- **C. One shared run with more agents, and items tagged per pair.** Keeps the cross-pair overlap check and `depends`, but the pairs aren't separate. Rejected for now. It may come back if pairs need to coordinate.

## Design

### Naming

A pair name matches `[a-z0-9][a-z0-9-]*`, such as `app` or `backend`. The run with no pair name is the **default run**, which is today's behaviour.

| Thing | Default run (unchanged) | Pair `<p>` |
|---|---|---|
| Branch the pair builds on | `main_branch` from settings | `pair/<p>` |
| Home worktree | the repo's main worktree | `<repo root>/.backlog-duo-pairs/<p>/` |
| Settings | `<repo root>/.backlog-duo.toml`, tracked | `<git common dir>/backlog-duo/pairs/<p>/settings.toml`, untracked |
| State dir (state, locks, logs, events, supervisor log) | `<git common dir>/backlog-duo/` | `<git common dir>/backlog-duo/pairs/<p>/` |
| Backlog folder on its branch | `docs/backlog/` | `docs/backlog/<p>/` |
| Briefs | `docs/backlog/briefs/` | `docs/backlog/<p>/briefs/` |
| Item branches | `duo/<slug>` | `pairs/<p>/<slug>` |
| Item worktrees | `<repo root>/.backlog-duo-worktrees/<slug>` | `<home>/.backlog-duo-worktrees/<slug>` |
| `hc` agent name | `pair-<name>` | `pair-<p>-<name>` |
| `hc` labels | `pair.agent`, `pair.repo`, `pair.run=default` | `pair.agent`, `pair.repo`, `pair.run=<p>` |

Why these choices:
- Settings live outside the tree, so landing a pair never brings its settings into `main`. That matters because they say `main_branch = "pair/<p>"`.
- The backlog folder includes the pair name, so a pair branch made from `main` doesn't inherit `main`'s open items. Today's `read_backlog` lists `docs/backlog/` without recursing, so the default run never sees pair items after a pair lands.
- Item branches include the pair name, so two pairs can use the same item slug. *(Builder-check call.)* They use `pairs/<p>/` rather than `duo/<p>/` or `pair/<p>/`: git can't hold both `refs/heads/duo/app` and `refs/heads/duo/app/x`, so `duo/<p>/` would clash with a default-run item whose slug is `app`, and `pair/<p>/` would clash with the pair's own branch `pair/<p>`. Nothing else uses `pairs/`.
- `.backlog-duo-pairs/` is added to `.git/info/exclude`, the same way `.backlog-duo-worktrees/` already is.

### How `pair.py` knows which pair it serves

A global `--pair <p>` option names the pair. Without it, `pair.py` checks whether the current directory is inside `<repo root>/.backlog-duo-pairs/<p>/`, including that pair's item worktrees, which sit inside its home, and uses that `<p>`. Otherwise it serves the default run. Every command except `new-pair` resolves the pair once in `Ctx`, and all of the paths in the table come from it. In a pair, `Ctx.root` means the pair's home where paths are built, while git commands that need the repository can run from any worktree.

An unknown pair name, or a home with no settings file, is a setup error (exit 2) that names the missing path.

### Setting up a pair: `pair.py new-pair <p> [--from <branch>]`

`--from` defaults to the default run's `main_branch`, or to `main` if there's no repo settings file. The command:

1. Refuses if the name is invalid, or if `pair/<p>` or the home already exists. Re-running setup isn't creating, so the user removes the old pair first.
2. Creates branch `pair/<p>` from `--from` and adds the home worktree on it.
3. Writes a starting `settings.toml`. If the repo has `.backlog-duo.toml`, the starting file is a copy of it with `main_branch = "pair/<p>"`. Otherwise it's a minimal file in the shape of `references/settings-example.toml`, with `main_branch = "pair/<p>"`. If the copied file sets `push_after_merge = true`, the command sets it to false and warns. Pushing a pair branch is the user's call.
4. Prints JSON: home, branch, settings path, and the next step.

The agent then does **First-time setup** against that settings file. It fills in agents and checks, runs each check once in the home, and gets the user's approval. Settings are edited in place, not committed. Items and briefs are committed on `pair/<p>`, in the pair's home, under `docs/backlog/<p>/`. "Commit on the main branch" in **Turning an issue into items** step 6 and **Re-prioritizing** step 4 means the pair's branch.

### Running a pair

The user names the pair: `pair with codex on app`, or `pair with codex astra high on backend`. The first agent:

1. `cd`s to the pair's home if it exists, or runs `new-pair` and does setup if it doesn't.
2. Follows **Starting a run** as today, from the home. Every `hc` lookup and start adds `--label pair.run=<p>` and uses the name `pair-<p>-<name>`. The other agent and the supervisor start with `--cwd <home>`, and their prompt names the pair: "...You are joining pair '<p>' as agent '<name>'...". Their `pair.py` calls work by directory, and the skill tells them to pass `--pair <p>` anyway.
3. Closes only agents carrying this pair's `pair.run` label, following the existing close-the-previous-run rules.

The default run's lookups add `--label pair.run=default`, so they never match a pair's agents.

### Landing a pair on `main`: `pair.py land --pair <p>`

Run only when the user asks for it, by an agent the user tells to do it, with the user present.

*(Builder-check calls: the land worktree, the snapshot, and fixes made there.)* `land` never touches the pair's home or `pair/<p>`, so the pair can keep running while a landing happens. It lands a snapshot: `pair/<p>` as it stands when `land` first starts.

1. Creates, or reuses on a re-run, a **land worktree** at `<home>/.backlog-duo-land/`, inside the home so directory resolution still finds the pair; `.backlog-duo-land/` is added to `.git/info/exclude`. It's detached at the current `main` (the default run's `main_branch`). The snapshot sha is recorded in the pair's state as `landing: {sha, worktree, started_at}`.
2. In the land worktree, runs `git merge --no-ff <snapshot sha>`, so `main` is the first parent and `git log --first-parent main` stays readable. On conflict it leaves the merge in progress and exits 5 with the conflicting paths. The agent resolves them with the user and commits, then runs `land` again. On a re-run, `land` finds the merge committed and goes on to step 3.
3. Runs every check the pair's settings trigger for the diff between `main` and the land worktree's HEAD, in the land worktree, with the same check code and machine locks as `merge`. Exit 1 on failure. The agent fixes it in the land worktree with commits made there, with the user present, then runs `land` again. This is the one place an agent commits outside `pair.py merge`. The skill says so in **Off limits** and **Red flags**.
4. Fast-forwards `main` to the tested commit with the existing `update_main` logic, which refuses if `main` moved. When `main` has moved, the next `land` rebuilds the landing on top of the new `main`: it checks out the new `main` and merges the previous landing into it, so `main` stays the first parent. Then it retests. It doesn't push.
5. Removes the land worktree, clears `landing`, logs a `land` event in the pair's events, and reports the commit, what landed, and the pair's items that were still in flight and so weren't included.

A landing that stopped resumes its first snapshot. Its result says `resumed` and `pair_ahead_by` when the pair has merged more since. `land --abort` drops an unfinished landing and its worktree, so the next `land` takes a fresh snapshot. *(Final-review call.)*

`land` takes the repo-wide default-run merge lock only for the fast-forward in step 4, so a landing never races a default-run merge or another pair's landing to `main`. The pair's own merge lock isn't involved, so the pair's merges carry on.

After a landing, `pair/<p>` doesn't get `main`, the other pair's work, or the fixes made while landing. The pair keeps building on its own branch. The next `land` merges again from the new merge base, so already-landed work isn't merged twice. *(Builder-check call.)* Bringing `main` into a pair is left for later (see **Known limits**).

### What stays shared

- Machine locks (`machine-<name>.lock`) and machine pid files stay in `<git common dir>/backlog-duo/`, because a test machine has one dedicated checkout. A pair waits in line for it as runs do today. Two pairs whose settings name the same machine with different `checkout` paths are fine, but still share the lock per machine name. The builder can key the lock on `ssh` + `checkout` if that's simpler and correct.
- The `.git/info/exclude` entries.

### Other commands

- `status`, `report`, `pause`, `resume`, `doctor`, `release`, `escalate`, `requeue` and `setup-machine` act on the resolved pair only. `doctor` reports which pair it resolved, its branch and home. `doctor` with no pair also lists existing pairs, read from `<git common dir>/backlog-duo/pairs/*/settings.toml`.
- `merge` within a pair fast-forwards `pair/<p>`. Today's `main_worktree()` finds the home, because the home has `pair/<p>` checked out. The pair's merge lock is in its own state dir, so pairs never wait on each other's merges.

### `SKILL.md` changes

- A **Pairs** section: when the user names a pair, the table above in short, `new-pair`, `--pair`, and `land`.
- **Starting a run**, **Supervising a run** and **Re-prioritizing**: add `pair.run=<p>` to every lookup and start, use names `pair-<p>-<name>`, use the home as `--cwd`, and put the supervisor log path in the pair's state dir.
- **Turning an issue into items** and **Running toward a goal**: backlog and briefs paths, including `plan-batch` `touches: docs/backlog/<p>/**`, and commits on `pair/<p>`.
- **Off limits**: an agent in a pair never touches another pair's home, branch or state, and runs `land` only when the user asks.
- Red flags: "I'll land the pair now that the backlog is empty", and "the other pair's agent looks stuck, I'll nudge it".
- Description line: add "pair on app", "start a second pair", "land the app pair".
- README: one paragraph on pairs.

### Tests

Extend `tests/test_pair.py` with the existing throwaway-repo style:

- `new-pair` creates the branch, home and settings. It copies repo settings with `main_branch` rewritten and `push_after_merge` forced off. It refuses an existing pair and a bad name.
- Two pairs with the same agent names and the same item slug each claim, submit, review and merge their own item. Each fast-forwards only its own branch, and `main` doesn't move.
- Directory resolution works from the home and from an item worktree inside it. `--pair` overrides it.
- A pair doesn't see `main`'s `docs/backlog/` items, and the default run doesn't see `docs/backlog/<p>/` items.
- Machine lock: a check on the same machine from two pairs runs one at a time (fake ssh, as existing tests do).
- `land`: lands a snapshot while the pair has an item in progress, and leaves `pair/<p>` and the home untouched. `main`'s first parent is the old `main`. It reports conflicts with exit 5 and finishes on the re-run after the conflict is committed. A failing check exits 1 and passes on the re-run after a fix commit. When `main` moved, it exits 5 and the re-run merges the new `main` and lands. The land worktree is removed afterwards.
- Default run unchanged: the whole existing suite passes without edits, apart from label strings in any test that checks them.

## Known limits

- Clashes between pairs show up only when the user lands them.
- A pair never sees `main`, the other pair's landed work, or the fixes made while landing it. A conflict fix or check fix made in the land worktree is on `main` but not on `pair/<p>`. If it fixed a bug in the pair's own code, the pair may build further on the unfixed version until the user brings `main` into the pair, which is future work.
- No command removes a pair. By hand: `git worktree remove .backlog-duo-pairs/<p>`, `git branch -D pair/<p>`, and delete `<git common dir>/backlog-duo/pairs/<p>/`.
- Agents from runs started before this change don't have `pair.run=default`, so the next default run won't find and close them. The user closes them once by hand.
- Pair settings aren't versioned.

## Left to the builder

- How `Ctx` carries the pair (one object with the resolved paths is enough).
- Exact JSON field names for `new-pair` and `land`.
- Whether `land` reuses `run_checks` directly or a thin variant that takes a diff range instead of an item.
- Wording of the new `SKILL.md` text, kept in the existing style: short, direct, and imperative.
