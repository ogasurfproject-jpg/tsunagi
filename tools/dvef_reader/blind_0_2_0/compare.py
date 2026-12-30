"""Holds our answers against the authors', case by case.

    python3 compare.py OURS.json THEIRS.json [OURS.json THEIRS.json ...]

Four fields of the verdict and, where the authors' file lists them, the five members that every gap has in ours. The authors' gaps
carry further members (link_key, allowed, actual), which the text 0.2.0 does not name. They are listed and not compared.
"""
import json
import sys

VERDICT = ("verdict", "score", "reason_code", "output_digest")
GAP = ("type", "subtype", "strength", "scope_ref", "digest")


def compare(ours, theirs):
    a, b = ({c["name"]: c for c in json.load(open(f, encoding="utf-8"))} for f in (ours, theirs))
    if list(a) != list(b):
        print("not the same cases")
        return True
    other = [n for n in a if any(a[n][k] != b[n][k] for k in VERDICT)]
    print(f"{len(a)} cases, the verdict differs in {len(other)}", *other)
    if not all("gaps" in c for c in b.values()):
        print("  their file has no gaps")
        return bool(other)
    core = {n: [[[g[k] for k in GAP] for g in c[n]["gaps"]] for c in (a, b)] for n in a}
    gaps = [n for n, (x, y) in core.items() if x != y]
    more = sorted({k for c in b.values() for g in c["gaps"] for k in g} - set(GAP))
    print(f"  {sum(len(x) for x, _ in core.values())} gaps, they differ in {len(gaps)} cases", *gaps)
    print("  further members in theirs:", *more)
    print("  cases with gaps that these five members do not tell apart:", *(n for n, (x, _) in core.items() if len({json.dumps(g) for g in x}) < len(x)))
    return bool(other or gaps)


if __name__ == "__main__":
    files = sys.argv[1:]
    sys.exit(any([compare(*files[i:i + 2]) for i in range(0, len(files), 2)]))
