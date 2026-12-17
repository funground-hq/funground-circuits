r"""Lines lost when landing the open stacks (the integration check, #45).

Usage, from the repository, after merging:  python tools/integration/audit.py PRS LEAF...

PRS is a file of "head base" lines, branch names without circuits/ (main for main), e.g. from
  gh api "repos/funground-hq/funground-circuits/pulls?state=open&per_page=100" --jq ".[] | \"\(.head.ref) \(.base.ref)\""
LEAF... are the leaf branches merged. Each PR's own additions (its branch against where it left its base, less any other
PR it merged in) are counted once; with main's lines that gives how often each line should appear in HEAD. A stack
that rewrote its own lines lowers the count. Prints each shortfall: joined tuples, merged elif lines and files two
PRs add identically are expected; anything else was lost.
"""
import collections, subprocess, sys
def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout
base_of = dict(l.split() for l in open(sys.argv[1]))
prs = set()
for b in sys.argv[2:]:
    while b != "main":
        prs.add(b); b = base_of[b]
def ref(b): return "origin/main" if b == "main" else "origin/circuits/" + b
files = set()
for b in prs:
    files |= set(git("diff", "--name-only", git("merge-base", ref(base_of[b]), ref(b)).strip(), ref(b)).split())
files = sorted(f for f in files if f.endswith(".py") or f.endswith(".mjs"))
cache = {}
def is_anc(a, b):
    return subprocess.run(["git", "merge-base", "--is-ancestor", a, b]).returncode == 0
inside = {b: [o for o in base_of if o != b and is_anc(ref(o), ref(b))] for b in base_of}
def was_for(b, f):
    """what this PR's branch had before its own work: its fork from its base, and any other PR it merged in"""
    fork = git("merge-base", ref(base_of[b]), ref(b)).strip()
    was = lines(fork, f).copy()
    for o in inside[b]:
        for l, n in lines(ref(o), f).items():
            was[l] = max(was[l], n)
    return was
def lines(r, f):
    if (r, f) not in cache:
        cache[r, f] = collections.Counter(l.rstrip() for l in git("show", "%s:%s" % (r, f)).splitlines() if l.strip())
    return cache[r, f]
skip = {"", ")", "]", "}", "else:", "return out", "return None", "return True", "return False", '"""', "return"}
bad = 0
for f in files:
    expect = lines("origin/main", f).copy()
    for b in prs:
        have, was = lines(ref(b), f), was_for(b, f)
        for l, n in have.items():
            if n > was[l]: expect[l] += n - was[l]
    # a stack that itself rewrote a line it (or an ancestor) added: lower the expectation by what its own head lacks
    for leaf in sys.argv[2:]:
        chain, b = [], leaf
        while b != "main":
            chain.append(b); b = base_of[b]
        mine = lines("origin/main", f).copy()
        for b in chain:
            have, was = lines(ref(b), f), was_for(b, f)
            for l, n in have.items():
                if n > was[l]: mine[l] += n - was[l]
        head = lines(ref(leaf), f)
        for l in mine:
            if head[l] < mine[l]: expect[l] -= mine[l] - head[l]
    final = lines("HEAD", f)
    for l in expect:
        if final[l] < expect[l] and l.strip() not in skip:
            bad += 1; print("%s  -%d  %s" % (f, expect[l] - final[l], l.strip()[:130]))
print("shortfalls:", bad, "over PRs:", sorted(prs))
