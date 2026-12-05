import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
FILES = ["math.py", "inputs.py", "run.py", "sandbox.py", "__init__.py"]
FORBIDDEN_ROOTS = {
    "anthropic",
    "openai",
    "google",
    "requests",
    "httpx",
    "urllib",
    "http",
    "socket",
    "aiohttp",
    "litellm",
}


def imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize("filename", FILES)
def test_no_model_or_network_imports(filename):
    roots = imported_roots(PACKAGE / filename)
    assert not (roots & FORBIDDEN_ROOTS), f"{filename} imports {roots & FORBIDDEN_ROOTS}"


@pytest.mark.parametrize("filename", FILES)
def test_no_model_names_in_source(filename):
    text = (PACKAGE / filename).read_text(encoding="utf-8").casefold()
    for token in ("anthropic", "openai", "genai", "google.generativeai"):
        assert token not in text, f"{filename} mentions {token}"
