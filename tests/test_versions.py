from conftest import FIXTURES
from policydrift.diffing import compare
from policydrift.extract import extract
from policydrift.textutils import text_hash
from policydrift.versions import SnapText, build_versions, threshold_sensitivity


def snap(ts, text, problem=None, n=None):
    from policydrift.textutils import words
    return SnapText(doc_id="ex__privacy", timestamp=ts, url="https://example.com/privacy", compare_text=text,
                    n_words=n if n is not None else len(words(text)), hash=text_hash(text), problem=problem)


BASE = " ".join(f"Sentence number {i} explains how we handle personal data in detail." for i in range(300))


def test_runs_of_same_hash_form_one_version():
    s = [snap("20200101000000", BASE), snap("20200201000000", BASE), snap("20200301000000", BASE + " New clause added here.")]
    vs, xs = build_versions(s, noise_threshold=0.005)
    assert [v.first_seen for v in vs] == ["20200101000000", "20200301000000"]
    assert vs[0].n_snapshots == 2 and not xs


def test_tiny_in_sentence_edit_is_noise_but_new_sentence_is_not():
    tweak = BASE.replace("Sentence number 7 explains", "Sentence number 7 describes", 1)
    s = [snap("20200101000000", BASE), snap("20200201000000", tweak)]
    vs, _ = build_versions(s, noise_threshold=0.005)
    assert len(vs) == 1 and vs[0].n_noise_merged == 1
    vs0, _ = build_versions(s, noise_threshold=0.0)
    assert len(vs0) == 2


def test_quality_exclusions_and_short_vs_median():
    s = [snap("20200101000000", BASE), snap("20200201000000", "404 page", problem="not_found"),
         snap("20200301000000", BASE), snap("20200401000000", "Sentence number one only. " * 20)]
    vs, xs = build_versions(s)
    reasons = sorted(x.reason.split("(")[0] for x in xs)
    assert reasons == ["not_found", "short_vs_median"]
    assert len(vs) == 1


def test_revert_flagged():
    b = BASE + " Extra paragraph about advertising partners and data sharing."
    s = [snap("20200101000000", BASE), snap("20200201000000", b), snap("20200301000000", BASE)]
    vy, _ = build_versions(s, noise_threshold=0.005, collapse=False)  # yearly: a revert is real
    assert len(vy) == 3 and vy[2].reverts_to == 0
    vs, _ = build_versions(s, noise_threshold=0.005, collapse=True)
    assert len(vs) == 1 and vs[0].n_noise_merged == 1   # monthly: short-lived flicker folded
    s4 = s[:2] + [snap("20200215000000", b)] + s[2:]     # B lasts 2 snaps -> still flicker
    assert len(build_versions(s4, collapse=True)[0]) == 1
    s5 = s[:2] + [snap(f"2020021{i}000000", b) for i in range(3)] + s[2:]  # B lasts 4 snaps -> real
    vs5, _ = build_versions(s5, collapse=True)
    assert len(vs5) == 3 and vs5[2].reverts_to == 0


def test_sensitivity_monotonic():
    tweak = BASE.replace("number 3 explains", "number 3 describes", 1)
    s = [snap("20200101000000", BASE), snap("20200201000000", tweak)]
    sens = threshold_sensitivity(s)
    assert sens[0.0] == 2 and sens[0.005] == 1


def test_fixture_v1_v2_diff_detects_real_changes():
    a = extract((FIXTURES / "policy_v1.html").read_bytes()).compare_text
    b = extract((FIXTURES / "policy_v2.html").read_bytes()).compare_text
    st = compare(a, b)
    assert st.sentences_added >= 1          # AI training bullet
    assert st.sentences_modified + st.sentences_removed >= 2  # 'do not sell' removed, retention changed
    assert st.pct_changed > 0.01
