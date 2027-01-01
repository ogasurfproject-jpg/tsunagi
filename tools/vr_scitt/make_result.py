"""The result file (outsider-check-result/1) from the report of vr_scitt_03.py:

    python3 -I -B make_result.py REPORT.json SOURCE SIGNER_IDENTITY CHECKED_AT OUT.json

Nothing is decided here. The verdicts, steps and readings are copied from the report."""
import json
import re
import sys

PACK = "8043b0f744b5f2cd9342edc09094f85aeebfea443e9c26bf20801ceaf597444f"
FILES = ["verdicts/current/v1.record.json", "verdicts/late-correction/v1.record.json", "verdicts/late-correction/v2.record.json",
         "verdicts/unrecognized/v1.record.json", "altered-1", "altered-2", "altered-3"]


def result(report, source, identity, at):
    if report["pack_sha256"] != PACK:
        raise ValueError("the report is about other files")
    if [r["file"] for r in report["records"]] != FILES:
        raise ValueError("the report does not hold the seven records in their order")
    for r in report["records"]:
        if r["verdict"] not in ("accept", "held", "reject") or len(r["steps"]) != 3 \
                or not set(r["steps"]) <= {"PASS", "FAIL", "NOT RUN"}:
            raise ValueError("no answer about " + r["file"])
    if not re.fullmatch(r"https://github\.com/ogasurfproject-jpg/tsunagi/blob/[0-9a-f]{40}/tools/vr_scitt/vr_scitt_03\.py", source):
        raise ValueError("the source is not at a fixed commit")
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", at):
        raise ValueError("the time")
    return {"format": "outsider-check-result/1", "pack_sha256": PACK,
            "records": [{k: r[k] for k in ("file", "verdict", "steps", "rule")} for r in report["records"]],
            "software": {"name": "vr_scitt_03", "written_by": "Toshikatsu Oga", "source": source},
            "builder": {"name": "Toshikatsu Oga", "officer": False, "box_access_during_build": False},
            "offline": True, "readings": report["readings"], "signer_identity": identity, "checked_at": at}


def main(argv):
    with open(argv[0], encoding="utf-8") as f:
        out = result(json.load(f), *argv[1:4])
    with open(argv[4], "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
