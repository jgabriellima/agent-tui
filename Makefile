# Agent-TUI Release Management Makefile
# Handles versioning, release notes, and publishing automatically

.PHONY: help new-release publish test lint check clean install-dev

# Default target
help:
	@echo "Available commands:"
	@echo "  make new-release  - Create a new release with auto-generated notes"
	@echo "  make publish      - Build and publish to PyPI"
	@echo "  make test         - Run test suite"
	@echo "  make lint         - Run linter checks"
	@echo "  make check        - Run tests + lint before release"
	@echo "  make clean        - Clean build artifacts"
	@echo "  make install-dev  - Install dev dependencies"

# Install dev dependencies
install-dev:
	@echo "Installing dev dependencies..."
	uv pip install -e ".[dev]" openai

# Run tests
test:
	@echo "Running tests..."
	uv run pytest -v

# Run linter (if available)
lint:
	@echo "Running linter..."
	@which ruff >/dev/null 2>&1 && ruff check agent_tui/ || echo "ruff not installed, skipping"

# Pre-release checks
check: test lint
	@echo "All checks passed!"

# Clean build artifacts
clean:
	@echo "Cleaning build artifacts..."
	rm -rf build/ dist/ *.egg-info/ .pytest_cache/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true

# Get current version from pyproject.toml
CURRENT_VERSION := $(shell grep -E '^version = "' pyproject.toml | head -1 | cut -d'"' -f2)

# Determine next version based on commits
BUMP_TYPE := $(shell uv run python scripts/determine_bump.py 2>/dev/null || echo "patch")
NEXT_VERSION := $(shell uv run python scripts/bump_version.py $(CURRENT_VERSION) $(BUMP_TYPE) 2>/dev/null || echo "$(CURRENT_VERSION)")

# Create a new release
new-release: check
	@echo "========================================"
	@echo "Creating new release..."
	@echo "Current version: $(CURRENT_VERSION)"
	@echo "Bump type: $(BUMP_TYPE)"
	@echo "Next version: $(NEXT_VERSION)"
	@echo "========================================"
	@echo ""

	# Generate release notes
	@echo "Generating release notes with AI..."
	@mkdir -p releases
	@uv run python scripts/generate_release_notes.py > releases/v$(NEXT_VERSION).md
	@echo "Release notes saved to: releases/v$(NEXT_VERSION).md"
	@echo ""
	@cat releases/v$(NEXT_VERSION).md
	@echo ""

	# Update version in pyproject.toml
	@echo "Updating version to $(NEXT_VERSION)..."
	@sed -i 's/^version = "$(CURRENT_VERSION)"/version = "$(NEXT_VERSION)"/' pyproject.toml

	# Update __init__.py version
	@sed -i 's/__version__ = "$(CURRENT_VERSION)"/__version__ = "$(NEXT_VERSION)"/' agent_tui/__init__.py

	# Create git commit and tag
	@echo "Creating git commit and tag..."
	@git add pyproject.toml agent_tui/__init__.py releases/v$(NEXT_VERSION).md
	@git commit -m "release: v$(NEXT_VERSION)" || echo "Nothing to commit"
	@git tag -a v$(NEXT_VERSION) -m "Release v$(NEXT_VERSION)" || echo "Tag already exists"

	@echo ""
	@echo "========================================"
	@echo "Release v$(NEXT_VERSION) created!"
	@echo ""
	@echo "Next steps:"
	@echo "  1. Review: git show v$(NEXT_VERSION)"
	@echo "  2. Push: git push origin main --tags"
	@echo "  3. Publish: make publish"
	@echo "========================================"

# Build and publish to PyPI
publish: clean
	@echo "========================================"
	@echo "Building and publishing to PyPI..."
	@echo "========================================"
	@echo ""

	# Build distribution
	@echo "Building distribution packages..."
	uv build

	# Check the build
	@echo "Checking distribution..."
	uv run twine check dist/*

	# Publish (requires TWINE_USERNAME and TWINE_PASSWORD env vars or ~/.pypirc)
	@echo ""
	@echo "Publishing to PyPI..."
	@read -p "Are you sure you want to publish? (yes/no): " confirm && \
		if [ "$$confirm" = "yes" ]; then \
			uv run twine upload dist/*; \
		else \
			echo "Publish cancelled."; \
			exit 1; \
		fi

	@echo ""
	@echo "========================================"
	@echo "Published successfully!"
	@echo "========================================"

# Quick publish for CI (non-interactive)
publish-ci: clean
	@echo "Building and publishing to PyPI (CI mode)..."
	uv build
	uv run twine check dist/*
	uv run twine upload dist/*

# Version helpers (used internally)
.PHONY: version-current version-next

version-current:
	@echo "$(CURRENT_VERSION)"

version-next:
	@echo "$(NEXT_VERSION)"
