import pytest

from turning.designations import REFERENCES, lookup


@pytest.mark.parametrize(
    ("code", "iso", "dims"),
    [
        ("cnmg432", "CNMG120408", (12.7, 80, 0.7938)),
        ("CNMG 431", "CNMG 12 04 04", (12.7, 80, 0.3969)),
        ("DCMT 3(2.5)1", "DCMT 11 T3 04", (9.525, 55, 0.3969)),
        ("DCMT3(2.5)2", "DCMT11T308", (9.525, 55, 0.7938)),
        ("CCGT 2(1.5)0", "ccgt060202", (6.35, 80, 0.2)),
        ("CCGT 2(1.5)1", "ccgt060204", (6.35, 80, 0.3969)),
        ("CCGT 3(2.5)0", "ccgt09t302", (9.525, 80, 0.2)),
        ("CCGT 3(2.5)1", "ccgt09t304", (9.525, 80, 0.3969)),
        ("CCGT 3(2.5)2", "ccgt09t308", (9.525, 80, 0.7938)),
        ("CCMT 3(2.5)2", "CCMT09T308", (9.525, 80, 0.7938)),
        ("dnmg 441", "DNMG 15 06 04", (12.7, 55, 0.3969)),
        ("DNMG442", "DNMG150608", (12.7, 55, 0.7938)),
        ("VNMG331", "VNMG160404", (9.525, 35, 0.3969)),
        ("VNMG 332", "VNMG 16 04 08", (9.525, 35, 0.7938)),
    ],
)
def test_insert_reference(code, iso, dims):
    ref = lookup(code)
    assert ref == lookup(iso)
    assert (ref.ic, ref.included, ref.nose) == dims
    assert lookup(ref.label) == ref
    assert lookup(code + "-" + ref.variant.lower()) == ref


def test_ambiguous_codes_stay_manual():
    for code in (
        "",
        "CNMG",
        "CCGT",
        "CCGT09T3",
        "CCGT09T304-AK",
        "CNMG 43",
        "WNMG432",
        "CNMG 4321",
        "CNMG 432-WIPER",
        "DCMT 3251",
        "DNMG442 VNMG331",
        "T1 CNMG432",
        "ＣＮＭＧ４３２",
        "VNMG331-LC 1526",
    ):
        assert lookup(code) is None
    assert all(lookup(r.label) == r for r in REFERENCES)
