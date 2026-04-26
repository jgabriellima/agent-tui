# Private Directory

This directory is for local, non-versioned content. Everything here is ignored by git.

## Structure

```
private/
├── notes/          # Personal notes, research, ideas
├── scratch/        # Temporary files, experiments, quick tests
├── drafts/         # Work in progress, draft documents
├── local-config/   # Local configuration overrides
└── README.md       # This file (versioned for documentation)
```

## Usage Guidelines

### notes/
- Architecture decisions you're considering
- Meeting notes
- Research on libraries or approaches
- Brainstorming ideas

### scratch/
- Quick experiments
- Temporary scripts
- Debugging output
- Anything disposable

### drafts/
- Documentation drafts
- Design documents in progress
- Proposal drafts
- Release notes being written

### local-config/
- IDE settings specific to your machine
- Local environment overrides
- Personal aliases or shortcuts

## Important Rules

1. **Never commit credentials** — use `.env` files at project root instead
2. **Keep it organized** — use the subdirectories, don't dump everything at root
3. **Clean periodically** — scratch/ and drafts/ should be cleaned regularly
4. **No sensitive data** — this directory is for convenience, not security

## Example

```bash
# Add a quick note
private/notes/tui-ideas.md

# Experiment with a new feature
private/scratch/test-completer.py

# Draft a blog post about the library
private/drafts/introducing-agent-tui.md
```

---

**Note:** This directory and its contents (except this README) are ignored by git.
