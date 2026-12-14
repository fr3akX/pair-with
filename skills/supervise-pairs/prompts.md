# Messages a supervising session sends

Fill every slot. Write the message to a file and send the file's text, so a
long prompt is not mangled by the shell.

## Starting a pair

Start it with `hc run --bg --no-parent --keep --name <pair>-claude --cwd <repo> … -- <shell> claude --model <model> --effort <effort> "$(cat <file>)"`,
in a tab of its own.

```
Start a pair, named "<pair>", in this repository: pair with codex <model> <effort> on <pair>.
Its batch: <the step or the issues, one line each; what "done" is for each>.

Read first: <the plan, the issues, the results of the steps it builds on, the code it changes>.

- Start from <branch> and merge into it; push it at the end. <What is not merged into, e.g. the release branch.>
- Tests first, a commit per item. <Whether a commit may say "Fixes #N", and what to tick or comment on the issue.>
- Held by other sessions, do not change: <modules or files, and who holds them; "none">.
- Never touch: <production data, the owner's running programs, shared checkouts, by name>.
- Not yours to do: <the reserved list of this run>. A decision that is the owner's is asked, not made.
- Tests that fail under load: run the failing test again alone before it counts; file a new one that fails only under load.
- What is found and not done is filed as an issue <where, with which labels>.
- If Codex is stopped by its service's content filter: save its uncommitted work, ask it once plainly, never
  reword to get past the filter, and tell me; no item is merged under another agent's reviewer slot
  unless I pass on the owner's word for that item.
- When all of it is merged and pushed, tell me in a few lines: hc send <my terminal> "<text>" then hc keys <my terminal> enter.
```

## Cleanup, to a session whose work is verified

```
From the supervising session: your work is verified on origin (pair/<pair> is in <branch>, <sha>). Now clean up, then stop:
1. Stop only your own background shells, tasks and subagents, and any server or test process your tests left running.
2. Remove the worktrees, branches and build directories you created (item worktrees, review or merge worktrees,
   build outputs), each only after checking it is clean and merged into <branch>. Keep and name whatever is not.
   Leave <shared checkouts, by name> as they are.
3. Close your Codex pane if it is still there (hc kill, then hc rm). Leave the pair home and the branch
   pair/<pair> in place; I remove the home.
4. Remove your scratch files.
No push, nothing into <release branch>. If pair/<pair> holds a commit that is not on <branch>, say so plainly.
End with what was removed and what was kept, and the line CLEANUP DONE.
```

## A piece for an agent on another machine

```
From the supervising session (<machine>). <What of its last piece is verified here.>
NEXT PIECE: <the piece, its plan, its issue>. It builds on <what is merged, the sha>; read <where the hand-off is written>.
<The piece, as a short list of what to build and what to try.>
Held here, do not change: <modules and who holds them>. What is missing on this side, say on the issue and tell me.
Rules as before: <branch to merge into and push; the reserved list; what goes into no commit or issue>.
A decision that is the owner's is asked, not made.
```

That agent may be unable to message back: read its screen for its report.
