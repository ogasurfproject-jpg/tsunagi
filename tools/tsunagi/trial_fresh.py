"""Trial only: one registered row reads many seeds of fresh cases in its own job. Prints counts and case numbers."""
import hashlib, importlib.util, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rb", os.path.join(HERE, "run_board.py"))
rb = importlib.util.module_from_spec(spec); spec.loader.exec_module(rb)
iid, many = sys.argv[1], int(sys.argv[2])
orig = rb.fresh_cases


def loop(s, heads, dirs, vectors, rows, snap=None):
    tot, bad, out = {}, {}, None
    for r in rows:
        print("row", r["implementation"], r["corpus"], r.get("status"), r.get("reproduced"), r.get("expected_total"), r.get("reason") or "")
    for k in range(many):
        rb.FRESH_SEED = hashlib.sha256(b"trial-2027-01-02 %d" % k).hexdigest()
        out = orig(s, heads, dirs, vectors, rows, snap)
        for c in out["corpora"]:
            for i, v in c["skipped"].items():
                print("skipped", k, c["corpus"], i, v)
            for r in c["rows"]:
                t = tot.setdefault(c["corpus"], [0, 0]); t[0] += r["right"]; t[1] += r["of"]
                if r["right"] != r["of"] or r.get("extra"):
                    print("wrong", k, c["corpus"], [w["case"] for w in r["wrong"]], r["of"] - r["right"], r.get("extra"))
        if k % 10 == 9:
            print("seeds", k + 1, flush=True)
    for c, (a, b) in tot.items():
        print("TOTAL", iid, c, a, "of", b)
    return out


rb.fresh_cases = loop
sys.argv = ["run_board.py", "--only", iid, "--no-differential", "--no-ledger-vlc", "--no-octa-vlc", "--fresh-seed", "0" * 64,
            "--out", tempfile.mkdtemp()]
sys.exit(rb.main())
