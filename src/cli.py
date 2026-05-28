from __future__ import annotations

import argparse
import json

from app_compiler.pipeline import compile_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile a product prompt into an executable app config.")
    parser.add_argument("prompt", nargs="*", help="Natural-language product prompt.")
    parser.add_argument("--mode", choices=["fast", "standard", "strict"], default="standard")
    parser.add_argument("--fault", choices=["none", "missing_table", "missing_endpoint", "bad_role"], default="none")
    args = parser.parse_args()
    prompt = " ".join(args.prompt) or input("Prompt: ")
    result = compile_app(prompt, mode=args.mode, simulate_fault=args.fault)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
