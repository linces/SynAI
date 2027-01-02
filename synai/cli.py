import click
import os
import json
import networkx as nx
import asyncio
from .parse import parse_synai
from .weave import build_synai
from .weaver import weave_linker
from .runtime import SynRuntime
from .trace import TraceRecorder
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
@click.option('--max-concurrency', default=4, show_default=True, type=int, help='Max concurrent nodes per DAG wave.')
@click.option('--timeout', 'default_timeout', default=None, type=float, help='Default per-node timeout in seconds.')
@click.option('--retries', 'default_retries', default=0, show_default=True, type=int, help='Default retries per node.')
@click.option('--trace', 'trace_path', default=None, help='Optional JSONL trace output path.')
@click.option('--continue-on-error', is_flag=True, default=False, help='Continue independent branches after a node failure.')
@click.option('--api-key', help='Anthropic API key for real mode (overrides .env)')
@click.option('--xai-key', help='xAI API key for real mode (overrides .env)')
@click.option('--google-key', help='Google API key for real mode (overrides .env)')
def run(
    synx_path,
    real,
    policy,
    max_concurrency,
    default_timeout,
    default_retries,
    trace_path,
    continue_on_error,
    api_key,
    xai_key,
    google_key,
):
    """Execute a workflow via SynRuntime's DAG wave scheduler (unified path for LLM and TOOL agents)."""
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
        elif not os.path.exists(synx_path):
            click.echo(f"Error: {synx_path} not found. Run 'synai link' first.")
            raise SystemExit(1)

    if not os.path.exists(synx_path):
        click.echo(f"Error: {synx_path} not found.")
        raise SystemExit(1)

    if api_key:
        os.environ['ANTHROPIC_API_KEY'] = api_key
    if xai_key:
        os.environ['XAI_API_KEY'] = xai_key
    if google_key:
        os.environ['GOOGLE_API_KEY'] = google_key

    with open(synx_path, 'r', encoding='utf-8') as sf:
        data = json.load(sf)
    ast = data.get('validated_ast', data)

    run_decl = next((d for d in ast['declarations'] if d['type'] == 'Run'), None)
    if not run_decl:
        click.echo("Error: No 'run' declaration in AST.")
        raise SystemExit(1)

    resolved_policy = policy or ast.get('runtime_config', {}).get('policy', 'balanced')
    recorder = TraceRecorder(trace_path) if trace_path else None
    runtime = SynRuntime(
        real=real,
        policy=resolved_policy,
        trace_recorder=recorder,
        max_concurrency=max_concurrency,
        default_timeout=default_timeout,
        default_retries=default_retries,
    )

    try:
        report = asyncio.run(
            runtime.execute_workflow(ast, run_decl, mock=not real, fail_fast=not continue_on_error)
        )
    except ValueError as exc:
        click.echo(f"Error: {exc}")
        raise SystemExit(1)

    click.echo(json.dumps(report, indent=2, ensure_ascii=False))
    if report.get('status') != 'completed':
        raise SystemExit(1)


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