from policydrift.companies import load_docs, select


def test_companies_yaml_complete():
    docs = load_docs()
    companies = {d.company_id for d in docs}
    assert len(companies) == 60 and "waze" in companies and "life360" not in companies
    assert len(docs) == 120
    for d in docs:
        assert d.same_as or d.urls, d.doc_id
        assert d.doc_type in ("privacy", "terms")
    ids = {d.doc_id for d in docs}
    for d in docs:
        if d.same_as:
            assert d.source_doc_id in ids


def test_pilot_selection():
    pilot = {d.company_id for d in select(load_docs(), pilot=True)}
    assert pilot == {"google", "meta", "zoom", "xfinity", "anthropic"}
