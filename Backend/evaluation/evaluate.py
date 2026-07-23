"""Run repeatable quality checks against a running VeriAssist API.

Usage: python evaluate.py --api-url http://127.0.0.1:5000
"""
import argparse
import json
from pathlib import Path

import requests


def run(api_url: str, cases_path: Path) -> int:
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    passed = 0
    print(f"Evaluating {len(cases)} prompts against {api_url}")
    for case in cases:
        try:
            generated = requests.post(f"{api_url}/generate", json={"prompt": case["prompt"]}, timeout=90)
            generated.raise_for_status()
            code = generated.json()["response"]
            validation = requests.post(f"{api_url}/validate", json={"code": code}, timeout=15)
            validation.raise_for_status()
            syntax_ok = validation.json()["valid"]
            lower_code = code.lower()
            missing = [term for term in case["required_terms"] if term not in lower_code]
            success = syntax_ok and not missing
        except (requests.RequestException, KeyError, ValueError) as error:
            success, syntax_ok, missing = False, False, [str(error)]
        passed += success
        status = "PASS" if success else "FAIL"
        detail = "" if success else f" (syntax={syntax_ok}; missing={', '.join(missing)})"
        print(f"[{status}] {case['name']}{detail}")
    print(f"\nScore: {passed}/{len(cases)} ({passed / len(cases):.0%})")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://127.0.0.1:5000")
    args = parser.parse_args()
    raise SystemExit(run(args.api_url.rstrip("/"), Path(__file__).with_name("cases.json")))
