"""Harbor BaseInstalledAgent that runs Strands Agents inside the task container."""

from __future__ import annotations

import os
import shlex
import uuid
from pathlib import Path

from harbor.agents.installed.base import BaseInstalledAgent, with_prompt_template
from harbor.agents.utils import get_api_key_var_names_from_model_name
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

_RUNNER_SOURCE = Path(__file__).with_name("runner.py")
_RUNNER_CONTAINER_PATH = "/installed-agent/strands_runner.py"
_VENV_PYTHON = "/installed-agent/venv/bin/python"


class StrandsInstalledAgent(BaseInstalledAgent):
    """Install Strands in the sandbox and solve tasks with the shell tool."""

    @staticmethod
    def name() -> str:
        return "strands"

    def version(self) -> str | None:
        return "0.1.0"

    def get_version_command(self) -> str | None:
        return (
            f"{_VENV_PYTHON} -c 'import strands; print(strands.__version__)' 2>/dev/null "
            f"|| {_VENV_PYTHON} -m pip show strands-agents 2>/dev/null | grep ^Version"
        )

    def parse_version(self, stdout: str) -> str:
        for line in stdout.splitlines():
            line = line.strip()
            if line.startswith("Version:"):
                return line.split(":", 1)[1].strip()
            if line and not line.startswith("Name:"):
                return line
        return stdout.strip() or "unknown"

    async def install(self, environment: BaseEnvironment) -> None:
        await self.exec_as_root(
            environment,
            command=(
                "if command -v apt-get >/dev/null 2>&1; then "
                "  export DEBIAN_FRONTEND=noninteractive && "
                "  apt-get update -qq && "
                "  apt-get install -y -qq python3 python3-pip python3-venv; "
                "elif command -v apk >/dev/null 2>&1; then "
                "  apk add --no-cache python3 py3-pip py3-virtualenv; "
                "fi"
            ),
        )
        await self.exec_as_agent(
            environment,
            command=(
                "python3 -m venv /installed-agent/venv && "
                "/installed-agent/venv/bin/pip install --upgrade pip && "
                "/installed-agent/venv/bin/pip install --quiet "
                "'strands-agents[litellm,anthropic]' strands-agents-tools"
            ),
        )
        await environment.upload_file(_RUNNER_SOURCE, _RUNNER_CONTAINER_PATH)

    def _api_env(self) -> dict[str, str]:
        if not self.model_name or "/" not in self.model_name:
            raise ValueError(
                "Model must be provider/model (e.g. anthropic/claude-sonnet-4-6). "
                "Pass -m/--model to harbor run."
            )
        env: dict[str, str] = {}
        try:
            key_vars = get_api_key_var_names_from_model_name(self.model_name)
        except ValueError as exc:
            raise ValueError(
                f"Cannot resolve API keys for model {self.model_name}: {exc}"
            ) from exc

        missing: list[str] = []
        for var in key_vars:
            if self._has_env(var):
                env[var] = self._get_env(var)  # type: ignore[assignment]
            elif var in os.environ:
                env[var] = os.environ[var]
            else:
                missing.append(var)

        if missing:
            raise ValueError(
                f"Missing API key env var(s) for {self.model_name}: {', '.join(missing)}. "
                "Export them on the host before running harbor."
            )
        return env

    @with_prompt_template
    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        del context  # trajectory export can be added later

        model_arg = shlex.quote(self.model_name)
        instruction_arg = shlex.quote(instruction)
        log_path = f"/logs/agent/strands-{uuid.uuid4().hex[:8]}.log"

        merged_env = {**self._api_env(), **self.resolve_env_vars()}

        await self.exec_as_agent(
            environment,
            command=(
                f"{_VENV_PYTHON} {_RUNNER_CONTAINER_PATH} "
                f"--model {model_arg} --instruction {instruction_arg} "
                f"2>&1 | tee {shlex.quote(log_path)}"
            ),
            env=merged_env,
        )

    def populate_context_post_run(self, context: AgentContext) -> None:
        pass
