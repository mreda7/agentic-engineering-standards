#!/usr/bin/env python3
"""The software factory (docs/factory.md). Agents judge, this script decides. The code is in scripts/factory/.

Called by the workflows .github/workflows/factory*.yml, from the checkout of the project:
  factory.py start                            the launcher: start the pipeline of each story with work to do
  factory.py story-plan <story>               the waves of tickets of a pipeline; prints GitHub outputs
  factory.py story-final <story> <planned>    open or refresh the final pull request; prints GitHub outputs
  factory.py story-merge <story>              once CodeRabbit is done, turn on the auto-merge of the final pull request
  factory.py ticket-inputs <ticket> <dir>     write the inputs and the prompt of one ticket; prints GitHub outputs
  factory.py ticket-pr <ticket> <result>      open the pull request of a ticket, with auto-merge
  factory.py ci-wait <pr>                     wait for the CI of the head of a pull request; prints GitHub outputs
  factory.py plan                             what to do after the CI of a head; prints GitHub outputs
  factory.py inputs <reviewer> <dir>          write the inputs and the prompt of one reviewer
  factory.py conclude <results dir>           merge the results, post the comment and the `review` status
  factory.py fix-inputs <reason> <dir>        write the inputs and the prompt of a fix (ci|review|remove)
  factory.py fix-message <reason> <file>      print the commit message of a fix
  factory.py merge-wait <pr>                  wait for the merge of a pull request into its story branch
  factory.py coderabbit-wait <pr>             wait for the verdict of CodeRabbit; prints GitHub outputs
  factory.py coderabbit-inputs <pr> <dir>     write the inputs and the prompt of a CodeRabbit round of fixes
  factory.py coderabbit-pr <pr> <result>      open the pull request of that round, with auto-merge, and answer
  factory.py --self-test                      offline cases

Linear is only read: it says what to do, and GitHub what is done.
"""

import json
import sys
from pathlib import Path

from factory.coderabbit import coderabbit_inputs, coderabbit_pr, coderabbit_wait
from factory.pipeline import ci_wait, merge_wait
from factory.review import conclude, fix_inputs, inputs, plan
from factory.review_rules import message
from factory.stories import start, story_final, story_merge, story_plan
from factory.tests import self_test
from factory.tickets import ticket_inputs, ticket_pr


def fix_message(reason, path):
    answers = json.loads(Path(path).read_text()) if Path(path).exists() else None
    print(message(reason, answers), end="")


COMMANDS = {
    "start": start,
    "story-plan": story_plan,
    "story-final": story_final,
    "story-merge": story_merge,
    "ticket-inputs": ticket_inputs,
    "ticket-pr": ticket_pr,
    "ci-wait": ci_wait,
    "plan": plan,
    "inputs": inputs,
    "conclude": conclude,
    "fix-inputs": fix_inputs,
    "fix-message": fix_message,
    "merge-wait": merge_wait,
    "coderabbit-wait": coderabbit_wait,
    "coderabbit-inputs": coderabbit_inputs,
    "coderabbit-pr": coderabbit_pr,
    "--self-test": self_test,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[sys.argv[1]](*sys.argv[2:])
