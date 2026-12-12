from policydrift.analysis import SCHEMA_4A, batch_hunks, build_hunks, grounded

OLD = "# Data\nWe collect your name. We collect your email. We keep data for 30 days. We do not sell data.\n# Rights\nYou may delete your account."
NEW = "# Data\nWe collect your name. We collect your email. We keep data for 3 years. We do not sell data.\n# Rights\nYou may delete your account. We may use your content to train AI models."


def test_hunks_have_heading_context_and_sides():
    hs = build_hunks(OLD, NEW, merge_gap=0)
    assert len(hs) == 2
    assert hs[0].heading == "Data" and hs[0].old == ["We keep data for 30 days."] and hs[0].new == ["We keep data for 3 years."]
    assert hs[0].before[-1] == "We collect your email." and hs[0].after[0] == "We do not sell data."
    assert hs[1].heading == "Rights" and hs[1].old == [] and "train AI" in hs[1].new[0]


def test_batching_and_grounding():
    hs = build_hunks(OLD, NEW, merge_gap=0)
    assert sum(len(b) for b in batch_hunks(hs, budget=10)) == 2
    assert grounded("we keep data for 3 years", NEW) is True
    assert grounded("we keep data forever", NEW) is False
    assert grounded(None, NEW) is None
    assert SCHEMA_4A["properties"]["changes"]["items"]["additionalProperties"] is False
