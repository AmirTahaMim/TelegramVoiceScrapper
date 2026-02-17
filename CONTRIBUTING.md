# Contributing to Telegram Voice Scraper

Thank you for considering contributing to this project. This document outlines the guidelines and standards for contributing.

---

## Table of Contents

- [Development Philosophy](#development-philosophy)
- [Getting Started](#getting-started)
- [Code Style](#code-style)
- [Commit Guidelines](#commit-guidelines)
- [Branching Strategy](#branching-strategy)
- [Pull Request Process](#pull-request-process)
- [Testing](#testing)
- [Issue Reporting](#issue-reporting)
- [Security Disclosures](#security-disclosures)
- [Code Review Standards](#code-review-standards)

---

## Development Philosophy

This project follows these principles:

1. **Simplicity over complexity** — Prefer straightforward solutions
2. **Reliability over features** — Resume support and error handling are critical
3. **Memory efficiency** — Must handle 100k+ message channels
4. **Cross-platform compatibility** — Works on Windows, macOS, and Linux
5. **Minimal dependencies** — Only add dependencies when necessary
6. **Type safety** — Use type hints throughout

---

## Getting Started

### Prerequisites

- Python 3.9 or higher
- Git
- Telegram API credentials (for testing)

### Local Development Setup

```bash
# 1. Fork and clone the repository
git clone https://github.com/YOUR_USERNAME/TelegramVoiceScrapper.git
cd TelegramVoiceScrapper

# 2. Create a virtual environment
python -m venv venv
source venv/bin/activate  # Linux/macOS
# or
venv\Scripts\activate     # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Install development dependencies (when available)
pip install -r requirements-dev.txt  # If exists

# 5. Set up environment
cp .env.example .env
# Edit .env with your test credentials

# 6. Verify setup
python voice_scraper.py
```

---

## Code Style

### Python Standards

- **PEP 8** compliance
- **Type hints** on all function signatures
- **Docstrings** for all public classes and methods (Google style)
- **Line length**: 88 characters (Black formatter default)

### Formatting Tools (Recommended)

```bash
# Install formatters
pip install black isort

# Format code
black voice_scraper.py
isort voice_scraper.py
```

### Linting (Recommended)

```bash
# Install linters
pip install flake8 mypy

# Run linters
flake8 voice_scraper.py
mypy voice_scraper.py
```

### Style Examples

**Functions:**
```python
async def download_voice_message(
    self,
    message: Message,
    filepath: Path,
) -> bool:
    """
    Download a voice message with retry logic.

    Args:
        message: Telegram message containing voice.
        filepath: Target file path.

    Returns:
        True if download successful, False otherwise.
    """
```

**Classes:**
```python
@dataclass
class Config:
    """
    Configuration container loaded from environment variables.

    Attributes:
        api_id: Telegram API ID from my.telegram.org
        api_hash: Telegram API Hash from my.telegram.org
    """
    api_id: int
    api_hash: str
```

### Naming Conventions

| Type | Convention | Example |
|------|------------|---------|
| Classes | PascalCase | `VoiceScraper` |
| Functions | snake_case | `download_voice_message` |
| Constants | UPPER_SNAKE | `CHANNEL_ID` |
| Private methods | _prefix | `_process_message` |
| Type hints | Use `typing` module | `Optional[TelegramClient]` |

---

## Commit Guidelines

### Commit Message Format

```
<type>: <short description>

<optional body>

<optional footer>
```

### Types

| Type | Description |
|------|-------------|
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation changes |
| `style` | Code style (formatting, no logic change) |
| `refactor` | Code restructuring (no feature change) |
| `perf` | Performance improvement |
| `test` | Adding or updating tests |
| `chore` | Maintenance tasks |

### Examples

```
feat: add date range filtering for downloads

fix: handle FileReferenceExpiredError during download

docs: add troubleshooting section to README

refactor: extract filename generation to separate method

perf: use set instead of list for downloaded ID tracking
```

### Rules

- Use imperative mood ("add" not "added")
- First line under 72 characters
- Reference issues when applicable: `Fixes #123`
- One logical change per commit

---

## Branching Strategy

### Branch Naming

```
<type>/<short-description>
```

Examples:
- `feat/date-filtering`
- `fix/floodwait-handling`
- `docs/installation-guide`

### Workflow

1. `main` — Stable, production-ready code
2. Feature branches — Created from `main`, merged via PR
3. No direct commits to `main`

```bash
# Create feature branch
git checkout main
git pull origin main
git checkout -b feat/your-feature

# Work on feature
git add .
git commit -m "feat: your feature description"

# Push and create PR
git push origin feat/your-feature
```

---

## Pull Request Process

### Before Submitting

- [ ] Code follows style guidelines
- [ ] All existing functionality still works
- [ ] Type hints added for new code
- [ ] Docstrings added for new public methods
- [ ] No sensitive data in commits (API keys, session files)
- [ ] Tested manually with a real Telegram channel
- [ ] Updated README if adding features

### PR Template

```markdown
## Description
Brief description of changes.

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Documentation
- [ ] Refactoring

## Testing
Describe how you tested this change.

## Checklist
- [ ] Code follows project style
- [ ] Self-reviewed my code
- [ ] Added type hints
- [ ] Updated documentation
```

### Review Turnaround

- PRs are typically reviewed within 1 week
- Small fixes may be merged faster
- Large features may require discussion

---

## Testing

### Current State

The project does not currently have automated tests.

### Recommended Testing Strategy

When adding tests, follow this structure:

```
tests/
├── __init__.py
├── test_file_manager.py
├── test_voice_scraper.py
├── test_config.py
└── conftest.py  # pytest fixtures
```

### Test Framework

```bash
pip install pytest pytest-asyncio
```

### Example Test

```python
import pytest
from pathlib import Path
from datetime import datetime
from voice_scraper import FileManager

class TestFileManager:
    def test_generate_filename(self, tmp_path: Path):
        fm = FileManager(tmp_path)
        date = datetime(2024, 1, 25, 14, 32, 18)

        result = fm.generate_filename(12345, date)

        assert result == "12345_2024-01-25_14-32-18.ogg"

    def test_scan_existing_files(self, tmp_path: Path):
        # Create a test file
        test_file = tmp_path / "12345_2024-01-25_14-32-18.ogg"
        test_file.write_bytes(b"x" * 200)  # Above MIN_VALID_SIZE

        fm = FileManager(tmp_path)
        result = fm.scan_existing_files()

        assert 12345 in result
```

### Running Tests

```bash
pytest tests/ -v
pytest tests/ -v --cov=voice_scraper  # With coverage
```

---

## Issue Reporting

### Bug Reports

Use this template:

```markdown
**Describe the bug**
Clear description of the issue.

**To Reproduce**
1. Set CHANNEL_ID to '...'
2. Run script
3. See error

**Expected behavior**
What should happen.

**Environment**
- OS: [e.g., Windows 11, Ubuntu 22.04]
- Python version: [e.g., 3.11.4]
- Telethon version: [e.g., 1.36.0]

**Logs**
```
Paste relevant log output
```

**Additional context**
Any other information.
```

### Feature Requests

```markdown
**Is this related to a problem?**
Description of the problem.

**Describe the solution**
What you want to happen.

**Alternatives considered**
Other solutions you've thought about.

**Additional context**
Any other information.
```

---

## Security Disclosures

### Reporting Security Issues

**Do not open public issues for security vulnerabilities.**

Instead:
1. Email the maintainer directly (if contact available)
2. Or open a private security advisory on GitHub

### What to Include

- Description of the vulnerability
- Steps to reproduce
- Potential impact
- Suggested fix (if any)

### Response Timeline

- Acknowledgment within 48 hours
- Initial assessment within 1 week
- Fix timeline depends on severity

### Scope

Security issues include:
- Credential exposure
- Session token leakage
- Path traversal vulnerabilities
- Remote code execution
- Denial of service

---

## Code Review Standards

### What Reviewers Check

1. **Correctness** — Does the code do what it claims?
2. **Error handling** — Are edge cases covered?
3. **Performance** — No memory leaks, efficient algorithms
4. **Style** — Follows project conventions
5. **Documentation** — Adequate docstrings and comments
6. **Security** — No credential exposure, safe file operations
7. **Testing** — Manual or automated verification

### Review Comments

- Be constructive and specific
- Explain *why*, not just *what*
- Suggest alternatives when requesting changes
- Approve when satisfied, even with minor nits

### Merging

- Squash commits for cleaner history
- Ensure CI passes (when implemented)
- Delete branch after merge

---

## Questions?

Open a GitHub issue with the `question` label for any clarifications.

---

Thank you for contributing!
