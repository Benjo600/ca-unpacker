"""Offline guard against targeting the production Supabase project."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REF = re.compile(r"[a-z0-9]{20}")
URL = re.compile(r"https://([a-z0-9]{20})\.supabase\.co/?")


def validate(staging_ref, staging_url, production_url, linked_ref=None):
    """Check identifiers only; does not connect to or authorize a project."""
    production = URL.fullmatch(production_url)
    if production is None:
        raise ValueError("Cannot establish the known production project from repository configuration.")
    if not REF.fullmatch(staging_ref):
        raise ValueError("Use the exact staging project reference from the dashboard.")
    staging = URL.fullmatch(staging_url)
    if staging is None or staging[1] != staging_ref:
        raise ValueError("The Supabase staging URL must match the approved staging project reference.")
    if staging_ref == production[1]:
        raise ValueError("Refusing the known production project.")
    if linked_ref is not None and linked_ref.strip() != staging_ref:
        raise ValueError("The local Supabase link is not the approved staging project.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging-ref", required=True)
    parser.add_argument("--staging-url", required=True)
    parser.add_argument("--require-linked", action="store_true")
    args = parser.parse_args()
    try:
        production_url = json.loads((ROOT / "apps/config.json").read_text(encoding="utf-8"))["supabase_url"]
        linked_ref = ((ROOT / "supabase/.temp/project-ref").read_text(encoding="utf-8")
                      if args.require_linked else None)
        validate(args.staging_ref, args.staging_url, production_url, linked_ref)
    except ValueError as exc:
        if isinstance(exc, json.JSONDecodeError):
            parser.exit(1, "Staging target not verified: repository config is invalid.\n")
        parser.exit(1, f"Staging target not verified: {exc}\n")
    except (OSError, KeyError, TypeError):
        parser.exit(1, "Staging target not verified: missing or invalid repository config or local Supabase link.\n")
    print("Offline staging target check passed; hosted access was not tested.")


if __name__ == "__main__":
    main()
