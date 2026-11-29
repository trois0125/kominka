import pytest

from lodging_model.config import Assumptions
from lodging_model.revenue import month_revenue, operating_days

A0 = Assumptions(ota_commission_rate=0.0, payment_fee_rate=0.0, avg_length_of_stay_nights=2.0)


def test_month_revenue_hand_calculated():
    a = Assumptions(ota_commission_rate=0.15, payment_fee_rate=0.0, avg_length_of_stay_nights=2.0)
    r = month_revenue(rooms=1, adr=20000, occupancy=0.5, days=30, ramp=0.6, a=a)
    assert r.room_revenue == pytest.approx(180_000)
    assert r.net_revenue == pytest.approx(153_000)
    assert r.occupied_room_nights == pytest.approx(9.0)
    assert r.bookings == pytest.approx(4.5)


def test_other_revenue_per_booking_added_to_net():
    a = Assumptions(ota_commission_rate=0.0, payment_fee_rate=0.0, avg_length_of_stay_nights=2.0,
                    other_revenue_per_booking=5000)
    r = month_revenue(rooms=1, adr=20000, occupancy=0.5, days=30, ramp=1.0, a=a)
    assert r.net_revenue == pytest.approx(300_000 + 7.5 * 5000)


def test_effective_occupancy_capped_at_one():
    r = month_revenue(rooms=2, adr=10000, occupancy=1.2, days=30, ramp=1.0, a=A0)
    assert r.occupied_room_nights == pytest.approx(60)


def test_operating_days_with_180_night_cap():
    assert operating_days(2027, 1, 180) == pytest.approx(31 * 180 / 365)
    assert operating_days(2028, 2, 365) == 29
