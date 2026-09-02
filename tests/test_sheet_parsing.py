"""Tests for the pure parsing helpers inside :mod:`pajemploi.sheet`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from comptine.sheet import (
    ColumnMap,
    HoursSource,
    _column_letter,
    _parse_hours,
    _parse_money,
    _parse_month_label,
    _reference,
    _row_to_month_input,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("  1\u202f920,12  € ", Decimal("1920.12")),
        ("45,00 €", Decimal("45.00")),
        ("", Decimal("0")),
        ("  -    € ", Decimal("0")),
        ("1234,5", Decimal("1234.5")),
    ],
)
def test_parse_money(raw: str, expected: Decimal) -> None:
    assert _parse_money(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("151,67", Decimal("151.67")),
        ("96,50", Decimal("96.50")),
        ("0", Decimal("0")),
        ("", Decimal("0")),
    ],
)
def test_parse_hours(raw: str, expected: Decimal) -> None:
    assert _parse_hours(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("avr. 2026", date(2026, 4, 1)),
        ("janv. 2026", date(2026, 1, 1)),
        ("août 2026", date(2026, 8, 1)),
        ("déc. 2027", date(2027, 12, 1)),
    ],
)
def test_parse_month_label(raw: str, expected: date) -> None:
    assert _parse_month_label(raw) == expected


def test_parse_month_label_rejects_garbage() -> None:
    assert _parse_month_label("totally not a month") is None


# --- Column mapping -------------------------------------------------------------
#
# The header row below is the "Suivi" layout as of 2026-08-28, after three
# "jours ouvrés" columns were inserted after G. Every payroll column therefore sits
# three places to the right of where the connector used to look for it.

HEADER_ROW = [
    "",
    "",
    "Pris\n(heures)",
    "Pris\n(jours ouvrables)",
    "Acquis",
    "Solde\n(jours ouvrables)",
    "Solde\n(semaines)",
    "Pris\n(jours ouvrés)",
    "Acquis\n(jours ouvrés)",
    "Solde\n(jours ouvrés)",
    "Heures\ncompl.",
    "Heures d\u2019absence",
    "Salaire brut",
    "Salaire net",
    "Transport",
    "Virement",
    "Virement réel",
    "Heures effectives",
    "Taux horaire brut du mois",
    "Salaire brut Contrat",
    "IR prélevé\nà la source",
]

# Made-up month on that layout.
AUGUST_ROW = [
    "août 2026",
    "",
    "70,0",
    "10,0",
    "2,5",
    "4,5",
    "0,8",
    "9,0",
    "2,1",
    "3,6",
    "0,0",
    "0,0",
    "  1\u202f920,12  € ",
    "  1\u202f500,00  € ",
    "  42,50  \u20ac ",
    "  1\u202f500,00  € ",
    "  1\u202f522,29  € ",
    "148",
    "12,97",
    "  1\u202f920,12  € ",
    "  20,21  \u20ac ",
]


def test_column_map_resolves_by_header_not_by_index() -> None:
    cols = ColumnMap.from_header(HEADER_ROW)
    # Line breaks inside a header must not matter.
    assert cols.index("Heures compl.") == 10
    assert cols.index("Salaire net") == 13
    assert cols.index("Heures effectives") == 17
    # "Pris (jours ouvrables)" and "Pris (jours ouvrés)" are distinct columns.
    assert cols.index("Pris (jours ouvrables)") == 3
    assert cols.index("Pris (jours ouvrés)") == 7


def test_column_map_reports_a_missing_header() -> None:
    cols = ColumnMap.from_header(HEADER_ROW)
    with pytest.raises(KeyError, match="No column headed"):
        cols.index("Colonne inexistante")
    assert cols.optional_index("N° volet") is None


def test_reference_block_accepts_both_orientations() -> None:
    values = [
        HEADER_ROW,
        [
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "151,67",
            "Heures par mois",
        ],
        [
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "Rapport net/brut",
            "0,7812",
        ],
    ]
    assert _reference(values, "Heures par mois") == Decimal("151.67")
    assert _reference(values, "Rapport net/brut") == Decimal("0.7812")
    assert _reference(values, "Absent") is None


def test_hours_source_mensualisation_ignores_the_real_hours_of_the_month() -> None:
    """The month has 148 working hours, the contract is declared at 152."""
    cols = ColumnMap.from_header(HEADER_ROW)
    month = _row_to_month_input(
        AUGUST_ROW,
        cols,
        period_start=date(2026, 8, 1),
        hours_source=HoursSource.MENSUALISATION,
        monthly_hours=Decimal("151.67"),
    )
    assert month.effective_hours == Decimal("151.67")  # → nbHeures 152 once rounded
    assert month.net_salary == Decimal("1500.00")
    assert month.transport_reimbursement == Decimal("42.50")
    assert month.paid_leave_days_taken == Decimal("10.0")


def test_hours_source_sheet_uses_the_effective_hours_column() -> None:
    cols = ColumnMap.from_header(HEADER_ROW)
    month = _row_to_month_input(
        AUGUST_ROW,
        cols,
        period_start=date(2026, 8, 1),
        hours_source=HoursSource.SHEET,
        monthly_hours=Decimal("151.67"),
    )
    assert month.effective_hours == Decimal("148")


def test_mensualisation_requires_the_reference_constant() -> None:
    cols = ColumnMap.from_header(HEADER_ROW)
    with pytest.raises(ValueError, match="Heures par mois"):
        _row_to_month_input(
            AUGUST_ROW,
            cols,
            period_start=date(2026, 8, 1),
            hours_source=HoursSource.MENSUALISATION,
            monthly_hours=None,
        )


@pytest.mark.parametrize("index,letter", [(0, "A"), (17, "R"), (25, "Z"), (26, "AA"), (28, "AC")])
def test_column_letter(index: int, letter: str) -> None:
    assert _column_letter(index) == letter
