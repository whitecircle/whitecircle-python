import pytest

from whitecircle import field


def test_comparison_operators() -> None:
    age = field("user.age")
    assert (age == 18).to_dict() == {"type": "condition", "field": "user.age", "operator": "eq", "value": 18}
    assert [(age != 1).operator, (age > 1).operator, (age >= 1).operator, (age < 1).operator, (age <= 1).operator] == [
        "neq",
        "gt",
        "gte",
        "lt",
        "lte",
    ]


def test_methods() -> None:
    plan = field("plan")
    assert plan.is_in(("pro", "team")).to_dict()["value"] == ["pro", "team"]
    assert plan.not_in(["free"]).operator == "not_in"
    assert plan.contains("vip").operator == "contains"
    assert plan.starts_with("p").operator == "starts_with"
    assert plan.ends_with("o").operator == "ends_with"
    assert plan.regex("^p").to_dict()["value"] == "^p"
    assert plan.exists().to_dict() == {"type": "condition", "field": "plan", "operator": "exists"}
    assert plan.not_exists().to_dict() == {"type": "condition", "field": "plan", "operator": "not_exists"}


def test_and_builds_one_flat_group() -> None:
    expression = (field("a") == 1) & ((field("b") == 2) & (field("c") == 3))
    data = expression.to_dict()
    assert data["type"] == "group"
    assert "op" not in data  # the API stores only `and` groups and drops `op`
    assert [comparison["field"] for comparison in data["conditions"]] == ["a", "b", "c"]


def test_misuse_raises() -> None:
    with pytest.raises(TypeError, match="`&`, not `and`"):
        (field("a") == 1) and (field("b") == 2)  # must raise  # pyright: ignore[reportUnusedExpression]
    with pytest.raises(TypeError):
        (field("a") == 1) | (field("b") == 2)  # | is unsupported  # pyright: ignore[reportOperatorIssue, reportUnusedExpression]
    with pytest.raises(TypeError):
        (field("a") == 1) & True  # non-Expression operand  # pyright: ignore[reportOperatorIssue, reportUnusedExpression]
    with pytest.raises(TypeError):
        field("plan").is_in("pro")  # bare string must fail  # pyright: ignore[reportArgumentType]
    with pytest.raises(TypeError):
        field("plan").not_in(b"pro")  # bare bytes must fail  # pyright: ignore[reportArgumentType]
    with pytest.raises(TypeError):
        hash(field("a"))
    with pytest.raises(ValueError):
        field("")
