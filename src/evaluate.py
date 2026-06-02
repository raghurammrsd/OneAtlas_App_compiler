from __future__ import annotations

import json

from app_compiler.appspec_evaluation import evaluate_appspec_dataset
from app_compiler.appspec_final_reports import generate_final_review_report, generate_final_submission_report


if __name__ == "__main__":
    evaluate_appspec_dataset(write_report=True)
    generate_final_submission_report(write_report=True)
    print(json.dumps(generate_final_review_report(write_report=True), indent=2, sort_keys=True))
