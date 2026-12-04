"""CLI entry point. Composition and configuration live in init.py and settings.py."""

import argparse
import json
import sys
import urllib.request

from aiohttp import web
from pydantic import ValidationError

from .init import create_app
from .settings import Settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["local"], nargs="?", default="local")
    parser.add_argument("--healthcheck", "-healthcheck", action="store_true")
    args = parser.parse_args()
    try:
        settings = Settings()
        if args.healthcheck:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{settings.port}/api/v1/health", timeout=4
            ) as response:
                if response.status != 200 or json.load(response).get("status") != "ok":
                    raise ValueError("Unhealthy")
            return
        app = create_app(args.mode, settings)
    except ValidationError as error:
        # Locations and validation reasons are useful; environment values may contain secrets.
        details = "; ".join(
            ".".join(str(part) for part in item["loc"]) + ": " + item["msg"]
            for item in error.errors(include_input=False, include_context=False)
        )
        parser.error("Configuration invalide : " + details)
    except (OSError, ValueError):
        if args.healthcheck:
            sys.exit(1)
        raise
    # Do not log OAuth verification codes, query strings, cookies or request bodies.
    web.run_app(app, host=settings.host, port=settings.port, access_log=None)


if __name__ == "__main__":
    main()
