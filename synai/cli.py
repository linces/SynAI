import click
import os
import json
import networkx as nx
import asyncio
from .parse import parse_synai
from .weave import build_synai
from .weaver import weave_linker
from .runtime import SynRuntime
from .bridges import (
    diff_manifests,
    export_agent_manifest,
    export_blood_contract_stub,
    load_policy_file,
    validate_manifest_effects,
)

@click.group()
def cli():
    """SynAI CLI - Declarative multi-LLM orchestration with effect contracts."""

@cli.command()
@click.argument('file_path')
@click.option('-o', '--output', default=None)
@click.option('--verbose', is_flag=True)
def parse(file_path, output, verbose):
    with open(file_path, 'r', encoding='utf-8') as f:
        code = f.read()
    ast = parse_synai(code)
    if verbose:
        click.echo(json.dumps(ast, indent=2))
    if output:
        os.makedirs(os.path.dirname(output) or '.', exist_ok=True)
        with open(output, 'w', encoding='utf-8') as of:
            json.dump(ast, of, indent=2)
        click.echo(f"AST saved to {output}")
    else:
        click.echo("AST parsed successfully.")

@cli.command()
@click.argument('file_path')
@click.option('-o', '--output', default=None)
@click.option('--verbose', is_flag=True)
def build(file_path, output, verbose):
    with open(file_path, 'r', encoding='utf-8') as f:
        code = f.read()
    ast = parse_synai(code)
    validated = build_synai(ast)
    if verbose:
        click.echo(json.dumps(validated, indent=2))
    if validated.get('warnings'):
        click.echo("Warnings:")
        for w in validated['warnings']:
            click.echo(f" - {w}")
    if output:
        os.makedirs(os.path.dirname(output) or '.', exist_ok=True)
        with open(output, 'w', encoding='utf-8') as of:
            json.dump(validated, of, indent=2)
        click.echo(f"Validated AST saved to {output}")

@cli.command()
@click.argument('synx_path')
@click.option('--diagram', is_flag=True)
def link(synx_path, diagram):
    with open(synx_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    ast = data.get('validated_ast', data)
    # Fix path: keep same dir, no double replace (handled in weaver)
    result = weave_linker(ast, synx_path)
    click.echo(result)

    if diagram:
        import matplotlib.pyplot as plt
        # Get the actual output from result
        if '_linked' in result:
            output = result.split('Linked: ')[1].split(' (')[0]
        else:
            output = synx_path.replace('.synx', '_linked.synx')
        with open(output, 'r', encoding='utf-8') as gf:
            G = nx.node_link_graph(json.load(gf)['graph'], edges="links")
        nx.draw(G, with_labels=True, node_color='lightblue', node_size=1800, font_size=8)
        plt.show()

@cli.command()
@click.argument('synx_path')
@click.option('--real', is_flag=True, help='Use real API')
@click.option('--policy', default=None, help='Routing policy: free, balanced, premium, local, openrouter_first')
@click.option('--api-key', help='Anthropic API key for real mode (overrides .env)')
@click.option('--xai-key', help='xAI API key for real mode (overrides .env)')
@click.option('--google-key', help='Google API key for real mode (overrides .env)')
def run(synx_path, real, policy, api_key, xai_key, google_key):
    # Auto-detect linked file with path fix (no double)
    dir_name = os.path.dirname(synx_path)
    base_name = os.path.basename(synx_path)
    if '_linked' not in base_name:
        if base_name.endswith('.synx'):
            linked_base = base_name[:-5] + '_linked.synx'
        else:
            root, ext = os.path.splitext(base_name)
            linked_base = f"{root}_linked{ext}"
        linked_path = os.path.join(dir_name, linked_base)
        if os.path.exists(linked_path):
            synx_path = linked_path
            click.echo(f"Using linked file: {synx_path}")
        else:
            click.echo(f"Error: {synx_path} not found. Run 'synai link' first.")
            return
    # If already _linked, use as is

    if not os.path.exists(synx_path):
        click.echo(f"Error: {synx_path} not found.")
        return

    if api_key:
        os.environ['ANTHROPIC_API_KEY'] = api_key
    if xai_key:
        os.environ['XAI_API_KEY'] = xai_key
    if google_key:
        os.environ['GOOGLE_API_KEY'] = google_key

    with open(synx_path, 'r', encoding='utf-8') as sf:
        data = json.load(sf)
    ast = data['validated_ast']
    G = nx.node_link_graph(data['graph'], edges="links")

    # Find run and workflow
    run_decl = next((d for d in ast['declarations'] if d['type'] == 'Run'), None)
    if not run_decl:
        click.echo("Error: No 'run' declaration in AST.")
        return
    orch_name = run_decl['orchestrator']
    wf_name = run_decl['workflow']

    orch = next((d for d in ast['declarations'] if d['type'] == 'Orchestrator' and d['name'] == orch_name), None)
    if not orch:
        click.echo(f"Error: Orchestrator '{orch_name}' not found.")
        return

    wf = next((b for b in orch['blocks'] if b['type'] == 'Workflow' and b['name'] == wf_name), None)
    if not wf:
        click.echo(f"Error: Workflow '{wf_name}' not found.")
        return

    click.echo(f"Running workflow '{wf_name}' in '{orch_name}' (real: {real})...")
    data_flow = {}

    # Policy precedence: CLI flag > runtime_config in AST > default 'balanced'
    resolved_policy = policy
    if not resolved_policy:
        resolved_policy = ast.get('runtime_config', {}).get('policy', 'balanced')
    click.echo(f"[SynAI] Policy: {resolved_policy}")
    if len(G.nodes) > 0:
        try:
            order = list(nx.topological_sort(G))
            click.echo(f"[SynAI] Topological order: {' -> '.join(order)}")
        except nx.NetworkXUnfeasible:
            click.echo("Error: Graph contains a cycle; aborting execution.")
            return

    runtime = SynRuntime(real=real, policy=resolved_policy)

    async def _run_statements():
        for stmt in wf['statements']:
            if stmt['type'] == 'Intent':
                input_data = data_flow.get(f"{stmt['agent']}_input", stmt.get('input', 'N/A'))
                agent_config = next((a for block in orch['blocks'] if block['type'] == 'AgentsBlock' for a in block['agents'] if a['id'] == stmt['agent']), None)
                if real and runtime:
                    output = await runtime._llm_adapter(agent_config, stmt, input_data)
                else:
                    output = f"mock_result_{stmt['name']}({input_data})"
                data_flow[f"{stmt['agent']}_output"] = output
                click.echo(f"Executing intent {stmt['agent']}.{stmt['name']} (input: {input_data}) -> Output: {output}")
            elif stmt['type'] == 'Connect':
                from_data = data_flow.get(f"{stmt['from']}_output", 'N/A')
                data_flow[f"{stmt['to']}_input"] = from_data
                click.echo(f"Connecting {stmt['from']}.output -> {stmt['to']}.input (data: {from_data}, options: {stmt['options']})")

    asyncio.run(_run_statements())
    click.echo("Execution complete.")


def _load_ast_file(file_path: str):
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    if file_path.lower().endswith(('.synx', '.json')):
        data = json.loads(content)
        return data.get('validated_ast', data)
    ast = parse_synai(content)
    return build_synai(ast)


@cli.command(name='check')
@click.argument('file_path')
def check_cmd(file_path):
    """Validate a .synai or .synx/.json AST file and detect DAG cycles without calling an LLM."""
    import tempfile
    ast = _load_ast_file(file_path)
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, 'check.synx')
        summary = weave_linker(ast, out_path)
    click.echo(f"OK: {summary}")


@cli.command(name='export-manifest')
@click.argument('file_path')
@click.option('-o', '--output', default=None, help='Output JSON file path.')
@click.option('--project', default='synai-pipeline', help='Project name inside the manifest.')
def export_manifest_cmd(file_path, output, project):
    """Export a .synai or .synx pipeline to portable synai-agent-manifest/v1 JSON."""
    ast = _load_ast_file(file_path)
    manifest = export_agent_manifest(ast, project_name=project)
    rendered = json.dumps(manifest, indent=2, ensure_ascii=False)
    if output:
        os.makedirs(os.path.dirname(output) or '.', exist_ok=True)
        with open(output, 'w', encoding='utf-8') as of:
            of.write(rendered)
        click.echo(f"Manifest saved to {output}")
    else:
        click.echo(rendered)


@cli.command(name='validate-effects')
@click.argument('file_path')
@click.option('--allow', default=None, help='Comma-separated allowlist (e.g. llm,fs:read,network).')
@click.option('--require-verifier-before', default=None, help='Comma-separated protected effects requiring all paths to pass through a verifier (e.g. fs:write,shell).')
@click.option('--no-privilege-escalation', is_flag=True, default=False, help='Fail if any downstream edge grants wider effects than its caller.')
@click.option('--policy', 'policy_path', default=None, help='Optional JSON policy file (CLI flags override file defaults).')
def validate_effects_cmd(file_path, allow, require_verifier_before, no_privilege_escalation, policy_path):
    """Fail if any agent exceeds allowed effects, bypasses a verifier, or escalates privileges."""
    pol = load_policy_file(policy_path) if policy_path else {}
    ast = _load_ast_file(file_path)
    man = export_agent_manifest(ast)
    if allow is not None:
        allowed = tuple(x.strip() for x in str(allow).split(',') if x.strip())
    else:
        allowed = tuple(pol.get('allowed_effects') or ('llm',))
    if require_verifier_before is not None:
        req_ver = tuple(x.strip() for x in str(require_verifier_before).split(',') if x.strip())
    else:
        req_ver = tuple(pol.get('require_verifier_before') or ())
    no_esc = bool(no_privilege_escalation or pol.get('no_privilege_escalation', False))
    res = validate_manifest_effects(
        man,
        allowed_effects=allowed,
        require_verifier_before=req_ver,
        no_privilege_escalation=no_esc,
    )
    click.echo(json.dumps(res, indent=2, ensure_ascii=False))
    if not res['ok']:
        raise SystemExit(1)


@cli.command(name='diff-manifest')
@click.argument('old_path')
@click.argument('new_path')
@click.option('--fail-on-escalation', is_flag=True, default=False, help='Exit 1 if new agents or widened effects are detected.')
def diff_manifest_cmd(old_path, new_path, fail_on_escalation):
    """Show deterministic structural diff and effect changes between two manifest JSON files."""
    with open(old_path, 'r', encoding='utf-8') as f_old:
        old_man = json.load(f_old)
    with open(new_path, 'r', encoding='utf-8') as f_new:
        new_man = json.load(f_new)
    diff = diff_manifests(old_man, new_man)
    click.echo(json.dumps(diff, indent=2, ensure_ascii=False))
    if fail_on_escalation and diff['has_effect_escalation']:
        raise SystemExit(1)


@cli.command(name='export-blood-stub')
@click.argument('file_path')
@click.option('--project', default='synai_bridge', help='Blood namespace.')
@click.option('-o', '--output', default=None, help='Output .blood file path.')
def export_blood_stub_cmd(file_path, project, output):
    """Emit a clean-room .blood contract stub from a SynAI workflow."""
    ast = _load_ast_file(file_path)
    man = export_agent_manifest(ast, project_name=project)
    stub = export_blood_contract_stub(man)
    if output:
        os.makedirs(os.path.dirname(output) or '.', exist_ok=True)
        with open(output, 'w', encoding='utf-8') as of:
            of.write(stub)
        click.echo(f"Blood stub saved to {output}")
    else:
        click.echo(stub)


if __name__ == '__main__':
    cli()