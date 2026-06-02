# llm-cost-tracker

[![PyPI version](https://img.shields.io/pypi/v/llm-cost-tracker.svg)](https://pypi.org/project/llm-cost-tracker/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)

**A lightweight CLI + Python middleware that tracks all your LLM API calls' token usage and costs in a local SQLite database.**

---

## Why?

If you use LLM APIs across multiple projects, you know the pain:

- OpenAI, Anthropic, and Google each have their own billing dashboards
- There's no unified view of what you're actually spending
- It's impossible to tell which *project* or *session* is eating your budget
- You only realize you've overspent when the invoice arrives

**llm-cost-tracker** solves this by intercepting every API call at the client level and logging it locally. Zero cloud dependencies. One command to see where your money goes.

---

## Quick Start

```bash
pip install llm-cost-tracker
```

```python
import openai
from llm_cost_tracker import wrap_openai

client = wrap_openai(openai.OpenAI())
response = client.chat.completions.create(
    model="gpt-4o",
    messages=[{"role": "user", "content": "Hello!"}]
)
# That's it. Cost is tracked automatically.
```

```bash
llm-cost report
```

---

## Features

- **Drop-in wrappers** for OpenAI, Anthropic, and Google Gemini clients
- **Automatic cost calculation** using built-in pricing tables
- **Local SQLite storage** - your data never leaves your machine
- **CLI dashboard** with daily/weekly/monthly breakdowns
- **Budget alerts** - get warned before you overspend
- **Export to CSV/JSON** for spreadsheets or custom analysis
- **Session tracking** - tag calls by project or experiment
- **Prefix matching** - handles versioned model names (e.g., `gpt-4o-2024-08-06`)
- **Zero config** - works immediately after install

---

## Installation

```bash
# Basic install (CLI + manual tracking)
pip install llm-cost-tracker

# With provider support
pip install llm-cost-tracker[openai]       # OpenAI wrapper
pip install llm-cost-tracker[anthropic]    # Anthropic wrapper
pip install llm-cost-tracker[google]       # Google Gemini wrapper
pip install llm-cost-tracker[all]          # All providers
```

---

## Usage

### Python Wrappers

#### OpenAI

```python
import openai
from llm_cost_tracker import wrap_openai

client = wrap_openai(openai.OpenAI())

response = client.chat.completions.create(
    model="gpt-4o",
    messages=[{"role": "user", "content": "Explain quantum computing in 3 sentences."}]
)
# Automatically tracked: model, tokens, cost, timestamp
```

#### Anthropic

```python
import anthropic
from llm_cost_tracker import wrap_anthropic

client = wrap_anthropic(anthropic.Anthropic())

response = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    messages=[{"role": "user", "content": "What is the meaning of life?"}]
)
```

#### Google Gemini

```python
import google.generativeai as genai
from llm_cost_tracker.wrappers import wrap_google

model = wrap_google(genai.GenerativeModel("gemini-2.5-pro"))
response = model.generate_content("Write a haiku about programming.")
```

#### Manual Tracking

```python
from llm_cost_tracker import track_call

# Track calls from any provider manually
track_call(
    provider="openai",
    model="gpt-4o",
    input_tokens=150,
    output_tokens=89,
)
```

#### Session Tracking

```python
from llm_cost_tracker import get_tracker

# Tag all calls with a session/project ID
tracker = get_tracker(session_id="my-research-project")
tracker.track("anthropic", "claude-sonnet-4", input_tokens=500, output_tokens=200)
```

---

### CLI Commands

#### `llm-cost report` - View cost breakdown

```bash
# Monthly report grouped by date (default)
llm-cost report

# Weekly report grouped by model
llm-cost report --period week --group-by model

# Filter by provider
llm-cost report --period month --group-by provider
```

Example output:

```
  LLM Cost Report (month)
  ==================================================

  Label                           Calls      Input     Output       Cost
  ------------------------------ ------ ---------- ---------- ----------
  2026-06-01                         12      45.2K      12.8K   $0.1532
  2026-06-02                          8      23.1K       8.4K   $0.0891
  ------------------------------ ------ ---------- ---------- ----------
  TOTAL                              20      68.3K      21.2K   $0.2423
```

#### `llm-cost status` - Quick monthly summary

```bash
llm-cost status
```

```
  LLM Cost Status - June 2026
  ========================================

  Total spent: $0.2423

  Provider     Model                         Calls       Cost
  ------------ ---------------------------- ------ ----------
  openai       gpt-4o                           12   $0.1532
  anthropic    claude-sonnet-4                   8   $0.0891

  Budget: $0.2423 / $50.00 (0.5%)
```

#### `llm-cost budget` - Set spending limits

```bash
# Set a $50/month budget (alert at 80% by default)
llm-cost budget --set 50

# Custom alert threshold
llm-cost budget --set 100 --threshold 0.9

# View current budget
llm-cost budget

# Clear budget
llm-cost budget --clear
```

#### `llm-cost export` - Export data

```bash
# Export as CSV
llm-cost export --format csv -o costs.csv

# Export as JSON
llm-cost export --format json -o costs.json

# Export just this week to stdout
llm-cost export --period week --format json
```

#### `llm-cost reset` - Clear all data

```bash
llm-cost reset
# Prompts for confirmation before deleting
```

---

## Supported Models & Pricing

| Provider | Model | Input ($/1M tokens) | Output ($/1M tokens) |
|----------|-------|--------------------:|---------------------:|
| OpenAI | gpt-4.1 | $2.00 | $8.00 |
| OpenAI | gpt-4.1-mini | $0.40 | $1.60 |
| OpenAI | gpt-4.1-nano | $0.10 | $0.40 |
| OpenAI | gpt-4o | $2.50 | $10.00 |
| OpenAI | gpt-4o-mini | $0.15 | $0.60 |
| OpenAI | o3 | $2.00 | $8.00 |
| OpenAI | o4-mini | $1.10 | $4.40 |
| Anthropic | claude-opus-4 | $15.00 | $75.00 |
| Anthropic | claude-sonnet-4 | $3.00 | $15.00 |
| Anthropic | claude-3-5-haiku | $0.80 | $4.00 |
| Google | gemini-2.5-pro | $1.25 | $10.00 |
| Google | gemini-2.5-flash | $0.15 | $0.60 |
| Google | gemini-2.0-flash | $0.10 | $0.40 |

Full list available via `from llm_cost_tracker.pricing import list_models`.

---

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `LLM_COST_DB` | Path to SQLite database | `~/.llm-costs/costs.db` |

### Database Location

By default, data is stored at `~/.llm-costs/costs.db`. Override with:

```bash
export LLM_COST_DB="/path/to/my/costs.db"
```

---

## How It Works

1. **Wrap** your LLM client with a one-line call
2. The wrapper **intercepts** the API response after each call
3. It **extracts** token counts from the response's `usage` field
4. It **calculates** cost using the built-in pricing table
5. It **stores** the record in a local SQLite database
6. The **CLI** reads from that same database to generate reports

No network calls. No external services. No API keys needed for tracking.

---

## Contributing

Contributions are welcome! Here's how:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/add-cohere-support`)
3. Make your changes
4. Run tests: `pip install -e ".[dev]" && pytest`
5. Submit a Pull Request

### Updating Pricing

Pricing lives in `src/llm_cost_tracker/pricing.py` as a simple Python dict. To add or update prices:

1. Edit the relevant `*_PRICING` dict
2. Add a test in `tests/test_tracker.py`
3. Submit a PR with a link to the official pricing page

---

## Roadmap

- [ ] Async wrapper support (openai async client, anthropic async)
- [ ] Streaming token counting
- [ ] `llm-cost dashboard` - TUI with live updates (using `rich`)
- [ ] Plugin system for custom providers (Cohere, Mistral, Together AI)
- [ ] Automatic pricing updates from provider APIs
- [ ] Per-project cost attribution via config files
- [ ] GitHub Action for CI cost reporting
- [ ] Cost anomaly detection and alerts

---

## License

MIT - see [LICENSE](LICENSE) for details.
