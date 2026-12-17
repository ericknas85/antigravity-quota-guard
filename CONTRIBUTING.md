# Contributing to Antigravity Quota Guard

Thank you for helping improve **Antigravity Quota Guard**.

## Principles

1. **Official CLI Only**: All usage metrics must come from the official `agy usage --json` CLI. Pull requests that read private OAuth files or probe undocumented local endpoints will not be accepted.
2. **Zero External Dependencies**: Keep `check_quota.py` and `quota_dashboard.py` strictly on the Python 3.8+ standard library so anyone can run them immediately without virtualenvs or `pip install`.
3. **Cross-Platform**: Test changes so they work cleanly on Windows PowerShell, macOS, and Linux.
4. **Validated Skill Spec**: Any update to `skills/antigravity-quota-guard/SKILL.md` must keep valid YAML frontmatter (`name`, `description`) and pass CI checks.

## Local Verification

Before opening a pull request, run:

```bash
python -m py_compile skills/antigravity-quota-guard/scripts/check_quota.py
python -m py_compile skills/antigravity-quota-guard/scripts/quota_dashboard.py
python skills/antigravity-quota-guard/scripts/check_quota.py --json
```

## Pull Request Flow

1. Fork the repository and create a feature branch.
2. Keep commits focused and descriptive.
3. Update both `README.md` and `README.pt-BR.md` when adding user-facing flags or features.
4. Open a pull request describing the problem solved and how you tested it.
