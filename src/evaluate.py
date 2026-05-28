from __future__ import annotations

import json

from app_compiler.evaluation import evaluate_dataset


if __name__ == "__main__":
    print(json.dumps(evaluate_dataset(write_report=True), indent=2, sort_keys=True))
