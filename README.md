# pair-with

A skill that has two coding agents work one repo's backlog in parallel. Each builds items and each reviews what the other built. The reviewer fixes what it finds and merges, so nothing gets handed back. Vague GitHub issues are settled with you and split into backlog items first.

Start it from a Claude or Codex session in a herdr-core terminal by naming the other agent, with a model and effort if you want them: `pair with codex astra high`.

To run separate pairs side by side, such as one on the app and one on the backend, name the pair: `pair with codex on app`. Each pair works on its own branch `pair/<name>` in its own worktree, with its own settings and backlog, and its work reaches main only when you ask to land it.

To change what runs next, ask to pause and re-prioritize: the run finishes its current batch, you pick P0 and P1, and anything they depend on moves up with them. Add `supervised` to start a third agent that keeps an unattended run moving and logs what happens. `pair.py report` shows who built and reviewed what, and where the time went.

- Skill: `skills/pair-with/SKILL.md`
- Coordination helper: `skills/pair-with/scripts/pair.py`
- Settings example: `skills/pair-with/references/settings-example.toml`
- Design: `docs/superpowers/specs/2026-11-02-backlog-duo-design.md`

## supervise-pairs

A second skill, for the session above several pairs: it keeps their sessions moving, answers what is routine and brings you the rest one question at a time, closes each pair once its work is verified in git, and hands out the next work from the plan. Start it by asking a Claude session to watch or unblock the pairs. Where `supervised` above keeps one pair's run moving, this one runs several pairs and single agents, on this machine and others.

- Skill: `skills/supervise-pairs/SKILL.md`
- The messages it sends (starting a pair, cleanup, a piece for an agent on another machine): `skills/supervise-pairs/prompts.md`
- Read-only helper (`status`, `wait`, `closable`): `skills/supervise-pairs/scripts/sessions.py`

## Install

```bash
ln -s ~/projects/pair-with/skills/pair-with ~/.claude/skills/pair-with
ln -s ~/projects/pair-with/skills/pair-with ~/.codex/skills/pair-with
ln -s ~/projects/pair-with/skills/supervise-pairs ~/.claude/skills/supervise-pairs
```

## Test

```bash
python3 -m unittest discover -s tests
```
