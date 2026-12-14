#!/usr/bin/env python3
"""What a supervising session asks about the sessions it runs.

  sessions.py status [--into REF] [NAME|ADDRESS ...]
      One line per session whose working directory is in this repository
      (and each one named), then one block per pair that has a home here:
      its items and what waits. With --into, also whether the pair's branch
      is in REF (for example origin/main).

  sessions.py wait NAME|ADDRESS ... [--every S] [--timeout S]
      Returns when one of them has stopped working (two polls in a row), and
      prints which one and the end of its screen. Run it in the background:
      it is the wake-up, in place of a timer. Ends with 3 at the timeout.

  sessions.py closable PAIR --into REF
      Read-only checks before a pair is closed (it fetches, nothing else):
      is pair/PAIR in REF, is the pair home clean, what worktrees and
      terminals it still has. Ends with 0 only when all of it is closable.

It changes nothing: closing and removing are done by hand, after reading
what it says.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HC = os.environ.get("HC", "herdr-core")
HERE = os.path.dirname(os.path.realpath(__file__))
PAIR_PY = [
    os.path.join(HERE, "..", "..", "pair-with", "scripts", "pair.py"),
    os.path.expanduser("~/.claude/skills/pair-with/scripts/pair.py"),
]


def run(args, cwd=None):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def git(*args, cwd=None):
    return run(["git", *args], cwd=cwd)


def repo_root():
    """The main checkout, also when called from one of its worktrees."""
    code, out, err = git("rev-parse", "--path-format=absolute", "--git-common-dir")
    if code:
        sys.exit(f"not in a git repository: {err}")
    return os.path.dirname(out)


def terminals():
    code, out, err = run([HC, "ls", "--all", "--json"])
    if code:
        sys.exit(f"{HC} ls failed: {err}")
    data = json.loads(out)
    return data["terminals"] if isinstance(data, dict) else data


def state_of(t):
    """working, idle, done, blocked; or the terminal's own state when it has no agent status."""
    return t.get("status") or t.get("state") or "?"


def chosen(all_terminals, names):
    picked = [t for t in all_terminals if t.get("name") in names or t.get("address") in names]
    missing = set(names) - {t.get("name") for t in picked} - {t.get("address") for t in picked}
    return picked, sorted(missing)


def line(t):
    return f"{t.get('address', '?'):<22} {t.get('name', '-'):<24} {t.get('agent', '-'):<12} {state_of(t)}"


def pairs(root):
    """The pairs that have a home: a worktree on the branch pair/<name>."""
    _, out, _ = git("worktree", "list", "--porcelain", cwd=root)
    found, path = {}, None
    for row in out.splitlines():
        if row.startswith("worktree "):
            path = row[9:]
        elif row.startswith("branch refs/heads/pair/"):
            found[row[len("branch refs/heads/pair/"):]] = path
    return found


def pair_status(root, pair):
    script = next((p for p in PAIR_PY if os.path.exists(p)), None)
    if not script:
        return None
    code, out, _ = run([sys.executable, script, "--pair", pair, "status"], cwd=root)
    try:
        return json.loads(out) if code == 0 else None
    except ValueError:
        return None


def merged_into(root, branch, ref):
    """(is an ancestor, commits of branch not in ref)"""
    code, _, _ = git("merge-base", "--is-ancestor", branch, ref, cwd=root)
    _, ahead, _ = git("rev-list", "--count", f"{ref}..{branch}", cwd=root)
    return code == 0, ahead or "?"


def status(args):
    root = repo_root()
    everything = terminals()
    named, missing = chosen(everything, args.names)
    here = [t for t in everything if str(t.get("cwd", "")).startswith(root) and t not in named]
    for t in here + named:
        print(line(t))
    for name in missing:
        print(f"{name:<22} no such terminal")
    for pair, home in sorted(pairs(root).items()):
        s = pair_status(root, pair)
        print(f"\npair {pair}  ({home})")
        if s is None:
            print("  pair.py gave no status")
        else:
            for item, v in s.get("active", {}).items():
                print(f"  active  {item}: {v.get('status')} (author {v.get('author')}, reviewer {v.get('reviewer')})")
            print(f"  open {len(s.get('open', []))}, merged {len(s.get('merged', []))}")
            for key in ("needs_you", "attention", "held"):
                for item, why in (s.get(key) or {}).items():
                    print(f"  {key}  {item}: {str(why)[:200]}")
            if s.get("paused"):
                print(f"  paused: {s['paused']}")
        if args.into:
            ok, ahead = merged_into(root, f"pair/{pair}", args.into)
            print(f"  pair/{pair} in {args.into}: {'yes' if ok else f'no, {ahead} commits are not'}")


def wait(args):
    quiet = {n: 0 for n in args.names}
    deadline = time.time() + args.timeout
    while time.time() < deadline:
        picked, missing = chosen(terminals(), args.names)
        for name in missing:
            print(f"{name}: no such terminal (closed?)")
            return 0
        for t in picked:
            key = t.get("name") if t.get("name") in quiet else t.get("address")
            quiet[key] = 0 if state_of(t) == "working" else quiet[key] + 1
            if quiet[key] >= 2:
                print(f"{key} ({t.get('address')}) is {state_of(t)} at {time.strftime('%H:%M')}; the end of its screen:")
                _, screen, _ = run([HC, "read", t.get("address")])
                rows = [r for r in screen.splitlines() if r.strip()]
                print("\n".join(r[:300] for r in rows[-args.lines:]))
                return 0
        time.sleep(args.every)
    print(f"all still working after {args.timeout} s")
    return 3


def closable(args):
    root = repo_root()
    pair, ok = args.pair, True
    code, _, err = git("fetch", "--quiet", "origin", cwd=root)
    if code:
        print(f"NO  fetch failed: {err}")
        ok = False
    merged, ahead = merged_into(root, f"pair/{pair}", args.into)
    print(f"{'ok ' if merged else 'NO '} pair/{pair} in {args.into}" + ("" if merged else f": {ahead} commits are not"))
    ok &= merged
    home = pairs(root).get(pair)
    if not home:
        print(f"ok  no pair home for {pair} (already removed)")
    else:
        _, dirty, _ = git("status", "--porcelain", cwd=home)
        print(f"{'NO ' if dirty else 'ok '} pair home {home}" + (f" has uncommitted work:\n{dirty[:600]}" if dirty else " is clean"))
        ok &= not dirty
    _, out, _ = git("worktree", "list", "--porcelain", cwd=root)
    left = [r[9:] for r in out.splitlines() if r.startswith("worktree ") and home and r[9:].startswith(home + os.sep)]
    for path in left:
        print(f"NO  a worktree of the pair is still there: {path}")
    ok &= not left
    for t in terminals():
        if t.get("name") in (f"{pair}-claude", f"pair-{pair}-codex"):
            print(f"    terminal {line(t)}")
    print("CLOSABLE" if ok else "NOT CLOSABLE: keep it and say what is left")
    return 0 if ok else 1


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("status")
    s.add_argument("--into")
    s.add_argument("names", nargs="*")
    s.set_defaults(run=status)
    w = sub.add_parser("wait")
    w.add_argument("names", nargs="+")
    w.add_argument("--every", type=int, default=30)
    w.add_argument("--timeout", type=int, default=3300)
    w.add_argument("--lines", type=int, default=40)
    w.set_defaults(run=wait)
    c = sub.add_parser("closable")
    c.add_argument("pair")
    c.add_argument("--into", required=True)
    c.set_defaults(run=closable)
    args = p.parse_args()
    sys.exit(args.run(args) or 0)


if __name__ == "__main__":
    main()
