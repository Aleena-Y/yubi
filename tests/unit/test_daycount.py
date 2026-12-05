"""Day-count convention unit tests."""

from __future__ import annotations

from datetime import date

import pytest

from bond_engine.daycount.conventions import day_count_fraction, days_between
from bond_engine.exceptions import ConventionError
from bond_engine.instruments.enums import DayCountConvention as DCC


@pytest.mark.parametrize(
    "start,end,expected",
    [
        (date(2024, 1, 31), date(2024, 2, 29), 29 / 360),
        (date(2024, 1, 15), date(2024, 7, 15), 180 / 360),
        (date(2024, 2, 29), date(2025, 2, 28), 359 / 360),
    ],
)
def test_thirty_e_360(start, end, expected) -> None:
    assert day_count_fraction(start, end, DCC.THIRTY_E_360) == pytest.approx(expected)


@pytest.mark.parametrize(
    "start,end,expected",
    [
        (date(2024, 1, 31), date(2024, 2, 29), 29 / 360),
        (date(2024, 1, 15), date(2024, 7, 15), 180 / 360),
        (date(2023, 8, 31), date(2024, 2, 29), 179 / 360),
        (date(2024, 1, 30), date(2024, 3, 31), 60 / 360),
    ],
)
def test_thirty_360_bond_basis(start, end, expected) -> None:
    assert day_count_fraction(start, end, DCC.THIRTY_360_BOND_BASIS) == pytest.approx(expected)


def test_actual_conventions() -> None:
    start, end = date(2024, 1, 1), date(2025, 1, 1)
    assert days_between(start, end) == 366
    assert day_count_fraction(start, end, DCC.ACTUAL_365_FIXED) == pytest.approx(366 / 365)
    assert day_count_fraction(start, end, DCC.ACTUAL_360) == pytest.approx(366 / 360)


def test_act_act_isma_regular_period() -> None:
    start, end = date(2024, 1, 15), date(2024, 7, 15)
    assert day_count_fraction(
        start, end, DCC.ACTUAL_ACTUAL_ISMA, period_start=start, period_end=end, frequency=2
    ) == pytest.approx(0.5)


def test_act_act_isma_stub_and_multi_period() -> None:
    p_start, p_end = date(2024, 1, 15), date(2024, 7, 15)
    assert day_count_fraction(
        date(2024, 2, 15),
        date(2024, 7, 15),
        DCC.ACTUAL_ACTUAL_ISMA,
        period_start=p_start,
        period_end=p_end,
        frequency=2,
    ) == pytest.approx(151 / 182 / 2)
    one_year = day_count_fraction(
        date(2024, 1, 15),
        date(2025, 1, 15),
        DCC.ACTUAL_ACTUAL_ISMA,
        period_start=p_start,
        period_end=p_end,
        frequency=2,
    )
    assert one_year == pytest.approx(1.0)


def test_zero_length_and_reversed() -> None:
    d = date(2024, 5, 1)
    assert day_count_fraction(d, d, DCC.ACTUAL_365_FIXED) == 0.0
    with pytest.raises(ConventionError):
        day_count_fraction(date(2024, 5, 2), d, DCC.ACTUAL_365_FIXED)


def test_act_act_requires_positive_frequency() -> None:
    with pytest.raises(ConventionError):
        day_count_fraction(
            date(2024, 1, 15),
            date(2024, 2, 15),
            DCC.ACTUAL_ACTUAL_ISMA,
            period_start=date(2024, 1, 15),
            period_end=date(2024, 7, 15),
            frequency=0,
        )
