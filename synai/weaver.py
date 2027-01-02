import json
import os
import uuid
import networkx as nx
from datetime import datetime
from typing import Dict, Any
from networkx.readwrite import json_graph

def weave_linker(ast: Dict[str, Any], source_path: str) -> str:
    """
    Constrói e salva o arquivo linked (.synx_linked).
    Transforma o AST validado em grafo executável (com suporte a SynRuntime).
    """

    if not ast or 'declarations' not in ast:
        raise ValueError("Empty or invalid AST passed to linker.")

    orchestrators = [d for d in ast['declarations'] if d['type'] == 'Orchestrator']
    runs = [d for d in ast['declarations'] if d['type'] == 'Run']

    if not orchestrators:
        raise ValueError("No Orchestrator declaration found in AST.")
    if not runs:
        raise ValueError("No 'Run' declaration found in AST.")

    print("Linking AST graph...")

    G = nx.DiGraph()
    node_count = 0
    edge_count = 0

    for orch in orchestrators:
        orch_name = orch.get('name', 'unnamed_orchestrator')
        print(f"Orchestrator detected: {orch_name}")
        agents_by_id = {}

        for block in orch.get('blocks', []):
            if block['type'] == 'AgentsBlock':
                for agent in block.get('agents', []):
                    agent_id = agent['id']
                    G.add_node(agent_id, **agent['properties'], type=agent['agent_type'], orchestrator=orch_name)
                    agents_by_id[agent_id] = agent
                    node_count += 1
                    print(f"Agent added: {agent_id} ({agent['agent_type']})")

        for block in orch.get('blocks', []):
            if block['type'] == 'Workflow':
                wf_name = block.get('name', 'unnamed_workflow')
                print(f"Workflow: {wf_name}")
                for stmt in block.get('statements', []):
                    if stmt['type'] == 'Connect':
                        src = stmt['from']
                        dst = stmt['to']
                        options = stmt.get('options', {})
                        if src in agents_by_id and dst in agents_by_id:
                            G.add_edge(src, dst, **options)
                            edge_count += 1
                            print(f"Edge: {src} -> {dst} ({options})")
                        else:
                            print(f"Edge ignored (unknown agent): {src} -> {dst}")

    cycles = list(nx.simple_cycles(G))
    if cycles:
        raise ValueError(f"Cycles detected in graph: {cycles[:3]} (avoid infinite loops)")

    metadata = {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.now().isoformat(),
        "source": os.path.basename(source_path),
        "nodes": node_count,
        "edges": edge_count,
        "version": "1.14.1"
    }

    # Estrutura final (NetworkX 3.x: edges="links" evita FutureWarning)
    linked_data = {
        "validated_ast": ast,
        "graph": json_graph.node_link_data(G, edges="links"),
        "metadata": metadata
    }

    # Caminho de saída: mantém o diretório original e altera o nome do arquivo com robustez
    dir_name = os.path.dirname(source_path)
    base_name = os.path.basename(source_path)
    if base_name.endswith('.synx'):
        linked_base = base_name[:-5] + '_linked.synx'
    else:
        root, ext = os.path.splitext(base_name)
        linked_base = f"{root}_linked{ext}"
    output_path = os.path.join(dir_name, linked_base)
    os.makedirs(dir_name or '.', exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(linked_data, f, indent=2, ensure_ascii=False)

    print(f"Linking complete: {output_path}")
    print(f"Nodes: {node_count} | Edges: {edge_count}")
    return f"Linked: {output_path} ({node_count} nodes, {edge_count} edges)"

# ------------------------------------------------------------------------
# EXECUÇÃO DIRETA DE TESTE
# ------------------------------------------------------------------------
if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print("Uso: python weaver.py <arquivo.synx>")
        exit(1)
    src = sys.argv[1]
    if not os.path.exists(src):
        print(f"Arquivo não encontrado: {src}")
        exit(1)

    with open(src, 'r', encoding='utf-8') as f:
        ast = json.load(f)
    result = weave_linker(ast, src)
    print(result)
