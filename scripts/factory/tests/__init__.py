"""Offline cases of the factory: `factory.py --self-test`. Each module gives `cases(check)`."""
import sys

from . import coderabbit, review, review_inputs, stories


def self_test():
    fails = []

    def check(name, got, expected):
        if got != expected:
            fails.append(name)
            print(f"FAIL {name}: got {got!r}, expected {expected!r}")

    for module in (review, stories, coderabbit, review_inputs):
        module.cases(check)
    if fails:
        sys.exit(f"factory self-test: {len(fails)} failure(s)")
    print("factory self-test: all cases pass")
