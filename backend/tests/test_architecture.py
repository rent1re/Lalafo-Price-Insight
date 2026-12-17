"""Guard dependency direction, including relative imports."""

import ast
from pathlib import Path
from importlib.util import resolve_name
import sys
import pytest

ROOT = Path(__file__).parents[1] / "app"


@pytest.mark.parametrize(
    ("layer", "allowed"),
    [
        ("domain", {"domain"}),
        ("application", {"domain", "application"}),
        ("presentation", {"application", "presentation", "fastapi", "pydantic"}),
        (
            "infrastructure",
            {
                "application",
                "domain",
                "infrastructure",
                "sqlalchemy",
                "joblib",
                "pandas",
                "jwt",
                # Photo search only (infrastructure/vision), see docs/photo-search.md.
                "numpy",
                "PIL",
                "onnxruntime",
            },
        ),
    ],
)
def test_dependencies(layer, allowed):
    for file in (ROOT / layer).rglob("*.py"):
        package = ".".join(file.parent.relative_to(ROOT.parent).parts)
        for node in ast.walk(ast.parse(file.read_text(encoding="utf8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [resolve_name("." * node.level + (node.module or ""), package)]
            else:
                continue
            for name in names:
                dependency = name.removeprefix("app.").split(".")[0]
                assert dependency in allowed or dependency in sys.stdlib_module_names, (
                    file,
                    name,
                )
