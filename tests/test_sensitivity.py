"""Tests for OAT sensitivity analysis."""

from __future__ import annotations

import math

from monteplan.analytics.sensitivity import (
    _build_param_registry,
    run_2d_sensitivity,
    run_sensitivity,
)
from monteplan.config.defaults import (
    default_market,
    default_plan,
    default_policies,
)
from monteplan.config.schema import SimulationConfig


class TestSensitivityBasic:
    def test_output_structure(self) -> None:
        report = run_sensitivity(
            default_plan(),
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=200, seed=42),
            perturbation_pct=0.10,
        )
        assert report.base_success_probability >= 0
        assert len(report.results) > 0
        for r in report.results:
            assert r.parameter_name
            assert 0.0 <= r.low_success <= 1.0
            assert 0.0 <= r.high_success <= 1.0

    def test_higher_returns_increase_success(self) -> None:
        report = run_sensitivity(
            default_plan(),
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=500, seed=42),
            parameters=["US Stocks Return"],
        )
        assert len(report.results) == 1
        r = report.results[0]
        # Higher returns should increase success probability
        assert r.high_success >= r.low_success

    def test_higher_spending_decreases_success(self) -> None:
        report = run_sensitivity(
            default_plan(),
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=500, seed=42),
            parameters=["Monthly Spending"],
        )
        assert len(report.results) == 1
        r = report.results[0]
        # Higher spending should decrease success probability
        assert r.high_success <= r.low_success

    def test_subset_parameters(self) -> None:
        report = run_sensitivity(
            default_plan(),
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=200, seed=42),
            parameters=["US Stocks Return", "Inflation Rate"],
        )
        assert len(report.results) == 2
        names = {r.parameter_name for r in report.results}
        assert names == {"US Stocks Return", "Inflation Rate"}

    def test_caps_paths(self) -> None:
        """Even with 5000 configured paths, sensitivity caps at 2000."""
        report = run_sensitivity(
            default_plan(),
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=5000, seed=42),
            parameters=["US Stocks Return"],
        )
        assert len(report.results) == 1


class TestSensitivity2D:
    def test_grid_dimensions(self) -> None:
        result = run_2d_sensitivity(
            default_plan(),
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=100, seed=42),
            x_param="Monthly Spending",
            y_param="Equity Allocation",
            x_range=(3000, 5000),
            y_range=(0.4, 0.9),
            x_steps=3,
            y_steps=3,
            max_workers=1,
        )
        assert len(result.y_values) == 3
        assert len(result.x_values) == 3
        assert len(result.success_grid) == 3
        assert len(result.success_grid[0]) == 3

    def test_values_in_range(self) -> None:
        result = run_2d_sensitivity(
            default_plan(),
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=100, seed=42),
            x_param="Monthly Spending",
            y_param="Inflation Rate",
            x_range=(3000, 5000),
            y_range=(0.01, 0.05),
            x_steps=3,
            y_steps=3,
            max_workers=1,
        )
        for row in result.success_grid:
            for val in row:
                assert 0.0 <= val <= 100.0

    def test_base_values_populated(self) -> None:
        plan = default_plan()
        market = default_market()
        result = run_2d_sensitivity(
            plan,
            market,
            default_policies(),
            SimulationConfig(n_paths=100, seed=42),
            x_param="Monthly Spending",
            y_param="Inflation Rate",
            x_range=(3000, 5000),
            y_range=(0.01, 0.05),
            x_steps=3,
            y_steps=3,
            max_workers=1,
        )
        assert result.base_x_value == plan.monthly_spending
        assert result.base_y_value == market.inflation_mean
        assert 0.0 <= result.base_success <= 100.0


class TestSensitivityAges:
    def test_retirement_sweep_moves_income_end_age(self) -> None:
        plan = default_plan()
        spec = _build_param_registry(plan, default_market())["Retirement Age"]
        moved = spec.setter(plan, 67.0)
        assert moved.retirement_age == 67
        assert moved.income_end_age == 67

    def test_retirement_sweep_keeps_explicit_income_end_age(self) -> None:
        plan = default_plan().model_copy(update={"income_end_age": 60})
        spec = _build_param_registry(plan, default_market())["Retirement Age"]
        moved = spec.setter(plan, 67.0)
        assert moved.retirement_age == 67
        assert moved.income_end_age == 60

    def test_retirement_age_not_offered_when_starting_retired(self) -> None:
        plan = default_plan().model_copy(update={"current_age": 70, "income_end_age": 65})
        assert plan.starts_retired
        assert "Retirement Age" not in _build_param_registry(plan, default_market())

    def test_oat_invalid_perturbation_uses_base(self) -> None:
        # Retiring at 95 with end_age 95 is invalid, so the high side falls back to base.
        plan = default_plan().model_copy(update={"retirement_age": 93, "income_end_age": 93})
        report = run_sensitivity(
            plan,
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=100, seed=42),
            parameters=["Retirement Age"],
            max_workers=1,
        )
        r = report.results[0]
        assert r.high_success == report.base_success_probability

    def test_2d_invalid_points_are_nan(self) -> None:
        result = run_2d_sensitivity(
            default_plan(),
            default_market(),
            default_policies(),
            SimulationConfig(n_paths=100, seed=42),
            x_param="Retirement Age",
            y_param="Monthly Spending",
            x_range=(90, 100),
            y_range=(3000, 5000),
            x_steps=3,
            y_steps=2,
            max_workers=1,
        )
        for row in result.success_grid:
            assert not math.isnan(row[0])  # retire at 90, end at 95: valid
            assert math.isnan(row[1])  # retire at 95: invalid
            assert math.isnan(row[2])  # retire at 100: invalid
