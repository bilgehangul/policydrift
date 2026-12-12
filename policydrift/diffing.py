"""Sentence-level then word-level diffs between two document versions."""
from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .textutils import split_sentences, words

MODIFIED_SIM = 0.6  # sentence pairs at least this similar count as 'modified', not remove+add


@dataclass
class DiffStats:
    sentences_added: int = 0
    sentences_removed: int = 0
    sentences_modified: int = 0
    words_added: int = 0
    words_removed: int = 0
    old_words: int = 0
    new_words: int = 0
    ops: list = field(default_factory=list, repr=False)  # (tag, old_idx_list, new_idx_list)

    @property
    def pct_changed(self) -> float:
        base = max(self.old_words, self.new_words, 1)
        return (self.words_added + self.words_removed) / (2 * base) if base else 0.0

    @property
    def has_sentence_change(self) -> bool:
        """True when whole sentences were added or removed (not just edited in place)."""
        return bool(self.sentences_added or self.sentences_removed)

    @property
    def identical(self) -> bool:
        return not (self.sentences_added or self.sentences_removed or self.sentences_modified)


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _pair_block(old: list[str], new: list[str]) -> list[tuple[int | None, int | None]]:
    """Greedy in-order pairing of sentences inside a 'replace' block."""
    pairs: list[tuple[int | None, int | None]] = []
    j_start = 0
    used_new: set[int] = set()
    for i, s in enumerate(old):
        best_j, best_r = None, MODIFIED_SIM
        for j in range(j_start, len(new)):
            r = _ratio(s, new[j])
            if r >= best_r:
                best_j, best_r = j, r
        if best_j is None:
            pairs.append((i, None))
        else:
            for j in range(j_start, best_j):  # skipped new sentences are additions
                pairs.append((None, j))
                used_new.add(j)
            pairs.append((i, best_j))
            used_new.add(best_j)
            j_start = best_j + 1
    for j in range(j_start, len(new)):
        if j not in used_new:
            pairs.append((None, j))
    return pairs


def word_delta(a: str, b: str) -> tuple[int, int]:
    wa, wb = words(a), words(b)
    sm = SequenceMatcher(None, wa, wb, autojunk=False)
    added = removed = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "delete"):
            removed += i2 - i1
        if tag in ("replace", "insert"):
            added += j2 - j1
    return added, removed


def compare_sentences(old: list[str], new: list[str]) -> DiffStats:
    st = DiffStats(old_words=sum(len(words(s)) for s in old), new_words=sum(len(words(s)) for s in new))
    sm = SequenceMatcher(None, old, new, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            st.sentences_removed += i2 - i1
            st.words_removed += sum(len(words(s)) for s in old[i1:i2])
            st.ops.append(("removed", list(range(i1, i2)), []))
        elif tag == "insert":
            st.sentences_added += j2 - j1
            st.words_added += sum(len(words(s)) for s in new[j1:j2])
            st.ops.append(("added", [], list(range(j1, j2))))
        else:
            for pi, pj in _pair_block(old[i1:i2], new[j1:j2]):
                if pi is not None and pj is not None:
                    st.sentences_modified += 1
                    a, r = word_delta(old[i1 + pi], new[j1 + pj])
                    st.words_added += a
                    st.words_removed += r
                    st.ops.append(("modified", [i1 + pi], [j1 + pj]))
                elif pi is not None:
                    st.sentences_removed += 1
                    st.words_removed += len(words(old[i1 + pi]))
                    st.ops.append(("removed", [i1 + pi], []))
                else:
                    st.sentences_added += 1
                    st.words_added += len(words(new[j1 + pj]))
                    st.ops.append(("added", [], [j1 + pj]))
    return st


def compare(old_text: str, new_text: str) -> DiffStats:
    return compare_sentences(split_sentences(old_text), split_sentences(new_text))
