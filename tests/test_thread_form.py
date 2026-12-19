from dataclasses import replace
from math import radians, sqrt, tan

import pytest

from turning.domain import FormType
from turning.examples import bore_thread, tapered_thread, twin_start
from turning.thread_form import Flats, basic_flats, from_flats, included, label, widths
from turning.threading import check, contour


@pytest.mark.parametrize("internal", [False, True])
@pytest.mark.parametrize("form", list(FormType))
def test_flat_widths_define_pitch_and_full_depth(form, internal):
    seed = bore_thread().operations[0].thread
    t = replace(
        seed, form=form, angle=included(form) or 52, taper=1 / 16 if form == FormType.NPT else 0
    )
    if form == FormType.CUSTOM:
        with pytest.raises(ValueError, match="custom"):
            basic_flats(form, t.pitch, internal)
        w = Flats(0.18, 0.3)
    else:
        w = basic_flats(form, t.pitch, internal)
    x = from_flats(t, internal, w, major=22)
    check(x, internal)
    if form in (FormType.INCH, FormType.METRIC):
        H = sqrt(3) * t.pitch / 2
        assert x.pitch_diameter == pytest.approx(22 - 0.75 * H)
        assert x.depth == pytest.approx(5 * H / 8)
    elif form != FormType.CUSTOM:
        height = (0.8 if form == FormType.NPT else 0.5) * t.pitch
        assert x.pitch_diameter == pytest.approx(22 - height)
        assert x.depth == pytest.approx(height)
    assert widths(x, internal).crest == pytest.approx(w.crest)
    assert widths(x, internal).root == pytest.approx(w.root)
    assert label(x, internal) == (
        "Operator dimensions" if form == FormType.CUSTOM else "Basic proportions"
    )
    edges = contour(x, internal)
    assert edges[0].a.real - edges[0].b.real == pytest.approx(w.crest / 2)
    assert edges[2].a.real - edges[2].b.real == pytest.approx(w.root)
    assert abs(x.pitch_diameter - x.diameter) * tan(
        radians(x.angle / 2)
    ) + w.crest == pytest.approx(x.pitch / 2)


@pytest.mark.parametrize("internal", [False, True])
def test_signed_diameter_at_reference_z(internal):
    base = tapered_thread().operations[-1].thread
    t = replace(base, z_start=-3, taper=(-1 if internal else 1) / 16)
    w = basic_flats(t.form, t.pitch, internal)
    x = from_flats(t, internal, w, pitch_at=(-19, 25))
    assert x.pitch_diameter == pytest.approx(26 if internal else 24)
    assert x.diameter == pytest.approx(x.pitch_diameter + (-1 if internal else 1) * x.depth)
    assert x.z_start == t.z_start and x.taper == t.taper


def test_input_guards_and_editing():
    t = twin_start().operations[0].thread
    for bad in (0, -1, t.pitch / 2, float("nan")):
        with pytest.raises(ValueError, match="flat"):
            from_flats(t, False, Flats(bad, 0.1))
    w = basic_flats(t.form, t.pitch, False)
    with pytest.raises(ValueError, match="axis"):
        from_flats(t, True, w, major=0.2)
    with pytest.raises(ValueError, match="one diameter"):
        from_flats(t, False, w, major=20, pitch_at=(0, 15))
    with pytest.raises(ValueError, match="finite"):
        check(replace(t, taper=float("nan")), False)
    x = from_flats(t, False, w)
    assert label(replace(x, pitch_diameter=x.pitch_diameter + 0.02), False) == "Operator dimensions"


@pytest.mark.parametrize("example", [twin_start, bore_thread, tapered_thread])
def test_pitch_line_measured_against_actual_nose_and_inclined_flanks(example):
    from math import cos, hypot

    from turning.thread_form import pitch_section

    j = example()
    op = j.operations[-1]
    t = op.thread
    tool = j.tools[-1]
    sign = -1 if op.internal else 1
    alpha = radians(t.angle / 2)
    slope = t.taper / 2
    # Tangent line at the round nose intercepts the pitch cone on either side.
    outward = t.depth - abs(t.pitch_diameter - t.diameter) / 2 - tool.nose * hypot(1, slope)
    half = outward * tan(alpha) + tool.nose / cos(alpha)
    skew = slope * sign * tan(alpha)
    left, right = pitch_section(t, op.internal, tool)
    assert left == pytest.approx(-half / (1 - skew), abs=1e-9)
    assert right == pytest.approx(half / (1 + skew), abs=1e-9)
    assert right - left < t.pitch / 2
    if not slope:
        # At shallow depth the pitch plane intercepts the nose arc itself.
        shallow = replace(t, depth=abs(t.pitch_diameter - t.diameter) / 2 + 0.02)
        a, b = pitch_section(shallow, op.internal, tool)
        assert b - a == pytest.approx(2 * sqrt(tool.nose**2 - (tool.nose - 0.02) ** 2), abs=1e-9)


def test_section_note_is_advisory_and_never_retargets_depth():
    from turning.planner import generate
    from turning.report import setup
    from turning.thread_form import section_note

    j = twin_start()
    op = j.operations[0]
    tool = j.tools[0]
    t = op.thread
    assert "unavailable" in section_note(t, False, replace(tool, included=55), j.units)
    r = generate(j)
    sheet = setup(r)
    assert "Difference -0.00624664 in" in sheet
    assert "Root depth drives motion" in sheet
    assert sheet.count("Usable start Z") == 1 and "Usable end Z" not in sheet
    other = replace(op, thread=replace(t, pitch_diameter=t.pitch_diameter + 0.01))
    changed = generate(replace(j, operations=(other,)))
    assert [s.command.path for s in r.stock.history] == [
        s.command.path for s in changed.stock.history
    ]


def test_usable_end_diameters_exclude_entry_and_runout():
    from turning.domain import Units
    from turning.planner import generate
    from turning.report import setup
    from turning.threading import summary

    job = tapered_thread()
    sheet = setup(generate(job))
    assert (
        "Usable end Z-1 · Crest Ø0.849901575 · Pitch Ø0.814468504 · Root Ø0.779035433 in" in sheet
    )
    t = replace(
        job.operations[-1].thread,
        z_start=2,
        z_end=-14,
        diameter=20,
        pitch_diameter=20.9,
        depth=0.9,
        taper=-1 / 16,
    )
    rows = summary(t, True, 0, Units.MM)
    assert "Usable start Z2 · Crest Ø20 · Pitch Ø20.9 · Root Ø21.8 mm" in rows
    assert "Usable end Z-14 · Crest Ø19 · Pitch Ø19.9 · Root Ø20.8 mm" in rows
