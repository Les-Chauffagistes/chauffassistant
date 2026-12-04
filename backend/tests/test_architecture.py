"""Guard dependency direction, so domain code stays usable without an HTTP server."""

import ast
from pathlib import Path

ROOT = Path(__file__).parents[1] / "chauffassistant"


def dependencies(path):
    tree = ast.parse(path.read_text())
    return [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)] + [
        alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names
    ]


def test_services_do_not_import_http_handlers_or_transport_library():
    for path in (ROOT / "services").glob("*.py"):
        for module in dependencies(path):
            assert not module.startswith(("aiohttp", "chauffassistant.v1", "chauffassistant.middlewares")), (
                path
            )


def test_models_and_repositories_do_not_depend_on_services_or_drivers():
    for directory in ["models", "repositories"]:
        for path in (ROOT / directory).glob("*.py"):
            for module in dependencies(path):
                assert not module.startswith(
                    ("chauffassistant.services", "chauffassistant.drivers", "chauffassistant.v1", "aiohttp")
                ), path


def test_drivers_do_not_import_application_services():
    for path in (ROOT / "drivers").glob("*.py"):
        assert not any(
            module.startswith(("chauffassistant.services", "chauffassistant.v1"))
            for module in dependencies(path)
        ), path


def test_environment_reads_stay_in_settings():
    for path in ROOT.rglob("*.py"):
        if path.name == "settings.py":
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
                assert node.attr not in {"getenv", "environ"}, path
