# Case Study: Already Retired, One Partner Still Working

## Persona

**Robin**, 66, retired at 63 and has drawn Social Security since 64. **Sam** still works and takes home $5,500 a month for three more years, then claims Social Security when Robin is 71. All ages below are on Robin's timeline.

| Parameter | Value |
|---|---|
| Current age | 66 |
| Retired at | 63 |
| Planning horizon | to 95 |
| Monthly spending | $7,000 |
| Portfolio | $300,000 taxable, $600,000 traditional |
| Robin's Social Security | $2,400/mo, in payment since 64 |
| Sam's take-home pay | $5,500/mo until Robin is 69 |
| Sam's Social Security | $2,000/mo from Robin's 71 |

## Modeling It

```python
from monteplan import (
    AccountConfig,
    GuaranteedIncomeStream,
    PlanConfig,
    SimulationConfig,
    default_market,
    default_policies,
    simulate,
)

plan = PlanConfig(
    current_age=66,
    retirement_age=63,  # in the past: withdrawals start in the first month
    end_age=95,
    accounts=[
        AccountConfig(account_type="taxable", balance=300_000),
        AccountConfig(account_type="traditional", balance=600_000),
    ],
    monthly_spending=7_000,
    guaranteed_income=[
        GuaranteedIncomeStream(name="Social Security (Robin)", monthly_amount=2_400, start_age=64),
        GuaranteedIncomeStream(name="Work income (Sam)", monthly_amount=5_500, start_age=66, end_age=69),
        GuaranteedIncomeStream(name="Social Security (Sam)", monthly_amount=2_000, start_age=71),
    ],
    surplus_income="invest",
)

result = simulate(plan, default_market(), default_policies(), SimulationConfig(n_paths=5000, seed=42))
```

Four choices carry the case:

1. **`retirement_age` below `current_age`.** The plan starts in retirement. No year of saving is inserted before withdrawals begin.
2. **Robin's benefit already in payment.** `start_age=64` is in the past, so `monthly_amount` is today's check and inflation adjustments run from today.
3. **Sam's pay as an income stream.** Take-home pay, not gross: income streams are after-tax offsets to spending.
4. **`surplus_income="invest"`.** While Sam works, income is $7,900 a month against $7,000 of spending. The $900 difference is invested in the taxable account instead of disappearing.

## Results

With the default global market assumptions (3% mean inflation, 60/40 stocks and bonds), flat taxes, 5,000 paths and seed 42:

| Scenario | Success | Median terminal wealth (today's dollars) |
|---|---|---|
| As above | 88.8% | $793,702 |
| Same, but income above spending is not saved | 86.2% | $697,213 |
| Sam does not work | 63.2% | $197,263 |

These are outputs for this persona and these assumptions, not general findings. The gap between the first two rows comes entirely from the three years in which pay exceeds spending. Sam's three working years matter more: without them the portfolio funds $4,600 a month from age 66 instead of from 69.

## Limitations

- Pay is deterministic. A job loss in the next three years is not modeled.
- Pay is entered after tax and does not enter the tax brackets under `tax_model="us_federal"`.
- The surplus goes to the taxable account. If Sam defers into a 401(k), reduce the stream by the deferral and add a contribution on a traditional account with `income_end_age=69`.
- Under the flat tax model, RMDs are not enforced.
