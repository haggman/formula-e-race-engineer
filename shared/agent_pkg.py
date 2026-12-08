"""The starter/solution agent-package seam (packaging P1.2; moved here in P1.4).

AGENT_PACKAGE selects WHICH agent package the rest of the system loads:

    solution.race_engineer   the complete reference (the answer key)
    starter.race_engineer    the student build

Both packages mirror the same file layout (agent, prompts, config, snapshot,
tools.state_client, tools.frame_tools), so every consumer resolves modules
through agent_module() below and works unchanged whichever package is active.

WHY THIS LIVES IN shared/: every consumer needs it — the frontend (engineer
loop, state poller, agent client) AND the dev scripts (agent_chat,
test_frame_tools, local_test). shared/ is an installed package; frontend/ is
not. Putting the resolver here means `python scripts/agent_chat.py` resolves
the exact same package the frontend does, with no sys.path games.

The code default is solution.race_engineer so the deployed engine-mode
container (which never sources activate.sh) gets the reference. activate.sh
exports the per-session choice — starter.race_engineer by default for local
work; instructors override with AGENT_PACKAGE=solution.race_engineer.
"""
from __future__ import annotations

import importlib
import os

AGENT_PACKAGE = os.environ.get("AGENT_PACKAGE", "solution.race_engineer").strip()


def agent_module(sub: str = ""):
    """Import a module from the ACTIVE agent package.

    agent_module("config")             -> e.g. starter.race_engineer.config
    agent_module("tools.state_client") -> e.g. starter.race_engineer.tools.state_client
    agent_module("agent")              -> the module exposing root_agent

    Raises ImportError naming the resolved module on a typo'd or missing
    package — fail loudly, don't fall back.
    """
    name = AGENT_PACKAGE + (f".{sub}" if sub else "")
    try:
        module = importlib.import_module(name)
    except ImportError as e:
        raise ImportError(
            f"AGENT_PACKAGE={AGENT_PACKAGE!r}: could not import {name!r}. "
            "Valid values are 'solution.race_engineer' (the reference) or "
            "'starter.race_engineer' (the student build). Did you run "
            "'pip install -e .' after changing packages?"
        ) from e
    if sub == "agent":
        apply_default_thinking(getattr(module, "root_agent", None))
    return module


def apply_default_thinking(agent) -> None:
    """Give an agent that hasn't chosen a thinking level the chassis default.

    gemini-4-hydrogen thinks at HIGH unless told otherwise — right for hard
    reasoning, too slow for a radio call that has to land inside the trigger
    loop's window. An agent built with `adk create` sets no thinking level,
    so the frontend and the dev scripts (everything that loads the agent
    through this seam) apply FE_THINKING_LEVEL — default "low". An agent that
    sets its own `thinking_config`, or a planner, is left exactly as written.
    FE_THINKING_LEVEL=default switches this off. `adk web` does not load the
    agent through this seam, so there the model's own default applies.
    """
    level = os.environ.get("FE_THINKING_LEVEL", "low").strip().upper()
    if agent is None or level in ("", "DEFAULT"):
        return
    if getattr(agent, "planner", None) is not None:
        return
    try:
        from google.genai import types
    except ImportError:          # slim containers without the Gemini SDK
        return
    thinking = types.ThinkingConfig(thinking_level=level)
    config = getattr(agent, "generate_content_config", None)
    if config is None:
        agent.generate_content_config = types.GenerateContentConfig(
            thinking_config=thinking)
    elif config.thinking_config is None:
        config.thinking_config = thinking
