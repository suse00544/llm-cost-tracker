"""
CLI interface for llm-cost-tracker.

Commands:
    llm-cost report   - Show cost breakdown (daily/weekly/monthly)
    llm-cost export   - Export data to CSV or JSON
    llm-cost budget   - Set or view monthly budget
    llm-cost status   - Quick summary of current month
    llm-cost reset    - Clear all tracking data
"""

import csv
import io
import json
import sys
from datetime import datetime, timedelta, timezone

import click

from .db import (
    get_connection,
    aggregate_costs,
    query_calls,
    get_budget,
    set_budget,
    get_total_cost_this_month,
    reset_db,
)


@click.group()
@click.version_option()
def cli():
    """Track and analyze your LLM API costs."""
    pass


@cli.command()
@click.option(
    "--period",
    type=click.Choice(["day", "week", "month", "all"]),
    default="month",
    help="Time period for the report.",
)
@click.option(
    "--group-by",
    type=click.Choice(["date", "model", "provider"]),
    default="date",
    help="How to group the results.",
)
@click.option("--provider", default=None, help="Filter by provider (openai, anthropic, google).")
@click.option("--model", default=None, help="Filter by model name.")
def report(period: str, group_by: str, provider: str, model: str):
    """Show a cost breakdown report."""
    conn = get_connection()

    start_date = _get_start_date(period)
    end_date = None

    results = aggregate_costs(
        conn,
        group_by=group_by,
        start_date=start_date,
        end_date=end_date,
    )

    if not results:
        click.echo("No data found for the selected period.")
        return

    # Header
    click.echo()
    click.echo(f"  LLM Cost Report ({period})")
    click.echo(f"  {'=' * 50}")
    click.echo()

    # Table header
    click.echo(f"  {'Label':<30} {'Calls':>6} {'Input':>10} {'Output':>10} {'Cost':>10}")
    click.echo(f"  {'-' * 30} {'-' * 6} {'-' * 10} {'-' * 10} {'-' * 10}")

    total_cost = 0.0
    total_calls = 0
    total_input = 0
    total_output = 0

    for row in results:
        label = row["label"] or "unknown"
        calls = row["call_count"]
        input_tok = row["total_input_tokens"] or 0
        output_tok = row["total_output_tokens"] or 0
        cost = row["total_cost"] or 0.0

        total_cost += cost
        total_calls += calls
        total_input += input_tok
        total_output += output_tok

        click.echo(
            f"  {label:<30} {calls:>6} {_fmt_tokens(input_tok):>10} "
            f"{_fmt_tokens(output_tok):>10} {_fmt_cost(cost):>10}"
        )

    click.echo(f"  {'-' * 30} {'-' * 6} {'-' * 10} {'-' * 10} {'-' * 10}")
    click.echo(
        f"  {'TOTAL':<30} {total_calls:>6} {_fmt_tokens(total_input):>10} "
        f"{_fmt_tokens(total_output):>10} {_fmt_cost(total_cost):>10}"
    )
    click.echo()

    # Budget info
    budget = get_budget(conn)
    if budget and budget.get("monthly_limit_usd"):
        month_total = get_total_cost_this_month(conn)
        limit = budget["monthly_limit_usd"]
        pct = (month_total / limit * 100) if limit > 0 else 0
        click.echo(f"  Budget: {_fmt_cost(month_total)} / {_fmt_cost(limit)} ({pct:.1f}%)")
        click.echo()

    conn.close()


@cli.command()
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["csv", "json"]),
    default="csv",
    help="Export format.",
)
@click.option("--output", "-o", default=None, help="Output file path. Defaults to stdout.")
@click.option("--period", type=click.Choice(["day", "week", "month", "all"]), default="all")
def export(fmt: str, output: str, period: str):
    """Export tracking data to CSV or JSON."""
    conn = get_connection()
    start_date = _get_start_date(period)

    rows = query_calls(conn, start_date=start_date)

    if not rows:
        click.echo("No data to export.", err=True)
        return

    records = [dict(row) for row in rows]

    if fmt == "json":
        content = json.dumps(records, indent=2, default=str)
    else:
        buf = io.StringIO()
        if records:
            writer = csv.DictWriter(buf, fieldnames=records[0].keys())
            writer.writeheader()
            writer.writerows(records)
        content = buf.getvalue()

    if output:
        with open(output, "w") as f:
            f.write(content)
        click.echo(f"Exported {len(records)} records to {output}")
    else:
        click.echo(content)

    conn.close()


@cli.command()
@click.option("--set", "limit", type=float, default=None, help="Set monthly budget limit in USD.")
@click.option("--threshold", type=float, default=0.8, help="Alert threshold (0.0-1.0, default 0.8).")
@click.option("--clear", is_flag=True, help="Remove budget limit.")
def budget(limit: float, threshold: float, clear: bool):
    """View or set monthly budget."""
    conn = get_connection()

    if clear:
        conn.execute("DELETE FROM budget WHERE id = 1")
        conn.commit()
        click.echo("Budget cleared.")
        conn.close()
        return

    if limit is not None:
        set_budget(conn, limit, threshold)
        click.echo(f"Monthly budget set to ${limit:.2f} (alert at {threshold*100:.0f}%)")
    else:
        budget_info = get_budget(conn)
        if budget_info and budget_info.get("monthly_limit_usd"):
            month_total = get_total_cost_this_month(conn)
            limit_val = budget_info["monthly_limit_usd"]
            thresh = budget_info.get("alert_threshold", 0.8)
            pct = (month_total / limit_val * 100) if limit_val > 0 else 0

            click.echo()
            click.echo(f"  Monthly budget:  ${limit_val:.2f}")
            click.echo(f"  Alert threshold: {thresh*100:.0f}%")
            click.echo(f"  Spent this month: {_fmt_cost(month_total)} ({pct:.1f}%)")
            click.echo(f"  Remaining:       {_fmt_cost(max(0, limit_val - month_total))}")
            click.echo()
        else:
            click.echo("No budget set. Use --set to configure: llm-cost budget --set 50")

    conn.close()


@cli.command()
def status():
    """Show a quick summary of current month spending."""
    conn = get_connection()

    month_total = get_total_cost_this_month(conn)
    now = datetime.now(timezone.utc)
    start = f"{now.year}-{now.month:02d}-01"

    rows = conn.execute(
        """
        SELECT provider, model, COUNT(*) as calls,
               SUM(input_tokens) as input_tok,
               SUM(output_tokens) as output_tok,
               SUM(cost_usd) as cost
        FROM calls WHERE timestamp >= ?
        GROUP BY provider, model
        ORDER BY cost DESC
        """,
        (start,),
    ).fetchall()

    click.echo()
    click.echo(f"  LLM Cost Status - {now.strftime('%B %Y')}")
    click.echo(f"  {'=' * 40}")
    click.echo()

    if not rows:
        click.echo("  No API calls tracked this month.")
        click.echo()
        return

    click.echo(f"  Total spent: {_fmt_cost(month_total)}")
    click.echo()
    click.echo(f"  {'Provider':<12} {'Model':<28} {'Calls':>6} {'Cost':>10}")
    click.echo(f"  {'-'*12} {'-'*28} {'-'*6} {'-'*10}")

    for row in rows:
        click.echo(
            f"  {row['provider']:<12} {row['model']:<28} {row['calls']:>6} "
            f"{_fmt_cost(row['cost'] or 0):>10}"
        )

    click.echo()

    budget_info = get_budget(conn)
    if budget_info and budget_info.get("monthly_limit_usd"):
        limit_val = budget_info["monthly_limit_usd"]
        pct = (month_total / limit_val * 100) if limit_val > 0 else 0
        click.echo(f"  Budget: {_fmt_cost(month_total)} / ${limit_val:.2f} ({pct:.1f}%)")
        click.echo()

    conn.close()


@cli.command()
@click.argument("prompt_text")
@click.option("--tokens", "-t", type=int, default=1000, help="Estimated output tokens.")
@click.option("--input-tokens", "-i", type=int, default=500, help="Estimated input tokens.")
def compare(prompt_text: str, tokens: int, input_tokens: int):
    """Compare estimated costs across models for a given prompt."""
    from .pricing import PRICING

    click.echo()
    click.echo(f"  Cost Comparison ({input_tokens} in / {tokens} out tokens)")
    click.echo(f"  {'=' * 55}")
    click.echo()
    click.echo(f"  {'Model':<35} {'Input':>8} {'Output':>8} {'Total':>10}")
    click.echo(f"  {'-'*35} {'-'*8} {'-'*8} {'-'*10}")

    rows = []
    for model, prices in PRICING.items():
        in_cost = input_tokens * prices["input"] / 1_000_000
        out_cost = tokens * prices["output"] / 1_000_000
        total = in_cost + out_cost
        rows.append((model, in_cost, out_cost, total))

    rows.sort(key=lambda x: x[3])

    for model, in_cost, out_cost, total in rows:
        click.echo(
            f"  {model:<35} {_fmt_cost(in_cost):>8} {_fmt_cost(out_cost):>8} {_fmt_cost(total):>10}"
        )

    click.echo()
    cheapest = rows[0]
    most_expensive = rows[-1]
    click.echo(f"  Cheapest: {cheapest[0]} ({_fmt_cost(cheapest[3])})")
    click.echo(f"  Most expensive: {most_expensive[0]} ({_fmt_cost(most_expensive[3])})")
    click.echo(f"  Ratio: {most_expensive[3]/cheapest[3]:.0f}x difference")
    click.echo()


@cli.command()
@click.confirmation_option(prompt="This will delete ALL tracking data. Are you sure?")
def reset():
    """Clear all tracking data."""
    conn = get_connection()
    reset_db(conn)
    click.echo("All tracking data has been cleared.")
    conn.close()


# --- Helpers ---


def _get_start_date(period: str) -> str | None:
    """Convert period name to start date string."""
    now = datetime.now(timezone.utc)
    if period == "day":
        return now.strftime("%Y-%m-%d")
    elif period == "week":
        start = now - timedelta(days=7)
        return start.strftime("%Y-%m-%d")
    elif period == "month":
        return f"{now.year}-{now.month:02d}-01"
    else:  # "all"
        return None


def _fmt_cost(cost: float) -> str:
    """Format cost for display."""
    if cost < 0.01:
        return f"${cost:.6f}"
    elif cost < 1.0:
        return f"${cost:.4f}"
    else:
        return f"${cost:.2f}"


def _fmt_tokens(tokens: int) -> str:
    """Format token counts for display."""
    if tokens >= 1_000_000:
        return f"{tokens/1_000_000:.1f}M"
    elif tokens >= 1_000:
        return f"{tokens/1_000:.1f}K"
    else:
        return str(tokens)


if __name__ == "__main__":
    cli()
