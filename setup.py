from setuptools import setup, find_packages

setup(
    name="synai",
    version="1.12.0",
    packages=find_packages(),
    install_requires=[
        "lark",
        "click",
        "networkx",
        "jsonschema",
        "python-dotenv",
        "httpx",
    ],
    extras_require={
        "providers": [
            "anthropic",
            "openai",
            "google-generativeai",
        ],
        "all": [
            "anthropic",
            "openai",
            "google-generativeai",
        ],
    },
    entry_points={"console_scripts": ["synai=synai.cli:cli", "synai-mcp=synai.mcp_server:main"]},
    description="Declarative Python DSL for multi-LLM orchestration, effect contracts, stdio MCP, and Blood/OpenCode interop",
    author="Linces Marques",
    author_email="linces@gmail.com",
)
