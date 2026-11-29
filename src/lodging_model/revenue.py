"""月別の売上計算。"""
import calendar
from dataclasses import dataclass

from .config import Assumptions


@dataclass(frozen=True)
class MonthRevenue:
    room_revenue: float
    net_revenue: float
    occupied_room_nights: float
    bookings: float


def operating_days(year: int, month: int, available_nights_per_year: int) -> float:
    """その月の営業可能日数。年間上限（民泊の 180 日など）を各月に比例配分する。"""
    days = calendar.monthrange(year, month)[1]
    if available_nights_per_year >= 365:
        return float(days)
    return days * available_nights_per_year / 365


def month_revenue(rooms: int, adr: float, occupancy: float, days: float, ramp: float,
                  a: Assumptions) -> MonthRevenue:
    """立ち上がり期の掛け目は稼働率にかける（予約件数に連動する費用も同じ割合で減る）。"""
    effective_occ = max(0.0, min(1.0, occupancy * ramp))
    occupied = rooms * effective_occ * days
    room_revenue = adr * occupied
    bookings = occupied / a.avg_length_of_stay_nights
    net = (room_revenue * (1 - a.ota_commission_rate - a.payment_fee_rate)
           + bookings * a.other_revenue_per_booking)
    return MonthRevenue(room_revenue, net, occupied, bookings)
