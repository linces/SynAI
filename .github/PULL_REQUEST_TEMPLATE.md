## Summary

Briefly describe what changed and why.

## Checklist

- [ ] Unit tests run 100% offline (no live API keys or paid network calls).
- [ ] `python scripts/check_quality.py` passes with 0 findings.
- [ ] No `.env`, secrets, tokens, or local `.db` files included.
- [ ] Any new external effect, temp file write, or subprocess call (`shell=False` only) is documented accurately in `README.md`, `docs/AGENT_MANUAL.md`, and `SECURITY.md`.
- [ ] Commit messages are concise and factual.
