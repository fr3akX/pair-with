---
name: supervise-pairs
description: Use when the user asks to watch, supervise, unblock or coordinate several agent sessions or pairs that work for them in herdr-core (hc) terminals, such as "unblock the sessions", "watch the pairs", "clean up and close the finished ones", "hand out the next work", "run the plan with pairs", or when this session is the coordinating ("brain") session that other agents' tabs report to.
---

# Supervise pairs

You run other agents' sessions for the owner: keep them moving, close what has finished, start what can start. You build nothing yourself. One pair is the `pair-with` skill's business; this is the session above several.

Two things hold the whole time:

- **A session's report is a claim.** Git, `pair.py` and its screen are the facts. Check before you act on a report and before you repeat it to the owner.
- **What is reserved for the owner stays theirs**, however long a session has waited and however sure you are of the answer.

`scripts/sessions.py` (next to this file) answers the questions you ask every round. Run it as `python3 <this skill's directory>/scripts/sessions.py <command>` from inside the repository. It changes nothing. Without it, the same facts come from `hc ls --all --json`, `pair.py --pair <p> status` and `git merge-base --is-ancestor`.

## Before the first round

Settle five things from the owner's request and the project's instructions (CLAUDE.md, AGENTS.md). Ask only for what neither gives, then say all five back in one message:

1. **The branch work merges into**, and whether you may push it.
2. **What is reserved for the owner.** If they gave no list: anything that merges into the release branch, deploys, uploads or publishes a build, deletes work, touches production data, or changes a decision they already made.
3. **Where the work comes from**: the plan, the issues, the order and what each step needs.
4. **Limits**: how many pairs at once, which model and effort for each agent.
5. **Sessions that are the owner's own** (a long-lived agent on another machine, a keeper of a server): you may send them work, you never clean them up or close them.

What cannot be asked because the owner is away takes the cautious reading until they are back: one pair at a time, and the models of the sessions already open.

Touch only the sessions this run started or was given. The machine has other terminals; they are not yours: a session you did not start and were not given is left alone, whatever its screen says, and mentioned to the owner if it asks for something.

## The round

`sessions.py status --into origin/<branch>` lists the run's sessions and each pair's items; the last column is what the table below goes by. Read a screen (`hc read <t>`) only for a session that is not `working`.

| It shows | It usually means | Do |
|---|---|---|
| `working` | it works | nothing |
| `blocked` | a question or an approval prompt | read it; answer if routine, otherwise it is the owner's (below) |
| `done` or `idle`, items still open, none active | its brief waits for your approval; less often it stopped early, or its merge waits on a lock | read the screen; approve the brief once it matches the plan and stays out of what other sessions hold, or say in one line what is open and ask what blocks it |
| `done`, and it says merged and pushed | a claim | check it, then close it (below) |
| `finished` (no agent runs in the tab) | the program ended | read why before anything else |

Read the screen before and after each key you send. A grey line in a Claude pane's input box is the app's suggestion, not a question and not somebody's draft.

**Waiting.** Start `sessions.py wait <names…>` as a background command and end your turn: it returns when one of them stops working, with the end of its screen. The names are the Claude session of each pair (it reports for its pair) and every single agent, one on another machine by its address (`<machine>/<t>`). Do not use `hc wait` for this (it returns on any message the session gets) and do not poll on a timer. A session on another machine cannot message you: its report stays on its screen, so it is in the list you wait on.

Say nothing to the owner on a round where nothing needed them. When something closed or started, a few lines: what it built and left open, what was started and why, what cannot start and what it waits for.

## Answering for the owner

Routine, answer it: approving a brief, a choice the plan or the design already settles, an agent's approval prompt for its own merge into the working branch, pushing that branch.

Reserved, or not settled by anything written: the owner's.

- Ask **one question at a time**, as a question dialog, your recommendation first, with what each choice costs. Three things waiting are three dialogs in a row, the one that blocks most first, not one message.
- Write the answer on its issue as `Decision (owner, <date>): …` and pass it to the session in the same round. A question that has no issue gets one first.
- Keep the session busy meanwhile with whatever does not depend on the answer. When nothing is left, it merges and pushes the rest and stops; the open item stays on its issue.
- While the owner is away the question waits on its issue (labelled as a decision for them), and is asked when they are back.
- If the permission check refuses an answer you were about to send, do not work around it: it is the owner's.

**The owner's word for a reserved action covers that one action, on what they saw**: note the commit the branch was at when they said it, and carry out the action on that commit yourself, in a worktree of your own (a merge they asked for includes its push). An action only another agent can do, such as an upload from another machine, is passed to that agent with the owner's word and the commit it covers. First search the issues and the results documents for conditions recorded against it ("before the merge into main", "must be resolved before", "only after"):

- a condition found: do not act. Tell the owner what you found and ask; if they are away, it waits for them;
- nothing found: act, and say in your report that you looked and what you searched for.

## Closing a finished session

1. `sessions.py closable <pair> --into origin/<branch>`. It fetches and checks that `pair/<pair>` is in the branch and the pair home is clean. Not closable: keep it, say what is left.
2. Send the session the cleanup message from [prompts.md](prompts.md). It cleans up after itself, because only it knows what it started; it ends with `CLEANUP DONE` and what it removed and kept.
3. Read that report. Then close its tab with `hc kill <t>` and `hc rm <t>`, and the Codex pane if the session left it open.
4. Remove the pair home with `git worktree remove <home>`, never `--force`.
5. **Keep the branch `pair/<pair>` and the run's records.** The session removes its own item branches once they are merged; the pair's branch is the record of the run, and deleting it is the owner's.
6. What the session noticed and did not file, file as an issue.

Anything uncommitted or unmerged is kept and reported, never removed.

## Handing out the next work

After a session closes, read the plan and the issues again and decide what can start:

- a step only when everything it needs is merged into the branch;
- **no two sessions in the same modules or files at once.** A step that overlaps an open session waits for it; do not split the step or plan a rebase to squeeze it in;
- nothing that needs a decision of the owner's first;
- within the limits of the run.

Start a session with a prompt built from the template in [prompts.md](prompts.md); every slot in it is there because a session without it went wrong. Read its screen once to see that it took the prompt, and expect its brief to wait for your approval a few minutes later.

Work for an agent on another machine is sent only when that agent is idle and what the piece needs is merged, one piece at a time, with the same template's rules.

## Traps this has met

| What you see | What to do |
|---|---|
| A Codex pane stopped by its service's content filter | The pair's Claude saves that pane's uncommitted work and asks it once, plainly, to go on; nobody rewords anything to get past the filter. If it refuses again it will refuse everything: the pair's Claude closes it and starts a **fresh** Codex session, which reviews what waited. Only if that one is refused too is there a question, and it is the owner's: another agent reviewing or merging under Codex's reviewer slot needs their word, per item. |
| Two pairs run the whole test suite at once, and one reports failures outside its change | Load, most likely. One check at a time: tell one pair to hold its merge check until you say the other's has ended. The failing tests are run again alone before they count. Passing alone: filed as failing under load, and the merge goes on. Failing alone: run them on the branch without the change. Failing there too, they are filed, they are not this change's, and the merge goes on; failing only with the change, the pair fixes them before it merges. |
| Codex asks approval for each `pair.py merge` | Its sandbox cannot write the pair home's git metadata. Approve; it is routine. |
| A merge waits for a long time with no child process | A leftover process of an earlier attempt holds the pair's `merge.lock`. Find who has the file open; stop only that leftover. |
| A session's brief sat unapproved while you saw `done` | See the round's table: `done` with nothing merged is not finished. |
