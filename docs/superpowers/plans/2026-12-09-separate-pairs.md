# Separate Pairs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let several fully separate pairs run in one repo, each on its own branch `pair/<p>` with its own worktree, settings, backlog and state, and land a pair on `main` only when the user asks.

**Architecture:** `pair.py` resolves a pair (from `--pair` or the current directory) once in `Ctx`. Every path that today assumes one run per repo (settings, state dir, backlog folder, item branch prefix, worktree root) comes from `Ctx`, and the default run keeps today's values. A new `new-pair` command creates a pair. A new `land` command merges a snapshot of `pair/<p>` into `main` in a throwaway worktree, runs the checks there, and fast-forwards `main`. `SKILL.md` gains a **Pairs** section, and its `hc` lookups gain a `pair.run` label.

**Tech Stack:** Python 3.11+ stdlib only (`tomllib`, `argparse`, `fcntl`), git CLI, `unittest` end-to-end tests against throwaway repos.

**Spec:** `docs/superpowers/specs/2026-12-09-separate-pairs-design.md`

## Global Constraints

- Pair name regex: `[a-z0-9][a-z0-9-]*`. Invalid names exit 2.
- Pair branch `pair/<p>`; home `<repo root>/.backlog-duo-pairs/<p>/`; settings and state `<git common dir>/backlog-duo/pairs/<p>/` (settings file `settings.toml`); backlog `docs/backlog/<p>/`; item branches `pairs/<p>/<slug>`; item worktrees `<home>/.backlog-duo-worktrees/<slug>`; land worktree `<home>/.backlog-duo-land/`.
- Default run (no pair resolved): every path, branch name and output unchanged. The existing test suite passes without edits.
- Machine locks (`machine-<name>.lock`) always live in `<git common dir>/backlog-duo/`, shared by every pair and the default run.
- `land` holds the repo-wide `<git common dir>/backlog-duo/merge.lock` only around the fast-forward of `main`.
- `new-pair` forces `push_after_merge = false` in a copied settings file and warns when it changed it.
- `land` never pushes and never touches `pair/<p>` or the home's checkout.
- Every command prints one JSON object. Exit codes keep their meanings from the module docstring.
- Stdlib only. Don't add `tomli_w`. Settings are rewritten as text (see Task 1).

## Review Focus

1. **Running `pair.py` from the repo root while a pair exists.** That must serve the default run, never a pair. Covered by `test_root_still_serves_default_run_with_a_pair_present` (Task 1).
2. **Two pairs using the same item slug and the same agent names.** Each must claim, merge and clean up only its own item. Covered by `test_two_pairs_with_same_slug_and_agents_stay_separate` (Task 2).
3. **Running `land` twice in a row with nothing new on `pair/<p>`.** The second run must report nothing to land, not make an empty merge commit. Covered by `test_land_with_nothing_new_changes_nothing` (Task 3).
4. **A pair whose item worktree is the current directory when `land` runs.** `land` still resolves the pair and leaves that worktree alone. Covered because `test_land_while_pair_has_work_in_progress` runs `land` from the item worktree (Task 3).
5. **A default-run item whose slug equals a pair name.** For example, slug `app` with pair `app`: both claim fine, because branches are `duo/app` and `pair/app` / `pairs/app/...`. Covered by `test_default_item_named_like_a_pair_still_claims` (Task 2).

---

### Task 1: Pair resolution and `new-pair`

**Files:**
- Modify: `skills/pair-with/scripts/pair.py` (constants near line 37; `Ctx` lines 136-179; `cmd_doctor` lines 1175-1211; `main` lines 1214-1263; module docstring)
- Test: `tests/test_pair.py` (new `class Pairs(Base)`; `Repo.pair` gains a `cwd` keyword)

**Interfaces:**
- Produces, in `pair.py`:
  - constants `PAIRS_DIR = ".backlog-duo-pairs"`, `LAND_DIR = ".backlog-duo-land"`, `PAIR_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")`
  - `repo_root() -> Path`: the main worktree's path (first entry of `git worktree list --porcelain`)
  - `common_dir() -> Path`
  - `default_main(root: Path) -> str`: `main_branch` from `<root>/.backlog-duo.toml` if that file exists and parses, else `"main"`
  - `resolve_pair(explicit: str | None, root: Path) -> str | None`: `explicit` if given. Otherwise, if `Path.cwd().resolve()` is inside `root / PAIRS_DIR`, the first path part below it. Otherwise `None`.
  - `Ctx(pair: str | None)` with these attributes:
    - `pair`
    - `repo_root`
    - `repo_state_dir` (`common/"backlog-duo"`)
    - `root`: home for a pair, else `repo_root`
    - `state_dir`: `repo_state_dir/"pairs"/p` for a pair, else `repo_state_dir`
    - `settings_path`
    - `backlog_dir`: `"docs/backlog/<p>"` or `"docs/backlog"`
    - `branch_prefix`: `"pairs/<p>/"` or `"duo/"`
    - `main`, `agents`, `settings` (as today)
  - `Ctx.repo_lock_path(name) -> Path`: always under `repo_state_dir`
  - `cmd_new_pair(args)`, with no `Ctx`, because the repo may have no settings
  - global CLI option `--pair P`, before the subcommand
- Produces, in tests: `Repo.pair(*args, cwd=None)` and `Repo.new_pair(p) -> Path`, where `new_pair` runs `new-pair`, asserts exit 0 and returns the home.

- [ ] **Step 1: Write the failing tests** in `class Pairs(Base)`:

```python
def test_new_pair_creates_branch_home_and_settings(self):
    repo = self.repo()
    top = repo.root / ".backlog-duo.toml"
    top.write_text("push_after_merge = true\n" + top.read_text())   # top-level key, before any table
    code, out = repo.pair("new-pair", "app")
    self.assertEqual(code, 0, out)
    home = repo.root / ".backlog-duo-pairs/app"
    self.assertEqual(Path(out["home"]), home)
    self.assertEqual(repo.git("rev-parse", "pair/app"), repo.git("rev-parse", "main"))
    self.assertEqual(repo.git("symbolic-ref", "HEAD", cwd=home), "refs/heads/pair/app")
    settings = Path(out["settings"])
    common = Path(repo.git("rev-parse", "--path-format=absolute", "--git-common-dir"))
    self.assertEqual(settings, common / "backlog-duo/pairs/app/settings.toml")
    text = settings.read_text()
    self.assertIn('main_branch = "pair/app"', text)
    self.assertIn("push_after_merge = false", text)
    self.assertTrue(out["warnings"])          # push_after_merge was forced off
    self.assertEqual(repo.git("status", "--porcelain"), "")   # home is excluded

def test_new_pair_refuses_bad_or_existing_name(self):
    repo = self.repo()
    self.assertEqual(repo.pair("new-pair", "App")[0], 2)
    self.assertEqual(repo.pair("new-pair", "-x")[0], 2)
    repo.new_pair("app")
    self.assertEqual(repo.pair("new-pair", "app")[0], 2)

def test_new_pair_without_repo_settings_writes_minimal_settings(self):
    repo = self.repo()
    (repo.root / ".backlog-duo.toml").unlink()
    repo.git("commit", "-qam", "drop settings")
    code, out = repo.pair("new-pair", "app")
    self.assertEqual(code, 0, out)
    self.assertIn('main_branch = "pair/app"', Path(out["settings"]).read_text())

def test_pair_resolves_from_home_and_from_flag(self):
    repo = self.repo()
    home = repo.new_pair("app")
    self.assertEqual(repo.pair("status", cwd=home)[0], 0)
    _, out = repo.pair("doctor", cwd=home)
    self.assertEqual((out.get("pair"), out.get("branch")), ("app", "pair/app"))
    _, out = repo.pair("--pair", "app", "doctor")
    self.assertEqual(out.get("pair"), "app")

def test_root_still_serves_default_run_with_a_pair_present(self):
    repo = self.repo()
    repo.new_pair("app")
    _, out = repo.pair("doctor")
    self.assertIsNone(out.get("pair"))
    self.assertEqual(out.get("pairs"), ["app"])

def test_unknown_pair_is_a_setup_error(self):
    repo = self.repo()
    code, out = repo.pair("--pair", "nope", "status")
    self.assertEqual(code, 2)
    self.assertIn("pairs/nope/settings.toml", out["message"])
```

Doctor exits 2 in tests because `HC_TERMINAL_ID` is unset. Make `doctor` include `pair`, `branch`, `home` and, in the default run, `pairs` in **both** its problem and ok outputs, so these assertions hold.

- [ ] **Step 2: Run to verify they fail**

Run: `python3 -m unittest tests.test_pair.Pairs -v`
Expected: FAIL. `new-pair` is an invalid choice, and `--pair` is unrecognized.

- [ ] **Step 3: Implement.**
  - **`Ctx.__init__(self, pair=None)`**: compute the attributes listed in Interfaces. For a pair:
    - If the settings file is missing, raise `Refused(f"no pair {p!r}: {settings_path} is missing; run new-pair", code=2)`.
    - If the home is missing, raise a similar refusal naming the home.
  - **`main()`**: add the global `--pair`. Dispatch `new-pair` to `cmd_new_pair(args)` without building `Ctx`. Otherwise build `Ctx(resolve_pair(args.pair, repo_root()))`.
  - **`cmd_new_pair`**, in this order:
    1. Validate the name with `PAIR_NAME.fullmatch`.
    2. `--from` defaults to `default_main(repo_root())`.
    3. Refuse (exit 2) if `refs/heads/pair/<p>`, the home, or the settings file exists.
    4. Append `/.backlog-duo-pairs/`, `/.backlog-duo-land/` and `/.backlog-duo-worktrees/` to `<common>/info/exclude` when they're missing (same idiom as `create_worktree`).
    5. Run `git worktree add -b pair/<p> <home> <from>` from `repo_root`.
    6. Write the settings. Take the text of `<repo_root>/.backlog-duo.toml`, or the minimal template, and set the `main_branch` and `push_after_merge` lines as described below.
    7. Emit `{"ok": true, "pair", "branch", "home", "settings", "warnings": [...], "next": "do First-time setup against the settings file, from the home"}`.
  - **Settings rewrite.** Use a line-level regex on top-level keys before the first `[` table header. Replace `^main_branch\s*=.*$` with `main_branch = "pair/<p>"`, or insert that line at the top if it's absent. Replace `^push_after_merge\s*=\s*true\b.*$` with `push_after_merge = false`, and add a warning. Verify with `tomllib.loads` that the result parses and has `main_branch == "pair/<p>"`. Otherwise refuse with exit 2 and remove nothing.
  - **Minimal template:**
    ```toml
    main_branch = "pair/<p>"
    no_checks_needed = ["docs/**"]

    [agents.claude]
    kind = "claude"

    [agents.codex]
    kind = "codex"
    ```
    It deliberately has no `[[checks]]`. First-time setup adds them, and `doctor` reports "settings define no checks" until then. So `Ctx` must still load settings with zero checks, as it does today.
  - **`cmd_doctor`**: add `pair`, `branch` (`ctx.main`) and `home` (`str(ctx.root)`) to both emits. In the default run, also add `pairs`: the sorted names of directories under `repo_state_dir/"pairs"` that contain `settings.toml`.
  - **Docstring**: update the "Live state lives in" paragraph to mention pairs.

- [ ] **Step 4: Run to verify they pass, and that nothing else broke**

Run: `python3 -m unittest discover -s tests`
Expected: OK. All existing tests and the 6 new ones pass.

- [ ] **Step 5: Commit**

```bash
git add skills/pair-with/scripts/pair.py tests/test_pair.py
git commit -m "Add new-pair and resolve a pair from --pair or the current directory"
```

---

### Task 2: Scope a pair's run to its own branch, backlog, state and worktrees

**Files:**
- Modify: `skills/pair-with/scripts/pair.py`:
  - every `BACKLOG_DIR` use: `read_backlog`, `item_problem`, `item_view`, `run_checks`, `merge_locked`, `cmd_doctor`
  - `create_worktree`
  - `run_machine_check`, which uses `ctx.lock_path(f"machine-{name}")`
- Test: `tests/test_pair.py`: `Repo.item` gains `pair=None`; new tests go in `class Pairs`.

**Interfaces:**
- Consumes: `Ctx.backlog_dir`, `Ctx.branch_prefix`, `Ctx.root`, `Ctx.repo_lock_path` (Task 1); `Repo.new_pair` (Task 1).
- Produces:
  - `create_worktree(ctx, slug) -> (branch, path)` with `branch = f"{ctx.branch_prefix}{slug}"` and `path = ctx.root / WORKTREE_DIR / slug`.
  - `BACKLOG_DIR` stays only as the default for `Ctx.backlog_dir`. No function reads it directly.
  - Test helper `Repo.item(..., pair=None)`: with `pair`, it writes `docs/backlog/<p>/<slug>.md` in the home `repo.root/.backlog-duo-pairs/<p>` and commits there, on `pair/<p>`.
  - Test helpers `next`, `work` and `do_item` gain `pair=None`. They pass `cwd=home` to `Repo.pair`.

- [ ] **Step 1: Write the failing tests** in `class Pairs`:

```python
def test_two_pairs_with_same_slug_and_agents_stay_separate(self):
    repo = self.repo()
    main_before = repo.git("rev-parse", "main")
    for p, path in (("app", "web/a.txt"), ("backend", "server/a.txt")):
        repo.new_pair(p)
        repo.item("one", touches=path, pair=p)
    for p, path in (("app", "web/a.txt"), ("backend", "server/a.txt")):
        answer = repo.do_item("claude", path, pair=p)
        self.assertEqual(answer["branch"], f"pairs/{p}/one")
        self.assertTrue(answer["worktree"].startswith(str(repo.root / f".backlog-duo-pairs/{p}/")))
        self.assertEqual(repo.next("codex", pair=p)["action"], "review")
        home = repo.root / f".backlog-duo-pairs/{p}"
        self.assertEqual(repo.pair("merge", "one", "--agent", "codex", cwd=home)[0], 0)
    self.assertEqual(repo.git("rev-parse", "main"), main_before)
    self.assertEqual(repo.git("show", "pair/app:web/a.txt"), "changed")
    self.assertEqual(repo.git("show", "pair/app:server/a.txt"), "base")
    self.assertEqual(repo.git("show", "pair/backend:server/a.txt"), "changed")

def test_pair_ignores_main_backlog_and_default_ignores_pair_backlog(self):
    repo = self.repo()
    repo.item("on-main")
    repo.new_pair("app")                       # branched after on-main was committed
    repo.item("on-pair", touches="web/**", pair="app")
    self.assertEqual(repo.next("claude", pair="app")["item"], "on-pair")
    self.assertEqual(repo.next("claude")["item"], "on-main")
    _, status = repo.pair("status", cwd=repo.root / ".backlog-duo-pairs/app")
    self.assertNotIn("on-main", json.dumps(status))

def test_pair_resolves_from_its_item_worktree(self):
    repo = self.repo()
    repo.new_pair("app")
    repo.item("one", pair="app")
    answer = repo.next("claude", pair="app")
    repo.work(answer)
    code, out = repo.pair("submit", "one", "--agent", "claude", cwd=answer["worktree"])
    self.assertEqual(code, 0, out)

def test_default_item_named_like_a_pair_still_claims(self):
    repo = self.repo()
    repo.new_pair("app")
    repo.item("app")
    self.assertEqual(repo.next("claude")["branch"], "duo/app")

def test_pair_machine_check_waits_on_the_repo_wide_machine_lock(self):
    # Uses Machines' fake ssh setup: move machine_repo/reviewed into a mixin both classes use.
    repo = self.machine_repo()        # extra settings include machine_wait_minutes = 0
    repo.pair("setup-machine", "mac")
    home = repo.new_pair("app")       # copies the machine and the ios check
    repo.item("one", touches="other/**", pair="app")
    repo.do_item("claude", "other/a.txt", pair="app")
    repo.next("codex", pair="app")
    common = Path(repo.git("rev-parse", "--path-format=absolute", "--git-common-dir"))
    (common / "backlog-duo").mkdir(exist_ok=True)
    with open(common / "backlog-duo/machine-mac.lock", "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        code, out = repo.pair("merge", "one", "--agent", "codex", cwd=home)
    self.assertEqual(code, 3, out)
    self.assertIn("stayed busy", out["message"])
```

The last test needs `import fcntl` in the tests. Move `Machines.setUp`, `machine_repo` and the fake-ssh setup into a `MachineSetup` mixin that both `Machines` and `Pairs` use. `machine_repo` gains `wait_minutes=60`, written as `machine_wait_minutes`, and the test passes `wait_minutes=0`.

- [ ] **Step 2: Run to verify they fail**

Run: `python3 -m unittest tests.test_pair.Pairs -v`
Expected: the Task 2 tests fail. The pair reads `docs/backlog/` and the branch is `duo/one`. The machine-lock test gets past the lock, because the lock is still per pair.

- [ ] **Step 3: Implement.**
  - Replace every `BACKLOG_DIR` read with `ctx.backlog_dir`.
  - `create_worktree` uses `ctx.branch_prefix` and `ctx.root`.
  - `run_machine_check` uses `ctx.repo_lock_path(f"machine-{name}")`.
  - Make sure `read_backlog`'s `ls-tree` lists only `.md` directly in `ctx.backlog_dir`. That's today's behaviour, and it keeps the default run from seeing `docs/backlog/<p>/`.

- [ ] **Step 4: Run the full suite**

Run: `python3 -m unittest discover -s tests`
Expected: OK.

- [ ] **Step 5: Commit**

```bash
git add skills/pair-with/scripts/pair.py tests/test_pair.py
git commit -m "Scope a pair's backlog, branches, worktrees and state; keep machine locks repo-wide"
```

---

### Task 3: `land`

**Files:**
- Modify: `skills/pair-with/scripts/pair.py`:
  - `changed_files` (line 528)
  - `run_checks` (line 742)
  - `update_main`, `on_main_tip_or_behind` and `Ctx.main_worktree` (lines 846-872, 171)
  - new `cmd_land`, registered in `main`
- Test: `tests/test_pair.py`: new `class Landing(Base)`

**Interfaces:**
- Consumes: Task 1's `Ctx` attributes, `default_main`, `Ctx.repo_lock_path`, `LAND_DIR`; Task 2's test helpers with `pair=`.
- Produces:
  - `changed_files(ctx, branch, base=None, cwd=None) -> list[str]`: diff `f"{base or ctx.main}...{branch}"`, run from `cwd or ctx.root`.
  - `run_checks(ctx, slug, item, agent=None, base=None)`: calls `changed_files(ctx, item["branch"], base, cwd=item["worktree"])`. For items that's equivalent, because the branch is checked out in that worktree. It still persists passes into `st["items"][slug]` only when that slug exists. `item["checks"]` is mutated in place, as today, so `land` can save it.
  - `on_main_tip_or_behind(ctx, sha, branch=None)`
  - `Ctx.main_worktree(branch=None)`
  - `update_main(ctx, sha, branch=None) -> (code, message)`: every `ctx.main` becomes `branch or ctx.main`. Messages keep saying "main".
  - `cmd_land(ctx, args)` emits:
    - landed: `{"ok": true, "landed": sha, "snapshot": sha, "into": target, "in_flight": [slugs], "ran": [...], "skipped": [...]}`
    - nothing to land: `{"ok": true, "nothing_to_land": true}`
  - State key `landing = {"sha", "worktree", "started_at", "checks"}` in the pair's `state.json`.

- [ ] **Step 1: Write the failing tests** in `class Landing(Base)`. A helper `merged_pair(repo, p="app")` makes a pair, then builds and merges one item touching `server/a.txt` in it. It returns the home.

```python
def test_land_merges_snapshot_into_main_with_main_first(self):
    repo = self.repo()
    home = self.merged_pair(repo)
    old_main = repo.git("rev-parse", "main")
    code, out = repo.pair("land", cwd=home)
    self.assertEqual(code, 0, out)
    self.assertEqual(repo.git("rev-parse", "main"), out["landed"])
    self.assertEqual(repo.git("rev-parse", "main^1"), old_main)
    self.assertEqual(repo.git("rev-parse", "main^2"), repo.git("rev-parse", "pair/app"))
    self.assertEqual(out["ran"], ["server"])
    self.assertFalse((home / ".backlog-duo-land").exists())

def test_land_while_pair_has_work_in_progress(self):
    repo = self.repo()
    home = self.merged_pair(repo)
    repo.item("two", touches="web/**", pair="app")
    answer = repo.next("claude", pair="app")
    pair_tip = repo.git("rev-parse", "pair/app")
    code, out = repo.pair("land", cwd=answer["worktree"])
    self.assertEqual(code, 0, out)
    self.assertEqual(out["in_flight"], ["two"])
    self.assertEqual(repo.git("rev-parse", "pair/app"), pair_tip)
    self.assertEqual(repo.git("symbolic-ref", "HEAD", cwd=home), "refs/heads/pair/app")

def test_land_with_nothing_new_changes_nothing(self):
    repo = self.repo()
    home = self.merged_pair(repo)
    self.assertEqual(repo.pair("land", cwd=home)[0], 0)
    landed = repo.git("rev-parse", "main")
    code, out = repo.pair("land", cwd=home)
    self.assertEqual((code, out.get("nothing_to_land")), (0, True))
    self.assertEqual(repo.git("rev-parse", "main"), landed)

def test_land_conflict_stops_then_finishes_after_resolution(self):
    repo = self.repo()
    home = self.merged_pair(repo)
    (repo.root / "server/a.txt").write_text("main edit\n")
    repo.git("commit", "-qam", "main edit")
    code, out = repo.pair("land", cwd=home)
    self.assertEqual(code, 5, out)
    self.assertEqual(out["conflicts"], ["server/a.txt"])
    land = home / ".backlog-duo-land"
    (land / "server/a.txt").write_text("resolved\n")
    repo.git("commit", "-qam", "resolve", cwd=land)
    code, out = repo.pair("land", cwd=home)
    self.assertEqual(code, 0, out)
    self.assertEqual(repo.git("show", "main:server/a.txt"), "resolved")

def test_land_failed_check_then_fix_in_land_worktree(self):
    repo = self.repo()
    home = self.merged_pair(repo)
    (repo.root / "server/FAIL").write_text("x\n")      # BASE_SETTINGS check fails on this file
    repo.git("add", "."); repo.git("commit", "-qm", "break")
    code, out = repo.pair("land", cwd=home)
    self.assertEqual(code, 1, out)
    land = home / ".backlog-duo-land"
    repo.git("rm", "-q", "server/FAIL", cwd=land)
    repo.git("commit", "-qm", "fix", cwd=land)
    code, out = repo.pair("land", cwd=home)
    self.assertEqual(code, 0, out)
    self.assertFalse(repo.git("ls-tree", "main", "server/FAIL"))

def test_land_retries_after_main_moved(self):
    repo = self.repo()
    home = self.merged_pair(repo)
    (repo.root / "server/FAIL").write_text("x\n")
    repo.git("add", "."); repo.git("commit", "-qm", "break")
    self.assertEqual(repo.pair("land", cwd=home)[0], 1)       # leaves landing in place
    repo.git("rm", "-q", "server/FAIL"); repo.git("commit", "-qm", "main fixed itself")
    code, out = repo.pair("land", cwd=home)                   # merges the new main, retests
    self.assertEqual(code, 0, out)
    self.assertEqual(repo.git("show", "main:server/a.txt"), "changed")
    self.assertEqual(repo.git("ls-tree", "main", "server/FAIL"), "")

def test_land_needs_a_pair(self):
    repo = self.repo()
    self.assertEqual(repo.pair("land")[0], 2)
```

`test_land_failed_check_then_fix_in_land_worktree` relies on the default check `test ! -e server/FAIL` and on the check selecting `server/**`. It works because the diff `main...HEAD` includes the pair's `server/a.txt`.

- [ ] **Step 2: Run to verify they fail**

Run: `python3 -m unittest tests.test_pair.Landing -v`
Expected: FAIL. `land` is an invalid choice.

- [ ] **Step 3: Implement the refactors** (`changed_files`, `run_checks`, `on_main_tip_or_behind`, `main_worktree`, `update_main` with the optional `base`/`branch`). Then run `python3 -m unittest discover -s tests`. Expected: the existing tests pass, and `Landing` still fails.

- [ ] **Step 4: Implement `cmd_land(ctx, args)`.**

`target = default_main(ctx.repo_root)` and `land = ctx.root / LAND_DIR`. The whole command runs under `file_lock(ctx.lock_path("land"), timeout=wait_limit(ctx), inherit=True)`.

1. If `ctx.pair` is `None`, refuse with exit 2: "land needs a pair".
2. Read `landing` from state. If there's none:
   - `snapshot = rev-parse refs/heads/pair/<p>`.
   - If `snapshot` is already an ancestor of `target`, emit `nothing_to_land`.
   - Otherwise run `git worktree add --quiet --detach <land> <target>` from `repo_root` and save `landing = {sha: snapshot, worktree: str(land), started_at, checks: {}}`.
   - If `landing` exists but `land` is missing (removed by hand), re-create it from `target` and keep `sha`.
3. In `land`:
   - If `git rev-parse -q --verify MERGE_HEAD` succeeds, there's a merge in progress. With unmerged paths (`diff --name-only --diff-filter=U`), exit 5 with `conflicts`. Without them, exit 5 with the message "commit the merge in <land>, then run land again".
   - `require_clean(land)`.
4. For `ref` in `(landing.sha, target)`: unless `ref` is already an ancestor of `HEAD`, run `git merge --no-ff --no-edit -m "Land pair <p>" <ref>` in `land`. Write the message as "Merge <target> into landing of pair <p>" for the `target` ref. On failure, exit 5 with `conflicts` and leave the merge in progress.
   - On the first run, `HEAD` is `target`, so only the snapshot merges, with `target` as the first parent.
   - On a re-run after `main` moved, the new `target` merges in on top.
5. Run `code, report = run_checks(ctx, "land", item, base=target)` with `item = {"worktree": str(land), "branch": "HEAD", "checks": landing["checks"]}`. `HEAD` resolves in `land` because `run_checks` runs `changed_files` from the item's worktree.
   - Save `item["checks"]` back into `landing["checks"]` whatever the outcome.
   - Exit with `code` and `report` if it's non-zero.
6. Under `file_lock(ctx.repo_lock_path("merge"), timeout=wait_limit(ctx), inherit=True)`, run `code, message = update_main(ctx, report["sha"], branch=target)`. If `code` is non-zero, emit `{ok: false, message}` with that code and keep `landing`.
7. `git worktree remove <land>` from `repo_root`. Clear `landing`. Run `log_event(ctx, "land", sha=…, snapshot=…, into=target)`. Emit the landed JSON, with `in_flight` set to the sorted slugs whose status is in `ACTIVE`.

Add exit 5 for `land` to the module docstring line for exit 5: "rebase or land conflict, or main moved".

- [ ] **Step 5: Run the full suite**

Run: `python3 -m unittest discover -s tests`
Expected: OK.

- [ ] **Step 6: Commit**

```bash
git add skills/pair-with/scripts/pair.py tests/test_pair.py
git commit -m "Add land: merge a pair's snapshot into main in a throwaway worktree"
```

---

### Task 4: Skill and README

**Files:**
- Modify: `skills/pair-with/SKILL.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: the commands `new-pair <p> [--from B]`, `--pair <p>` and `land`, and the paths from Global Constraints.

- [ ] **Step 1: Edit `SKILL.md`**, keeping its style (short, imperative):
  - **Description line**: add "pair on app" / "start a second pair" / "land the app pair".
  - **New `## Pairs` section after `## Starting a run`:**
    - When the user names a pair (`pair with codex on app`), `cd` to `.backlog-duo-pairs/<p>/`. If it's missing, run `pair.py new-pair <p>` and do First-time setup against the `settings` path it prints, with the user's approval. Settings are edited in place, never committed.
    - Items and briefs go under `docs/backlog/<p>/` and are committed on `pair/<p>` in the home. Wherever this skill says the main branch, read `pair/<p>`.
    - Pass `--pair <p>` to every `pair.py` call.
    - `hc` names are `pair-<p>-<name>`; the label is `pair.run=<p>`; `--cwd` is the home.
    - `land` is for when the user asks: what it does, its exit codes 0/1/5/7 and what to do for each. Fixes and conflict resolutions are committed in `.backlog-duo-land/` with the user present. After a landing, the pair still doesn't have `main`.
  - **Starting a run, step 5**: define `<address of name>` with `--label pair.run=<run>`, where `<run>` is the pair or `default`. Add `--label pair.run=<run>` to `hc label` and `hc run`, and use `--name pair-<name>` or `pair-<p>-<name>`. The joining prompt names the pair when there is one: "You are joining pair '<p>' as agent '<name>'."
  - **Supervising a run**: the same label and name changes. The log goes in the pair's state dir, `<git common dir>/backlog-duo/pairs/<p>/supervisor.log`, for a pair.
  - **Re-prioritizing, step 5**: the same `hc send` addressing.
  - **Turning an issue into items, steps 3, 4 and 6**, and **Running toward a goal**: the paths take `<p>/` in a pair, including `plan-batch` `touches: docs/backlog/<p>/**`.
  - **Off limits**: add "In a pair, another pair's home, branch, state or agents" and "Running `land`, or committing in `.backlog-duo-land/`, unless the user asked to land."
  - **Red flags**: add two rows:
    - "The pair's backlog is empty, I'll land it" → "Only the user decides when a pair lands."
    - "The other pair's agent looks stuck, I'll nudge it" → "Never touch another pair. Report it."
- [ ] **Step 2: Edit `README.md`**: add one paragraph on pairs, covering `pair with codex on app`, separate branches, and `land` on request.
- [ ] **Step 3: Verify**

Run: `grep -n "pair.run\|new-pair\|land\b\|\.backlog-duo-pairs" skills/pair-with/SKILL.md README.md`
Expected: hits in Pairs, Starting a run, Supervising a run, Re-prioritizing, Off limits, Red flags and README.

Run: `python3 -m unittest discover -s tests`
Expected: OK.

- [ ] **Step 4: Commit**

```bash
git add skills/pair-with/SKILL.md README.md
git commit -m "Document separate pairs in the skill and README"
```
