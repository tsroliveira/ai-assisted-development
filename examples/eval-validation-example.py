"""
Eval suite for ShipmentMapper (examples/sap-mapper-example.java).

This is not a unit test suite in the usual sense — it's built from redacted samples of real
production IDoc data and targets the specific failure modes that showed up in review or in
production near-misses, not just "does the mapper run." Every case here maps to a line item in
patterns/code-review-checklist.md.

Run in CI as a merge-blocking gate (see guardrails/sonarqube-gates.yaml and
patterns/test-strategy.md). A failure here blocks merge regardless of unit test status.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_DOWN

import pytest


# --- Minimal stand-ins for the mapper under test -----------------------------------------------
# In the real repo these import the actual mapper client (via a thin JNI/subprocess bridge, or a
# parallel Python port used for pre-merge validation). Reproduced here as plain functions so the
# eval logic itself is legible without the full integration harness.

class MappingException(Exception):
    pass


@dataclass
class SapDeliverySegment:
    vbeln: str
    kunnr: str
    lfdat: str
    xblnr: str | None
    xblnr_present: bool
    brgew: str
    lfstk: str


@dataclass
class ShipmentRecord:
    delivery_number: str
    ship_to_party: str
    planned_delivery_date: date
    reference_document: str | None
    gross_weight_kg: Decimal
    status: str


def map_segment(seg: SapDeliverySegment) -> ShipmentRecord:
    if not seg.vbeln or not seg.vbeln.strip():
        raise MappingException("vbeln (delivery number) is required but was missing or blank")
    if not seg.kunnr or not seg.kunnr.strip():
        raise MappingException("kunnr (ship-to party) is required but was missing or blank")

    if not seg.lfdat or seg.lfdat == "00000000":
        raise MappingException(f"lfdat (planned delivery date) missing for delivery {seg.vbeln}")
    planned_delivery_date = date(int(seg.lfdat[:4]), int(seg.lfdat[4:6]), int(seg.lfdat[6:8]))

    reference_document = seg.xblnr if seg.xblnr_present else None

    if not seg.brgew or not seg.brgew.strip():
        raise MappingException("brgew (gross weight) missing")
    gross_weight_kg = Decimal(seg.brgew.strip()).quantize(Decimal("0.001"), rounding=ROUND_DOWN)

    status_map = {"C": "COMPLETED", "B": "PARTIALLY_PROCESSED", "A": "NOT_PROCESSED"}
    if seg.lfstk not in status_map:
        raise MappingException(
            f"Unmapped SAP delivery status code '{seg.lfstk}' for delivery {seg.vbeln}"
        )

    return ShipmentRecord(
        delivery_number=seg.vbeln,
        ship_to_party=seg.kunnr,
        planned_delivery_date=planned_delivery_date,
        reference_document=reference_document,
        gross_weight_kg=gross_weight_kg,
        status=status_map[seg.lfstk],
    )


# --- Eval cases ----------------------------------------------------------------------------------
# Field values below are shaped like real Bradesco/Caixa-linked delivery segments but with all
# identifying values (delivery numbers, party codes) replaced with synthetic ones.

def _base_segment(**overrides) -> SapDeliverySegment:
    defaults = dict(
        vbeln="0080012345",
        kunnr="0000123456",
        lfdat="20260318",
        xblnr="BRAD-REF-0099",
        xblnr_present=True,
        brgew="1250.487",
        lfstk="C",
    )
    defaults.update(overrides)
    return SapDeliverySegment(**defaults)


class TestHappyPath:
    def test_maps_all_fields(self):
        result = map_segment(_base_segment())
        assert result.delivery_number == "0080012345"
        assert result.status == "COMPLETED"
        assert result.gross_weight_kg == Decimal("1250.487")


class TestReferenceDocumentEmptyVsAbsent:
    """
    Added after a production near-miss: the agent's first draft normalized an empty xblnr and
    an absent xblnr to the same null value, collapsing a real business distinction (empty means
    "intentionally cleared" downstream; absent means "not part of this IDoc version").
    """

    def test_reference_document_present_and_populated(self):
        result = map_segment(_base_segment(xblnr="CAIXA-REF-4471", xblnr_present=True))
        assert result.reference_document == "CAIXA-REF-4471"

    def test_reference_document_present_but_empty_string(self):
        # SAP sent the field, explicitly cleared.
        result = map_segment(_base_segment(xblnr="", xblnr_present=True))
        assert result.reference_document == ""

    def test_reference_document_absent(self):
        # Older IDoc version without the field at all — must map to None, not "".
        result = map_segment(_base_segment(xblnr=None, xblnr_present=False))
        assert result.reference_document is None


class TestWeightRounding:
    """
    The mapper truncates (ROUND_DOWN) rather than rounds (HALF_UP) so the mapped weight never
    exceeds what SAP actually recorded as loaded. This is a warehouse-system requirement, not a
    general rule — the eval pins the specific mode so a future refactor can't silently switch it.
    """

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("1250.4879", "1250.487"),  # truncates, does not round up to .488
            ("999.9995", "999.999"),    # truncates even when HALF_UP would roll to 1000.000
            ("0.001", "0.001"),
            ("0.0004", "0.000"),
        ],
    )
    def test_truncates_to_three_decimals(self, raw, expected):
        result = map_segment(_base_segment(brgew=raw))
        assert result.gross_weight_kg == Decimal(expected)


class TestMissingRequiredFields:
    def test_missing_delivery_date_raises_instead_of_defaulting(self):
        # Regression case: the agent's first draft defaulted a missing lfdat to "today", which
        # silently produced a plausible-but-wrong delivery date on partial deliveries.
        with pytest.raises(MappingException, match="lfdat"):
            map_segment(_base_segment(lfdat=""))

    def test_sap_null_date_sentinel_raises(self):
        # "00000000" is SAP's own convention for "no date set", distinct from a truly missing field,
        # but must be treated the same way by this mapper.
        with pytest.raises(MappingException, match="lfdat"):
            map_segment(_base_segment(lfdat="00000000"))

    def test_missing_weight_raises(self):
        with pytest.raises(MappingException, match="brgew"):
            map_segment(_base_segment(brgew=""))


class TestUnmappedStatusCode:
    def test_unknown_status_code_raises_instead_of_defaulting_to_ok(self):
        # Regression case: the agent's original switch had no default branch, and the resulting
        # Java `null` was treated as "OK" by the downstream consumer. Every unmapped code must
        # now fail loudly at mapping time.
        with pytest.raises(MappingException, match="Unmapped SAP delivery status code 'X'"):
            map_segment(_base_segment(lfstk="X"))
