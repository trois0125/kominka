import pytest

from lodging_model.opex import annual_opex, apply_overrides, load_opex_template


def test_annual_opex_by_basis():
    items = load_opex_template("vacation_rental")
    o = annual_opex(items, rooms=1, net_revenue=5_000_000, occupied_room_nights=150, bookings=75)
    assert o["cleaning"] == 600_000 and o["management"] == 1_000_000 and o["consumables"] == 75_000
    assert o["utilities"] == 360_000


def test_per_room_basis_and_multiplier():
    o = annual_opex(load_opex_template("hotel"), rooms=10, net_revenue=0, occupied_room_nights=0,
                    bookings=0, multiplier=1.1)
    assert o["staff"] == pytest.approx(12_000_000 * 1.1)


def test_ryokan_template_has_food_and_higher_staff():
    items = {i.key: i for i in load_opex_template("ryokan")}
    assert items["staff"].amount.value == 1_800_000 and items["food"].basis == "per_occupied_room_night"
    assert items["food"].amount.kind == "assumption"
    assert "仮置き値" in items["food"].amount.source


def test_override_marks_item_as_input_and_rejects_unknown_key():
    items = apply_overrides(load_opex_template("hotel"), {"staff": 900_000})
    staff = next(i for i in items if i.key == "staff")
    assert staff.amount.value == 900_000 and staff.amount.kind == "input"
    with pytest.raises(KeyError):
        apply_overrides(items, {"nonexistent": 1})


def test_vacation_rental_has_other_fixed_item_defaulting_to_zero():
    items = apply_overrides(load_opex_template("vacation_rental"), {"other_fixed": 30_000})
    o = annual_opex(items, rooms=1, net_revenue=0, occupied_room_nights=0, bookings=0)
    assert o["other_fixed"] == 30_000
    base = {i.key: i for i in load_opex_template("vacation_rental")}
    assert base["other_fixed"].amount.value == 0
