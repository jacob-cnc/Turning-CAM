"""Verified insert references. No mount, reach or measured length inference."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Insert:
    iso: str
    ansi: str
    variant: str
    ic: float
    included: float
    nose: float

    @property
    def label(self):
        return self.iso + "-" + self.variant

    def aliases(self):
        for name in (self.iso, self.ansi):
            yield name
            yield name + "-" + self.variant


# Manufacturer product records and scope in 04-Reuse-and-evidence.md.
REFERENCES = (
    Insert("CNMG 12 04 08", "CNMG 432", "MF 2220", 12.7, 80, 0.7938),
    Insert("DCMT 11 T3 04", "DCMT 3(2.5)1", "UM 235", 9.525, 55, 0.3969),
    Insert("CNMG 12 04 04", "CNMG 431", "MF 2015", 12.7, 80, 0.3969),
    Insert("CCGT 06 02 02", "CCGT 2(1.5)0", "UM 1125", 6.35, 80, 0.2),
    Insert("CCGT 06 02 04", "CCGT 2(1.5)1", "UM 1515", 6.35, 80, 0.3969),
    Insert("CCGT 09 T3 02", "CCGT 3(2.5)0", "UM 1125", 9.525, 80, 0.2),
    Insert("CCGT 09 T3 04", "CCGT 3(2.5)1", "UM 1125", 9.525, 80, 0.3969),
    Insert("CCGT 09 T3 08", "CCGT 3(2.5)2", "UM 1515", 9.525, 80, 0.7938),
    Insert("CCMT 09 T3 08", "CCMT 3(2.5)2", "MR 2015", 9.525, 80, 0.7938),
    Insert("DCMT 11 T3 08", "DCMT 3(2.5)2", "PF 4425", 9.525, 55, 0.7938),
    Insert("DNMG 15 06 04", "DNMG 441", "SMC 1115", 12.7, 55, 0.3969),
    Insert("DNMG 15 06 08", "DNMG 442", "MM 1125", 12.7, 55, 0.7938),
    Insert("VNMG 16 04 04", "VNMG 331", "LC 1525", 9.525, 35, 0.3969),
    Insert("VNMG 16 04 08", "VNMG 332", "MM 2025", 9.525, 35, 0.7938),
)


def lookup(text):
    """Only unambiguous complete matches. Never assume a chipbreaker or grade."""
    if not text.isascii():
        return None
    query = "".join(text.upper().split())
    matches = [
        r for r in REFERENCES if any(query == alias.replace(" ", "") for alias in r.aliases())
    ]
    return matches[0] if len(matches) == 1 else None
