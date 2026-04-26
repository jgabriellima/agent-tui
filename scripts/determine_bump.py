#!/usr/bin/env python3
"""Determine version bump type based on git commits since last tag."""

import re
import subprocess
import sys


def get_commits_since_last_tag():
    """Get commits since the last tag."""
    try:
        last_tag = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except subprocess.CalledProcessError:
        return None

    result = subprocess.run(
        ["git", "log", f"{last_tag}..HEAD", "--pretty=format:%s"],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip().split("\n") if result.stdout.strip() else []


def determine_bump(commits):
    """Determine bump type from conventional commits.

    Rules:
    - feat -> minor bump
    - fix, refactor, docs, style -> patch bump
    - BREAKING CHANGE in message -> major bump
    """
    has_breaking = False
    has_feat = False
    has_patch = False

    breaking_pattern = re.compile(r"BREAKING CHANGE|!:", re.IGNORECASE)

    for commit in commits:
        if not commit:
            continue

        # Check for breaking changes
        if breaking_pattern.search(commit):
            has_breaking = True
            break

        # Check commit type
        if commit.startswith("feat"):
            has_feat = True
        elif commit.startswith(("fix", "refactor", "docs", "style", "test", "chore")):
            has_patch = True

    if has_breaking:
        return "major"
    if has_feat:
        return "minor"
    return "patch"


def main():
    commits = get_commits_since_last_tag()
    if not commits:
        # No commits since last tag, default to patch
        print("patch")
        return

    bump = determine_bump(commits)
    print(bump)


if __name__ == "__main__":
    main()
