# -*- coding: utf-8 -*-
"""End-to-end offline test: real .synai files -> check -> manifest -> validate-effects -> blood stub."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from click.testing import CliRunner

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai.cli import cli  # noqa: E402


def test_e2e_real_synai_examples(tmp_path):
    runner = CliRunner()
    demo = SYNAI_ROOT / "examples" / "demo.synai"
    sov = SYNAI_ROOT / "examples" / "sovereign_pipeline.synai"

    # 1. demo.synai full chain
    assert runner.invoke(cli, ["check", str(demo)]).exit_code == 0

    demo_man = tmp_path / "demo_manifest.json"
    r_man = runner.invoke(cli, ["export-manifest", str(demo), "--project", "demo", "-o", str(demo_man)])
    assert r_man.exit_code == 0, r_man.output
    man_data = json.loads(demo_man.read_text(encoding="utf-8"))
    assert man_data["schema"] == "synai-agent-manifest/v1"
    assert len(man_data["agents"]) == 4

    assert runner.invoke(cli, ["validate-effects", str(demo), "--allow", "llm"]).exit_code == 1
    assert runner.invoke(cli, ["validate-effects", str(demo), "--allow", "llm,fs,network,shell"]).exit_code == 0

    demo_blood = tmp_path / "demo.blood"
    r_stub = runner.invoke(cli, ["export-blood-stub", str(demo), "--project", "demo_flow", "-o", str(demo_blood)])
    assert r_stub.exit_code == 0, r_stub.output
    stub_txt = demo_blood.read_text(encoding="utf-8")
    assert "namespace demo_flow" in stub_txt
    assert "pub fn run_fetcher" in stub_txt
    assert "pub fn run_coder" in stub_txt

    # 2. sovereign_pipeline.synai full chain
    assert runner.invoke(cli, ["check", str(sov)]).exit_code == 0
    sov_blood = tmp_path / "sov.blood"
    assert runner.invoke(cli, ["export-blood-stub", str(sov), "--project", "sovereign_flow", "-o", str(sov_blood)]).exit_code == 0
    assert "namespace sovereign_flow" in sov_blood.read_text(encoding="utf-8")

    # 3. Cyclic .synai must fail `synai check`
    cyclic = tmp_path / "cyclic.synai"
    cyclic.write_text(
        """// Cyclic test
orchestrator "Loop" {
  agents {
    a: LLM { model: "best-fast" capabilities: ["plan"] }
    b: LLM { model: "best-fast" capabilities: ["code"] }
  }
  workflow "Bad" {
    start: a.intent("S1", input: "x")
    connect a.output -> b.input { async: false }
    connect b.output -> a.input { async: false }
    end: b.intent("S2", input: "y")
  }
}
run "Loop" with workflow "Bad"
""",
        encoding="utf-8",
    )
    r_cyc = runner.invoke(cli, ["check", str(cyclic)])
    assert r_cyc.exit_code != 0
