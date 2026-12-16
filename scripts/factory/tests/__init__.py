"""Offline cases of the factory: `factory.py --self-test`. Each module gives `cases(check)`."""
import sys

from . import pipeline, review, review_inputs, stories, tour, update


def self_test():
    fails = []

    def check(name, got, expected):
        if got != expected:
            fails.append(name)
            print(f"FAIL {name}: got {got!r}, expected {expected!r}")

    for module in (review, stories, review_inputs, update, pipeline, tour):
        module.cases(check)
    if fails:
        sys.exit(f"factory self-test: {len(fails)} failure(s)")
    print("factory self-test: all cases pass")
