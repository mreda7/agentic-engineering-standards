"""Text that a model wrote, made safe for GitHub, and the prompts."""
import re
from pathlib import Path

PROMPTS = Path(__file__).resolve().parent / "prompts"


def clean(text):
    """Model text: no marker of ours, no mention that would notify somebody or start a bot."""
    text = str(text).replace("<!--", "&lt;!--")
    return re.sub(r"@(?=[A-Za-z])", "@\u200b", text)


def annotation(message):
    """A GitHub Actions error annotation, shown at the top of the run: escaped, so model text stays on one command."""
    escaped = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return f"::error title=Software factory::{escaped}"


def cell(text):
    """Model text in a cell of a Markdown table."""
    return clean(text).replace("|", "\\|").replace("\n", " ")


def one_line(text):
    return " ".join(clean(text).split())


def table(header, rows):
    """A Markdown table, or "None." without rows."""
    if not rows:
        return "None."
    return "\n".join([f"| {' | '.join(header)} |", "| " + " | ".join("---" for _ in header) + " |", *rows])


def prompt(name, **values):
    """A prompt of prompts/, with its {fields} filled."""
    return (PROMPTS / f"{name}.md").read_text().format(**values)
