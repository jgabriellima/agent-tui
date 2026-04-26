#!/usr/bin/env python3
"""Generate release notes using OpenAI API based on git history."""

import os
import re
import subprocess
import sys
from pathlib import Path


def get_git_log_since_last_tag():
    """Get commits since the last tag."""
    try:
        # Get the last tag
        last_tag = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except subprocess.CalledProcessError:
        last_tag = None

    # Get commits since last tag or all commits
    if last_tag:
        cmd = ["git", "log", f"{last_tag}..HEAD", "--pretty=format:%s"]
    else:
        cmd = ["git", "log", "--pretty=format:%s"]

    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return result.stdout.strip().split("\n") if result.stdout.strip() else []


def categorize_commits(commits):
    """Categorize commits by conventional commit type."""
    categories = {
        "feat": [],
        "fix": [],
        "docs": [],
        "style": [],
        "refactor": [],
        "test": [],
        "chore": [],
        "other": [],
    }

    for commit in commits:
        if not commit:
            continue
        match = re.match(r"^(\w+)(?:\(.+\))?:\s*(.+)$", commit)
        if match:
            commit_type, message = match.groups()
            if commit_type in categories:
                categories[commit_type].append(message)
            else:
                categories["other"].append(message)
        else:
            categories["other"].append(commit)

    return categories


def determine_version_bump(commits):
    """Determine version bump type based on commits."""
    for commit in commits:
        if commit.startswith("feat"):
            return "minor"
        if commit.startswith("fix") or commit.startswith("refactor"):
            return "patch"
    return "patch"


def generate_ai_summary(commits, categories, api_key):
    """Generate AI summary using OpenAI."""
    try:
        import openai
    except ImportError:
        return "Install 'openai' package for AI-generated summaries."

    client = openai.OpenAI(api_key=api_key)

    # Build prompt
    commit_list = "\n".join(f"- {c}" for c in commits if c)
    prompt = f"""You are a technical writer creating release notes for a Python library.

Based on the following git commits, write a concise but informative release summary.
Highlight the main changes and improvements. Write in a professional tone.

Commits:
{commit_list}

Categorized changes:
- Features: {', '.join(categories['feat']) or 'None'}
- Fixes: {', '.join(categories['fix']) or 'None'}
- Documentation: {', '.join(categories['docs']) or 'None'}
- Refactoring: {', '.join(categories['refactor']) or 'None'}

Provide a 2-3 paragraph summary suitable for release notes:"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful assistant that writes clear, professional release notes for software projects."
                },
                {"role": "user", "content": prompt}
            ],
            max_tokens=500,
            temperature=0.7,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"AI summary generation failed: {e}"


def main():
    # Load API key from .env
    env_path = Path(__file__).parent.parent / ".env"
    api_key = None
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                if line.startswith("OPENAI_API_KEY="):
                    api_key = line.strip().split("=", 1)[1]
                    break

    if not api_key:
        api_key = os.environ.get("OPENAI_API_KEY")

    # Get commits
    commits = get_git_log_since_last_tag()
    if not commits or commits == ['']:
        print("No commits since last tag.", file=sys.stderr)
        sys.exit(1)

    # Categorize
    categories = categorize_commits(commits)
    bump_type = determine_version_bump(commits)

    # Generate summary
    if api_key:
        ai_summary = generate_ai_summary(commits, categories, api_key)
    else:
        ai_summary = "Set OPENAI_API_KEY in .env for AI-generated summaries."

    # Output
    output = f"""## Release Summary

{ai_summary}

## Changes

### ✨ Features
{chr(10).join(f"- {c}" for c in categories['feat']) or "- No new features"}

### 🐛 Bug Fixes
{chr(10).join(f"- {c}" for c in categories['fix']) or "- No bug fixes"}

### 📚 Documentation
{chr(10).join(f"- {c}" for c in categories['docs']) or "- No documentation changes"}

### 🔧 Refactoring
{chr(10).join(f"- {c}" for c in categories['refactor']) or "- No refactoring"}

### Other Changes
{chr(10).join(f"- {c}" for c in categories['other']) or "- No other changes"}

## Version Bump
**{bump_type}**
"""

    print(output)


if __name__ == "__main__":
    main()
