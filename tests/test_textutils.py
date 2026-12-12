from policydrift.textutils import english_ratio, normalize, split_sentences, strip_date_lines, text_hash


def test_normalize_quotes_bullets_whitespace():
    raw = "“Hello”   world’s\n\n\n•  item one\n· item two\r\n"
    assert normalize(raw) == "\"Hello\" world's\n\n- item one\n- item two"


def test_nfkc():
    assert normalize("ﬁle") == "file"  # 'fi' ligature


def test_strip_date_lines():
    t = "# Policy\nLast updated: March 3, 2022\nWe collect data.\nEffective Date: 2023-01-05\nMore text."
    out = strip_date_lines(t)
    assert "2022" not in out and "2023" not in out
    assert "We collect data." in out and "More text." in out


def test_strip_date_lines_keeps_body_sentences_with_dates():
    body = "Since January 1, 2020, residents of California have additional rights under the CCPA described below in this section."
    assert strip_date_lines(body) == body


def test_split_sentences_abbreviations():
    t = "We share data with partners, e.g. advertisers. We comply with U.S. law. You may opt out at any time!"
    assert split_sentences(t) == [
        "We share data with partners, e.g. advertisers.",
        "We comply with U.S. law.",
        "You may opt out at any time!",
    ]


def test_split_sentences_lines_and_headings():
    t = "## Sharing\n- To vendors.\nWe do not sell data. We may share it."
    assert split_sentences(t) == ["## Sharing", "- To vendors.", "We do not sell data.", "We may share it."]


def test_hash_stable():
    assert text_hash("abc") == text_hash("abc") != text_hash("abd")


def test_english_ratio():
    assert english_ratio("We collect the information that you provide to us.") > 0.3
    assert english_ratio("Recopilamos la información que usted nos proporciona.") < 0.15


def test_normalize_unwraps_hard_wrapped_paragraphs():
    from policydrift.textutils import normalize
    t = ("Service(s) will be provided to you and all persons who use the Service and/or Xfinity\n"
         "Equipment on the terms set forth in this\nAgreement, by an affiliate providing such service (\"Comcast,\" or\n"
         "\"our\").\n## Contact Us\nYou can contact us.\n- item one\n- item two")
    out = normalize(t).split("\n")
    assert out[0].endswith('("Comcast," or "our").')
    assert out[1:] == ["## Contact Us", "You can contact us.", "- item one", "- item two"]
