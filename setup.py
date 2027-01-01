from setuptools import setup, find_packages

setup(
    name="synai",
    version="1.7.0",
    packages=find_packages(),
    install_requires=[
        "lark", 
        "click", 
        "networkx", 
        "jsonschema",
        "anthropic",
        "openai",
        "google-generativeai",
        "python-dotenv",
        "httpx"
    ],
    entry_points={"console_scripts": ["synai=synai.cli:cli", "synai-mcp=synai.mcp_server:main"]},
    description="SynAI: Cognitive Mesh Language for AI Orchestration",
    author="Linces Marques",
    author_email="linces@gmail.com",
)
