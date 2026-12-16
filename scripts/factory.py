#!/usr/bin/env python3
"""The software factory (docs/factory.md). Agents judge, this script decides. The code is in scripts/factory/.

Called by the workflows .github/workflows/factory*.yml, from the checkout of the project:
  factory.py start                            the launcher: start the pipeline of each story with work to do
  factory.py story-plan <story>               the tickets of a pipeline, in order; prints GitHub outputs
  factory.py story-final <story> <planned>    open or refresh the final pull request, with auto-merge; wait for it
  factory.py ticket-inputs <ticket> <dir>     write the inputs and the prompt of one ticket; prints GitHub outputs
  factory.py ticket-pr <ticket> <result>      open the pull request of a ticket, with auto-merge
  factory.py pr-head <pr>                     the head of an open pull request, for its checks; prints GitHub outputs
  factory.py plan                             what to do after the checks of a head; prints GitHub outputs
  factory.py inputs <reviewer> <dir>          write the inputs and the prompt of one reviewer
  factory.py conclude <results dir>           merge the results, post the comment and the `review` status
  factory.py fix-inputs <reason> <dir>        write the inputs and the prompt of a fix (ci|review|remove)
  factory.py fix-message <reason> <file>      print the commit message of a fix
  factory.py merge-wait <pr>                  wait for the merge of a pull request into its story branch
  factory.py update-inputs <story> <dir> [start|end]  merge the default branch into the story, on update/<head>;
                                              GitHub outputs
  factory.py update-merge                     merge the default branch again, after the setup, for the agent
  factory.py update-finish                    end that merge, and version the migrations of the story after the others
  factory.py update-pr <story>                open the pull request of the update into the story branch
  factory.py base-tour <base branch> <dir>    the screen tour of the base of a pull request, for the reviewers
  factory.py --self-test                      offline cases

Linear is only read: it says what to do, and GitHub what is done.
"""

import json
import sys
from pathlib import Path

from factory.github import stopped
from factory.pipeline import merge_wait, pr_head
from factory.review import conclude, fix_inputs, inputs, plan
from factory.review_rules import message
from factory.stories import start, story_final, story_plan
from factory.tests import self_test
from factory.tickets import ticket_inputs, ticket_pr
from factory.tour import base_tour
from factory.update import update_finish, update_inputs, update_merge, update_pr


def fix_message(reason, path):
    answers = json.loads(Path(path).read_text()) if Path(path).exists() else None
    print(message(reason, answers), end="")


COMMANDS = {
    "start": start,
    "story-plan": story_plan,
    "story-final": story_final,
    "ticket-inputs": ticket_inputs,
    "ticket-pr": ticket_pr,
    "pr-head": pr_head,
    "plan": plan,
    "inputs": inputs,
    "conclude": conclude,
    "fix-inputs": fix_inputs,
    "fix-message": fix_message,
    "merge-wait": merge_wait,
    "update-inputs": update_inputs,
    "update-merge": update_merge,
    "update-finish": update_finish,
    "update-pr": update_pr,
    "base-tour": base_tour,
    "--self-test": self_test,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    try:
        COMMANDS[sys.argv[1]](*sys.argv[2:])
    except SystemExit as e:
        if isinstance(e.code, str) and e.code.startswith("factory.py: "):
            stopped(e.code)
        raise
