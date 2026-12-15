from decimal import Decimal

from expense_checker.baseline import accuracy, majority_label
from expense_checker.rules import Decision, evaluate_claim


def claim(**overrides):
    value = {"employee_id": "E12", "vendor": "Cafe 12", "date": "2026-12-05", "amount": "500", "category": "meal"}
    value.update(overrides)
    return value


def test_meal_cap_rejects_above_limit():
    result = evaluate_claim(claim(amount="801"))
    assert result.decision == Decision.REJECT
    assert result.rule_id == "M-1"


def test_daily_meal_cap_is_evaluated_deterministically():
    result = evaluate_claim(claim(amount="650"), day_total=Decimal("1150"))
    assert result.decision == Decision.REJECT
    assert result.evidence == {"day_total": "1150.00", "cap": "800.00"}


def test_missing_data_has_precedence():
    result = evaluate_claim({"employee_id": "E12", "amount": "500"})
    assert result.decision == Decision.NEEDS_MORE_INFO
    assert "vendor" in result.evidence["missing_fields"]


def test_duplicate_is_rejected():
    result = evaluate_claim(claim(), duplicate=True)
    assert result.decision == Decision.REJECT
    assert result.rule_id == "G-1"


def test_boundary_cases():
    assert evaluate_claim(claim(amount="800")).decision == Decision.APPROVE
    assert evaluate_claim(claim(category="hotel", amount="4000")).decision == Decision.APPROVE
    assert evaluate_claim(claim(category="hotel", amount="4001")).decision == Decision.REJECT


def test_b0_baseline_is_reproducible():
    labels = ["APPROVE", "REJECT", "APPROVE"]
    assert majority_label(labels) == "APPROVE"
    assert accuracy(labels, ["APPROVE"] * 3) == 2 / 3
