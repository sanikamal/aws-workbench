from __future__ import annotations

import sys
from cli.bedrock_agent_cache import main as run_bedrock_agent_cache
from cli.bedrock_guardrail import main as run_bedrock_guardrail
from cli.lambda_layer import main as run_lambda_layer
from cli.s3_copy import main as run_s3_copy, print_header


def run_workbench_hub() -> int:
    while True:
        print_header("Welcome to AWS Workbench")
        print("  Personal AWS, Data & AI Engineering Toolkit\n")
        print("Available Tools:")
        print("  1. S3 Cross-Account Copy            (s3-copy)")
        print("  2. Lambda Layer Builder & Manager   (lambda-layer)")
        print("  3. Bedrock Guardrail Copier         (bedrock-guardrail-copy)")
        print("  4. Bedrock Agent Cache Manager      (bedrock-agent-cache)")
        print("  0. Exit")

        choice = input("\nSelect a tool to launch: ").strip()

        if choice == "1":
            run_s3_copy()
        elif choice == "2":
            run_lambda_layer()
        elif choice == "3":
            run_bedrock_guardrail()
        elif choice == "4":
            run_bedrock_agent_cache()
        elif choice == "0":
            print("\nExiting AWS Workbench. Goodbye!\n")
            return 0
        else:
            print("\n✗ Invalid choice. Please enter a valid option number.")


def main() -> int:
    try:
        return run_workbench_hub()
    except KeyboardInterrupt:
        print("\n\nOperation cancelled.")
        return 130
    except Exception as exc:
        print(f"\nUnexpected error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())