# Contributing to FilePulse-CLI 🦞

Thank you for your interest in contributing to FilePulse-CLI! This document provides guidelines for contributing.

## Development Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/gitstq/FilePulse-CLI.git
   cd FilePulse-CLI
   ```

2. **No dependencies required!** FilePulse-CLI is built with pure Python standard library.

3. **Run tests**
   ```bash
   python -m pytest tests/
   # or
   python -m unittest tests.test_filepulse
   ```

4. **Run locally**
   ```bash
   python -m filepulse search "your-query" --path /your/project
   ```

## Code Style

- Follow PEP 8 guidelines
- Use type hints where possible
- Add docstrings to all public functions and classes
- Keep functions focused and small
- Zero external dependencies policy — only use Python standard library

## Commit Messages

Follow the Angular commit convention:

- `feat: add new feature`
- `fix: fix a bug`
- `docs: update documentation`
- `refactor: code refactoring`
- `test: add or update tests`
- `chore: maintenance tasks`

## Pull Request Process

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/your-feature`)
3. Make your changes
4. Run tests to ensure nothing is broken
5. Commit with a descriptive message
6. Push to your fork (`git push origin feature/your-feature`)
7. Open a Pull Request

## Reporting Issues

When reporting issues, please include:

- **OS and version**
- **Python version**
- **FilePulse version** (`filepulse --version`)
- **Steps to reproduce**
- **Expected vs actual behavior**
- **Error messages or logs** (if any)

## Feature Requests

Feature requests are welcome! Please open an issue with:

- **Clear description** of the desired feature
- **Use case** — why would this be useful?
- **Proposed implementation** (optional)

## License

By contributing to FilePulse-CLI, you agree that your contributions will be licensed under the MIT License.
