# Publishing SynAI to PyPI & the Official MCP Registry

SynAI ships ready for zero-secret **OIDC publishing** via [`.github/workflows/publish-pypi.yml`](../.github/workflows/publish-pypi.yml) and [`server.json`](../server.json).

## One-time setup (human step, ~2 minutes)

1. Create a PyPI account at https://pypi.org (if not already registered).
2. Add a **Pending Trusted Publisher** at https://pypi.org/manage/account/publishing/ with:
   - **PyPI Project Name:** `synai` (verified available as of 2027-01-02)
   - **Owner:** `linces`
   - **Repository name:** `SynAI`
   - **Workflow name:** `publish-pypi.yml`
   - **Environment name:** `pypi`
3. In GitHub (`linces/SynAI` -> `Settings -> Environments`), create the environment named `pypi` (optionally restrict it to `main` and `v*` tags).

## Publish a release

1. Ensure `pyproject.toml`, `server.json`, `synai/__init__.py`, `synai/weaver.py`, and `synai/mcp_server.py` share the same version.
2. Confirm `README.md` contains `<!-- mcp-name: io.github.linces/synai -->` (required by the official MCP Registry for PyPI ownership verification).
3. Run **Actions -> Publish to PyPI & MCP Registry -> Run workflow**.
4. Once live, users can install and launch with:

```bash
pip install synai
pip install "synai[providers]"
uvx --from synai synai-mcp
```

## Verify after publishing

- PyPI page: https://pypi.org/project/synai/
- MCP Registry API check: `https://registry.modelcontextprotocol.io/v0/servers?search=io.github.linces/synai`

Once the first publish succeeds, you may add `push: { tags: ["v*"] }` to `.github/workflows/publish-pypi.yml` for automatic releases on new tags.
