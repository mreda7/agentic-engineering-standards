"""The software factory (docs/factory.md). Agents judge, this code decides. Entry point: scripts/factory.py.

- github, linear, config, text: access to GitHub, Linear, the project's configuration; text written by models.
- review_rules, story_rules, coderabbit_rules: the pure decisions, covered by tests/.
- review, stories, tickets, coderabbit, pipeline: the commands of the workflows, which call GitHub and Linear.
- prompts/: the prompts of the ticket and fix sessions.
"""
