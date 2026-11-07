"""Tests for CLI."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from monteplan.cli.main import cli
from monteplan.config.defaults import default_market, default_policies, default_sim_config
from monteplan.config.schema import AccountConfig, PlanConfig
from monteplan.io.serialize import dump_config


class TestCLI:
    def test_version(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["--version"])
        assert result.exit_code == 0
        assert "0.8.0" in result.output

    def test_run_defaults(self) -> None:
        """Run with defaults and small path count."""
        runner = CliRunner()
        result = runner.invoke(cli, ["run", "--paths", "100", "--seed", "42"])
        assert result.exit_code == 0
        assert "Success probability" in result.output

    def test_run_with_config(self, tmp_path: Path) -> None:
        """Run with a config file."""
        golden = Path(__file__).parent / "golden" / "basic_retirement.json"
        runner = CliRunner()
        output_file = tmp_path / "results.json"
        result = runner.invoke(
            cli,
            ["run", "--config", str(golden), "--output", str(output_file), "--paths", "100"],
        )
        assert result.exit_code == 0
        assert output_file.exists()
        assert "Success probability" in result.output

    def test_run_output_file(self, tmp_path: Path) -> None:
        """Results should be written to output file."""
        output_file = tmp_path / "out.json"
        runner = CliRunner()
        result = runner.invoke(
            cli,
            ["run", "--paths", "50", "--seed", "1", "--output", str(output_file)],
        )
        assert result.exit_code == 0
        assert output_file.exists()
        import json

        data = json.loads(output_file.read_text())
        assert "success_probability" in data

    def test_run_already_retired_config(self, tmp_path: Path) -> None:
        """A plan that starts in retirement runs and says so."""
        plan = PlanConfig(
            current_age=70,
            retirement_age=65,
            end_age=95,
            accounts=[AccountConfig(account_type="taxable", balance=1_000_000)],
            monthly_spending=4000,
        )
        path = tmp_path / "retired.json"
        path.write_text(
            dump_config(plan, default_market(), default_policies(), default_sim_config())
        )
        runner = CliRunner()
        result = runner.invoke(cli, ["run", "--config", str(path), "--paths", "100"])
        assert result.exit_code == 0, result.output
        assert "already retired, from 65" in result.output
