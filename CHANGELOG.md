# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org). One version covers the whole repository, with a section per module.

## 0.1.0 (2026-12-22)

### rageval

- Seven checks and a completeness check for the answers of an AI assistant, with golden datasets in YAML or CSV
- Release gate, comparison of two runs, and reports as a web page, JSON or Markdown
- Pages in the browser app to evaluate answers, compare two runs and build a dataset
- Command line, collector for live HTTP endpoints, and an optional judge that uses the Claude API
- GitHub Action

### Site

- Start page, privacy page and design system in light and dark
- Browser app with a self-hosted, verified Python runtime under a strict Content Security Policy
- Saved work in the browser, with export, import and "Delete all my data"
