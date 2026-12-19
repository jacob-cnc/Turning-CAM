from dataclasses import replace
from hashlib import sha256

import pytest

from turning.catalog import write_snapshot
from turning.domain import Block, Family
from turning.examples import journal, twin_start
from turning.planner import generate
from turning.post import draft, verify
from turning.replay import replay
from turning.report import assemble, main, setup
from turning.storage import save


def test_exact_block_sequence_and_terminal_notes():
    j = journal()
    op = j.operations[0]
    event = replace(op, id="stop", family=Family.BLOCK, block=Block("M0", j.units))
    end = replace(event, id="end", block=Block("G1 X0\n; pause here", j.units))
    result = generate(replace(j, operations=(event, op, end)))
    listing = draft(result)
    assert replay(result, listing).limitation
    for old, new in [
        ("; | M0", "; | M1"),
        ("; | G1 X0", "; | G1 X1"),
        ("; | ; pause here", "; | ; other"),
        ("; BLOCK operator event", "; BLOCK restored"),
    ]:
        assert old in listing.text
        with pytest.raises(ValueError, match="custom block"):
            verify(result, replace(listing, text=listing.text.replace(old, new)))
    lines = listing.text.splitlines()
    i = lines.index("; | M0")
    lines[i], lines[i + 1] = lines[i + 1], lines[i]
    with pytest.raises(ValueError, match="custom block"):
        verify(result, replace(listing, text="\n".join(lines)))


def test_annotation_integrity_and_evidence_binding():
    r = generate(twin_start())
    out = draft(r)
    ev = replay(r, out)
    assert ev.assumed_starts == 1 and ev.draft_sha256 == sha256(out.text.encode()).hexdigest()
    sheet = setup(r, ev)
    assert ev.draft_sha256 in sheet and "Synchronization intent only" in sheet
    changed = replace(r, job=replace(r.job, name="Different revision"))
    with pytest.raises(ValueError, match="another plan"):
        setup(changed, ev)
    with pytest.raises(ValueError, match="changed after replay"):
        assemble(r.job, sheet, replace(out, text=out.text + "\n"), ev)
    line = next(l for l in out.text.splitlines() if l.startswith("(SYNC "))
    for bad in (line[:-1], line + ")", line.replace("(SYNC", "(INVALID")):
        with pytest.raises(ValueError):
            verify(r, replace(out, text=out.text.replace(line, bad)))
    with pytest.raises(ValueError):
        verify(r, replace(out, text=""))


def test_regenerate_review_exactly_with_snapshot(tmp_path):
    job = journal()
    project = tmp_path / "part.json"
    review = tmp_path / "review.txt"
    snapshot = tmp_path / "tools.json"
    write_snapshot(snapshot, job.tools)
    save(project, job)
    args = [str(project), str(review), "--catalog", str(snapshot)]
    main(args)
    text = review.read_text(encoding="utf-8")
    assert "Tool snapshot" in text and "Draft SHA-256" in text
    assert sha256(text.split("\n\nDraft listing\n\n")[1].encode()).hexdigest() in text
    main([*args, "--check"])
    with pytest.raises(SystemExit):
        main([*args[:2], "--check"])
    for old, new in [("G18", "G17"), ("Offline review", "Approved")]:
        modified = text.replace(old, new)
        review.write_text(modified, encoding="utf-8")
        with pytest.raises(SystemExit):
            main([*args, "--check"])
        assert review.read_text(encoding="utf-8") == modified
    review.write_text(text, encoding="utf-8")
    save(project, replace(job, name="Later revision"))
    with pytest.raises(SystemExit):
        main([*args, "--check"])


def test_count_actual_cycles_and_assumed_start_events():
    from turning.examples import stepped

    job = stepped()
    op = replace(job.operations[2], cycle83=True, peck=5)
    for enabled, count in [(True, 1), (False, 0)]:
        r = generate(replace(job, operations=(replace(op, cycle83=enabled),)))
        listing = draft(r)
        ev = replay(r, listing)
        assert ev.assumed_starts == 1 and ev.peck_cycles == count
        sheet = setup(r, ev)
        assert ("G83 cycles expanded" in sheet) == enabled
        assert "Assumed starts 1" in sheet
