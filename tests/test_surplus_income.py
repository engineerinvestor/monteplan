"""Investing guaranteed income above the spending need (surplus_income='invest')."""

import numpy as np
import pytest
from pydantic import ValidationError

from monteplan.config.schema import (
    AccountConfig,
    AssetClass,
    GuaranteedIncomeStream,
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


def _plan(
    income=3000.0,
    spending=2000.0,
    balance=500_000.0,
    mode="spend",
    current=65,
    retirement=60,
    start=60.0,
    end_income=None,
    end=75,
):
    return PlanConfig(
        current_age=current,
        retirement_age=retirement,
        end_age=end,
        accounts=[AccountConfig(account_type="taxable", balance=balance)],
        monthly_spending=spending,
        guaranteed_income=[
            GuaranteedIncomeStream(
                name="Work income", monthly_amount=income, start_age=start, end_age=end_income
            )
        ],
        surplus_income=mode,
    )


def _run(plan):
    sim = SimulationConfig(n_paths=20, seed=5, store_paths=True)
    result = simulate(plan, _zero_vol_market(), PolicyBundle(rebalancing_months=[]), sim)
    assert result.all_paths is not None
    return result


def test_spend_default_ignores_surplus():
    assert PlanConfig.model_fields["surplus_income"].default == "spend"
    result = _run(_plan())
    assert result.all_paths[:, 12] == pytest.approx(500_000, rel=1e-3)


def test_invest_deposits_surplus():
    # $3,000 of income against $2,000 of spending invests $1,000 a month.
    result = _run(_plan(mode="invest"))
    assert result.all_paths[:, 12] == pytest.approx(512_000, rel=1e-3)


def test_invest_identical_when_income_below_spending():
    spend = _run(_plan(income=1000.0))
    invest = _run(_plan(income=1000.0, mode="invest"))
    assert np.array_equal(spend.all_paths, invest.all_paths)


def test_invest_requires_taxable_account():
    with pytest.raises(ValidationError, match="taxable account"):
        PlanConfig(
            current_age=65,
            retirement_age=60,
            end_age=75,
            accounts=[AccountConfig(account_type="roth", balance=100_000)],
            monthly_spending=2000,
            surplus_income="invest",
        )


def test_surplus_does_not_revive_depleted_path():
    # $10,000 at $2,000/month runs out in five months; income that starts at 67 and
    # exceeds spending must not refill an exhausted portfolio.
    result = _run(_plan(balance=10_000.0, mode="invest", start=67.0))
    assert result.success_probability == 0.0
    assert np.all(result.all_paths[:, -1] == 0.0)


def test_income_before_retirement_not_invested():
    # Still working until 65: contributions represent saving, so income is not counted.
    result = _run(_plan(mode="invest", current=60, retirement=65, start=60.0))
    assert result.all_paths[:, 59] == pytest.approx(500_000, rel=1e-3)


def test_zero_balance_retiree_with_surplus_succeeds():
    invest = _run(_plan(balance=0.0, mode="invest"))
    assert invest.success_probability == 1.0
    assert invest.all_paths[:, 12] == pytest.approx(12_000, rel=1e-3)
    # With the surplus spent, an empty portfolio never holds anything.
    assert _run(_plan(balance=0.0)).success_probability == 0.0


def test_two_earner_household_example():
    # One spouse retired at 60 and draws $2,000 of Social Security; the other takes home
    # $5,000 until the household is 69. Spending is $6,000 a month.
    plan = PlanConfig(
        current_age=65,
        retirement_age=60,
        end_age=90,
        accounts=[AccountConfig(account_type="taxable", balance=800_000)],
        monthly_spending=6000,
        guaranteed_income=[
            GuaranteedIncomeStream(name="Social Security", monthly_amount=2000, start_age=62),
            GuaranteedIncomeStream(
                name="Work income", monthly_amount=5000, start_age=65, end_age=69
            ),
        ],
        surplus_income="invest",
    )
    invest = _run(plan)
    spend = _run(plan.model_copy(update={"surplus_income": "spend"}))
    # Four working years invest $1,000 a month; afterwards the portfolio funds $4,000.
    assert invest.all_paths[:, 48] == pytest.approx(848_000, rel=1e-3)
    assert spend.all_paths[:, 48] == pytest.approx(800_000, rel=1e-3)
    assert invest.all_paths[:, 120] == pytest.approx(560_000, rel=2e-3)
    assert spend.all_paths[:, 120] == pytest.approx(512_000, rel=2e-3)
