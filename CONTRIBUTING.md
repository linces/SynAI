# Contributing to SynAI

**English** | Português (BR) below

Thank you for contributing. SynAI is licensed under the standard **MIT License** (`LICENSE`).

## Ground Rules

1. **Keep tests 100% offline:** unit tests must run without live API keys or paid network calls.
2. **No secrets or private data:** never commit `.env`, API keys, tokens, or local `.db` files.
3. **Clean-room interoperability:** integrations with external projects (e.g., Blood, OpenCode) must exchange open formats (`JSON`, `SKILL.md`, CLI args with `shell=False`) without copying incompatible code.
4. **No automated attribution noise:** please omit auto-generated commit trailers (`Co-Authored-By:` bots) and keep commit messages concise and factual.
5. **Run checks before opening a PR:**
   ```bash
   pytest -q tests/test_gateway_v4_drivers.py
   pytest -q tests/test_v17_consolidation_and_bridge.py
   pytest -q tests/test_mcp_and_cli.py
   pytest -q tests/test_blood_contracts_v18.py
   pytest -q tests/test_synai_pipeline_cli.py
   pytest -q tests/test_audit_fixes_v191.py
   pytest -q tests/test_effects_v110.py
   python scripts/check_quality.py
   synai check examples/demo.synai
   synai check examples/sovereign_pipeline.synai
   ```

---

## Como Contribuir (Português BR)

O SynAI usa licença **MIT padrão** ([LICENSE](LICENSE)).

1. **Testes 100% offline:** sem chaves reais ou chamadas pagas.
2. **Zero segredos:** nunca commite `.env`, tokens ou bancos `.db`.
3. **Interoperabilidade clean-room:** integre projetos externos via formatos abertos (`JSON`, `SKILL.md`, CLI com `shell=False`).
4. **Commits limpos:** mensagens curtas e objetivas, sem trailers automáticos de autoria.
5. **Valide antes do PR** rodando os testes e `synai check` nos exemplos.
