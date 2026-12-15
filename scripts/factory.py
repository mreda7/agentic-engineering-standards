#!/usr/bin/env python3
"""The software factory (docs/factory.md). Agents judge, this script decides. The code is in scripts/factory/.

Called by the workflows .github/workflows/factory*.yml, from the checkout of the project:
  factory.py start                            start the ready tickets, open the final pull requests
  factory.py ticket-inputs <ticket> <dir>     write the inputs and the prompt of one ticket; prints GitHub outputs
  factory.py ticket-pr <ticket> <result>      open the pull request of a ticket, with auto-merge
  factory.py plan                             what to do after a CI run; prints GitHub outputs
  factory.py inputs <reviewer> <dir>          write the inputs and the prompt of one reviewer
  factory.py conclude <results dir>           merge the results, post the comment and the `review` status
  factory.py fix-inputs <reason> <dir>        write the inputs and the prompt of a fix (ci|review|remove)
  factory.py fix-message <reason> <file>      print the commit message of a fix
  factory.py coderabbit-inputs <pr> <dir>     write the inputs and the prompt of a CodeRabbit round of fixes
  factory.py coderabbit-pr <pr> <result>      open the pull request of that round, with auto-merge, and answer
  factory.py --self-test                      offline cases

Linear is only read: it says what to do, and GitHub what is done.
"""

import json
import sys
from pathlib import Path

from factory.coderabbit import coderabbit_inputs, coderabbit_pr
from factory.review import conclude, fix_inputs, inputs, plan
from factory.review_rules import message
from factory.stories import start
from factory.tests import self_test
from factory.tickets import ticket_inputs, ticket_pr


def fix_message(reason, path):
    answers = json.loads(Path(path).read_text()) if Path(path).exists() else None
    print(message(reason, answers), end="")


COMMANDS = {
    "start": start,
    "ticket-inputs": ticket_inputs,
    "ticket-pr": ticket_pr,
    "plan": plan,
    "inputs": inputs,
    "conclude": conclude,
    "fix-inputs": fix_inputs,
    "fix-message": fix_message,
    "coderabbit-inputs": coderabbit_inputs,
    "coderabbit-pr": coderabbit_pr,
    "--self-test": self_test,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[sys.argv[1]](*sys.argv[2:])
