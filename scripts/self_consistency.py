"""Re-run ~10% of 4a batches (fresh calls, separate cache tag) and report label agreement."""
import hashlib, random, sys
sys.path.insert(0, ".")
from policydrift import analysis as A
from policydrift.companies import load_docs, select
from policydrift.llm_client import LLMClient

docs = [d.doc_id for d in select(load_docs(), None, True) if not d.same_as]
jobs = []
for d in docs:
    for i, ta, a, j, tb, b in A.pairs_for(d):
        for bi, batch in enumerate(A.batch_hunks(A.build_hunks(a, b))):
            user = (f"Document: {d.replace('__', ' ')}\nOLD version captured {ta[:8]}, NEW version captured {tb[:8]}.\n\n"
                    + "\n".join(h.render() for h in batch))
            jobs.append((d, i, j, bi, user))
random.Random(7).shuffle(jobs)
sample = jobs[: max(1, len(jobs) // 10)]
llm = LLMClient()
n = imp = cat = sub = 0
for d, i, j, bi, user in sample:
    bh = hashlib.sha1(user.encode()).hexdigest()[:10]
    tag = f"4a_{A.PROMPT_VERSION}_{d}_v{i}-v{j}_b{bi}_{bh}"
    r1 = {c["hunk_id"]: c for c in llm.complete(A.SYSTEM_4A, user, A.SCHEMA_4A, tag=tag)["changes"]}
    r2 = {c["hunk_id"]: c for c in llm.complete(A.SYSTEM_4A, user + "\n", A.SCHEMA_4A, tag=tag + "_sc1")["changes"]}
    for h in r1.keys() & r2.keys():
        n += 1
        imp += r1[h]["impact"] == r2[h]["impact"]
        cat += r1[h]["category"] == r2[h]["category"]
        sub += r1[h]["is_substantive"] == r2[h]["is_substantive"]
print(f"batches re-run: {len(sample)}/{len(jobs)}; hunks compared: {n}")
print(f"agreement: impact {imp/n:.1%}, category {cat/n:.1%}, is_substantive {sub/n:.1%}")
