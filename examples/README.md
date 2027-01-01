# SynAI Examples (`v1.10.0`)

**English** | Português (BR) below

## Available Examples

| File | What it shows | Keys required? |
| :--- | :--- | :--- |
| `blood_opencode_interop.py` | End-to-end offline demo: `SquadRegistry`, `synai-agent-manifest/v1`, `validate_manifest_effects`, `.blood` contract stub, mocked `check_and_repair_loop`, `opencode.jsonc`, `SKILL.md`, and graceful `run_blood_check`. | No |
| `demo.synai` | Multi-provider code-review pipeline using semantic profiles (`best-reasoner`, `best-coder`, `best-fast`) and a local `TOOL` agent (`needs: ["fs"]` only, no `"llm"`). | Only with `synai run --real` |
| `sovereign_pipeline.synai` | Cost-first fallback pipeline using `best-free`, `qwen-coder`, and `auto`. | Only with `synai run --real` |

## Commands

```bash
# Offline end-to-end Python demo
python examples/blood_opencode_interop.py

# Validate syntax and DAG cycles
synai check examples/demo.synai
synai check examples/sovereign_pipeline.synai

# Export portable manifest and enforce effect boundaries
synai export-manifest examples/demo.synai --project demo
synai validate-effects examples/demo.synai --allow llm

# Generate clean-room Blood contract stub
synai export-blood-stub examples/sovereign_pipeline.synai --project sovereign_flow
```

---

## Resumo em Português (BR)

- **`blood_opencode_interop.py`**: demonstração 100% offline da `v1.10.0` (sem chaves de API).
- **`demo.synai`**: pipeline de revisão de código com perfis semânticos (`best-reasoner`, `best-coder`, `best-fast`).
- **`sovereign_pipeline.synai`**: pipeline econômico com fallback automático (`best-free`, `qwen-coder`, `auto`).
- Use `synai check`, `synai export-manifest`, `synai validate-effects` e `synai export-blood-stub` para inspecionar sem gastar tokens.
