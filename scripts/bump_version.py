#!/usr/bin/env python3
"""Bump version number based on type (major, minor, patch)."""

import sys


def bump_version(current: str, bump_type: str) -> str:
    """Bump a semantic version string.

    Args:
        current: Current version (e.g., "0.1.0")
        bump_type: One of "major", "minor", "patch"

    Returns:
        New version string
    """
    # Parse version
    parts = current.split(".")
    if len(parts) < 2:
        parts = ["0", "0", "0"]
    if len(parts) == 2:
        parts.append("0")

    try:
        major = int(parts[0])
        minor = int(parts[1])
        patch = int(parts[2])
    except ValueError:
        print(f"Invalid version format: {current}", file=sys.stderr)
        return current

    # Bump version
    if bump_type == "major":
        major += 1
        minor = 0
        patch = 0
    elif bump_type == "minor":
        minor += 1
        patch = 0
    else:  # patch
        patch += 1

    return f"{major}.{minor}.{patch}"


def main():
    if len(sys.argv) < 3:
        print("Usage: bump_version.py <current_version> <bump_type>", file=sys.stderr)
        print("Example: bump_version.py 0.1.0 minor", file=sys.stderr)
        sys.exit(1)

    current = sys.argv[1]
    bump_type = sys.argv[2]

    new_version = bump_version(current, bump_type)
    print(new_version)


if __name__ == "__main__":
    main()
