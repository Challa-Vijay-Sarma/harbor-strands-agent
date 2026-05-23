"""Runs inside the Harbor task container. Invoked by StrandsInstalledAgent."""

from __future__ import annotations

import argparse
import sys

from strands import Agent
from strands.models.litellm import LiteLLMModel
from strands_tools import shell


def main() -> int:
    parser = argparse.ArgumentParser(description="Strands agent runner for Harbor")
    parser.add_argument(
        "--model",
        required=True,
        help="LiteLLM model id (e.g. anthropic/claude-sonnet-4-6)",
    )
    parser.add_argument("--instruction", required=True, help="Task instruction text")
    parser.add_argument("--max-tokens", type=int, default=8192)
    args = parser.parse_args()

    model = LiteLLMModel(
        model_id=args.model,
        params={"max_tokens": args.max_tokens},
    )
    agent = Agent(model=model, tools=[shell])
    agent(args.instruction)
    return 0


if __name__ == "__main__":
    sys.exit(main())
