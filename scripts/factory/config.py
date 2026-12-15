"""Paths of the standards, and the configuration of the project (agentic.config.json)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT  # the repository is the Claude Code plugin


def settings():
    """-> (config, Linear team, names of the statuses, prefix of the story branches), from the checkout."""
    config = json.loads(Path("agentic.config.json").read_text())
    names = {"todo": "Todo", "inProgress": "In Progress", "inReview": "In Review",
             **config["tracker"].get("statuses", {})}
    return config, config["tracker"]["team"], names, config.get("storyBranchPrefix", "story/")
