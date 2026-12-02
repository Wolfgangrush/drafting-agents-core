# Claude Native Adapter

v0.1 ships with Claude Code native execution only. Skills in this repo (`agents/*/SKILL.md`) include Claude Code YAML frontmatter (`name` and `description`) and `{{JURISDICTION_*}}` placeholders.

Because Claude Code does not expand `{{JURISDICTION_*}}` placeholders automatically, a firm's `./setup.sh` runs `python -m jurisdiction_loader <country> .claude/skills` (calling `install_skills()`) to write resolved `.claude/skills/<agent>/SKILL.md` files before running `claude`.

When v0.3+ adds multi-LLM support, this folder will contain the Claude adapter implementation that translates SKILL.md bodies into Claude API calls. For v0.1, no code is needed here.
