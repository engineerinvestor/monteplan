"""Plans that start in retirement (retirement_age at or below current_age)."""

import numpy as np
import pytest
from pydantic import ValidationError

from monteplan.config.defaults import default_market, default_plan, default_policies
from monteplan.config.schema import (
    AccountConfig,
    AssetClass,
    MarketAssumptions,
    PlanConfig,
    PolicyBundle,
    SimulationConfig,
)
from monteplan.core.engine import simulate


def _zero_vol_market():
    return MarketAssumptions(
        assets=[AssetClass(name="Stocks", weight=1.0)],
        expected_annual_returns=[0.0],
        annual_volatilities=[0.0001],
        correlation_matrix=[[1.0]],
        inflation_mean=0.0,
        inflation_vol=0.0,
    )


def _plan(current=67, retirement=60, spending=4000.0, contribution=0.0, end=95, **kw):
    return PlanConfig(
        current_age=current,
        retirement_age=retirement,
        end_age=end,
        accounts=[
            AccountConfig(
                account_type="taxable", balance=1_000_000, annual_contribution=contribution
            )
        ],
        monthly_spending=spending,
        **kw,
    )


def _run(plan, n_paths=20):
    pol = PolicyBundle(rebalancing_months=[])
    sim = SimulationConfig(n_paths=n_paths, seed=11, store_paths=True)
    return simulate(plan, _zero_vol_market(), pol, sim)


def test_retirement_age_at_or_below_current_age_is_valid():
    assert _plan(67, 60).starts_retired
    assert _plan(67, 67).starts_retired
    assert not _plan(60, 67).starts_retired
    assert not default_plan().starts_retired


def test_end_age_must_exceed_current_age():
    with pytest.raises(ValidationError, match="end_age must be greater than current_age"):
        PlanConfig(
            current_age=80,
            retirement_age=60,
            end_age=75,
            accounts=[AccountConfig(balance=100_000)],
            monthly_spending=1000,
        )


def test_end_age_retirement_message_unchanged():
    with pytest.raises(ValidationError, match="end_age must be greater than retirement_age"):
        PlanConfig(
            current_age=50,
            retirement_age=70,
            end_age=65,
            accounts=[AccountConfig(balance=100_000)],
            monthly_spending=1000,
        )


def test_withdrawals_start_at_step_zero():
    result = _run(_plan())
    assert result.all_paths is not None
    assert result.all_paths[:, 1] == pytest.approx(996_000, rel=1e-3)
    assert result.spending_time_series["p50"][0] == pytest.approx(4000)


def test_no_contributions_once_income_ended():
    # income_end_age defaults to the (past) retirement age, so contributions never run.
    result = _run(_plan(spending=0.0, contribution=12_000, end=72))
    assert result.all_paths is not None
    assert result.all_paths[:, -1] == pytest.approx(1_000_000, rel=1e-3)


def test_contributions_continue_until_income_end_age():
    # Retired at 60 and drawing down, but still earning (and saving) until 64.
    result = _run(_plan(current=62, spending=0.0, contribution=12_000, end=67, income_end_age=64))
    assert result.all_paths is not None
    assert result.all_paths[:, 24] == pytest.approx(1_024_000, rel=1e-3)
    assert result.all_paths[:, -1] == pytest.approx(1_024_000, rel=1e-3)


def test_any_past_retirement_age_is_equivalent():
    a = _run(_plan(retirement=55))
    b = _run(_plan(retirement=67))
    assert a.all_paths is not None and b.all_paths is not None
    assert np.array_equal(a.all_paths, b.all_paths)
    assert a.success_probability == b.success_probability


def test_depletion_counts_from_the_first_month():
    # $1M at $10,000/month runs out after 100 months, well inside the horizon.
    result = _run(_plan(spending=10_000))
    assert result.success_probability == 0.0


def test_result_retirement_step():
    assert _run(_plan()).retirement_step == 0
    sim = SimulationConfig(n_paths=10, seed=1)
    result = simulate(default_plan(), default_market(), default_policies(), sim)
    assert result.retirement_step == 420
