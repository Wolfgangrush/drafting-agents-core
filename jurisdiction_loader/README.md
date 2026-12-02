# Jurisdiction Loader

Helper that each firm calls to load its corpus paths and jurisdiction config into agents.

## How it works

1. The firm's `config.toml` at `~/.ailawfirm_<country>/config.toml` defines jurisdiction-specific values
2. `loader.py` reads that config and resolves `{{JURISDICTION_*}}` placeholders in agent SKILL.md templates (raising `ValueError` by default if any required placeholder is missing)
3. Each firm gets the same canonical agents, with their jurisdiction's values materialized into `.claude/skills/` before running Claude Code

## Usage

```python
from jurisdiction_loader import install_skills, load_config, resolve_placeholders

config = load_config("uk")
with open("agents/citation_clerk/SKILL.md") as f:
    body = f.read()
resolved = resolve_placeholders(body, config)

# Or generate all resolved .claude/skills/<agent>/SKILL.md files:
install_skills("uk", ".claude/skills")
```

Or via CLI:

```bash
python -m jurisdiction_loader uk .claude/skills
```

## Config schema

See [examples/integrating-into-a-firm/config.toml.template](../examples/integrating-into-a-firm/config.toml.template) for the full `config.toml.template`.
