# Integrating drafting-agents-core into a new firm

3-step quickstart for any future firm builder.

## Step 1 — Clone as sibling

```bash
cd ~/Desktop/AIO/
git clone https://github.com/Wolfgangrush/drafting-agents-core
```

Your firm and drafting-agents-core should be siblings:
```
~/Desktop/AIO/
├── ai-law-firm/
│   └── your-country/
└── drafting-agents-core/
```

## Step 2 — Run setup

```bash
cd ~/Desktop/AIO/ai-law-firm/your-country/
./setup.sh
```

This auto-creates `~/.ailawfirm_<country>/config.toml` from [config.toml.template](config.toml.template), installs `drafting-agents-core`, and generates resolved skills in `.claude/skills/` via `python -m jurisdiction_loader <country> .claude/skills`.

## Step 3 — Configure your jurisdiction

Edit `~/.ailawfirm_<country>/config.toml` (see `config.toml.template` for all supported fields):

```toml
[jurisdiction]
country = "YourCountry"
regulator = "Your Regulator"
citation_format = "Your citation format"
citation_rule = "Your applicable citation-accuracy conduct rule"
court_hierarchy = "../your-country/_court_hierarchy.json"
bar_rules = "../your-country/_bar_rules.json"
timezone = "Your/Timezone"
ai_caselaw = "../your-country/_ai_caselaw.md"
risk_rubric = "../your-country/_risk_rubric.yaml"
transparency_rule = "Your applicable AI disclosure rule"
direct_access_rules = "Your direct-access / public-access scheme label"
direct_access_rules_path = "../your-country/_direct_access_rules.md"

[paths]
statute_corpus = "../your-country/_statute_corpus/"
drafting_corpus = "../your-country/_drafting_data/"
audit_log_dir = "~/.ailawfirm_yourcountry/audit_logs/"
matter_root = "~/.ailawfirm_yourcountry/matters/"

[audit]
retention_days = 90

[llm]
provider = "claude"
```

Re-run the jurisdiction loader after editing `config.toml` to materialize `.claude/skills/<agent>/SKILL.md` with all `{{JURISDICTION_*}}` placeholders resolved:

```bash
python3 -m jurisdiction_loader yourcountry .claude/skills
```

## That's it

Your firm now has all 11 canonical agents, resolved for your jurisdiction. Start Claude Code from your firm directory:

```bash
cd ~/Desktop/AIO/ai-law-firm/your-country/
claude
```
