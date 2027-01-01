"""Verify 6.45: medians and ranges of gui-times.json (per project, step, version)."""
import json, statistics, sys
d = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "/home/user/aud/spd/gui-times.json"))
def med(v): 
    v = [x for x in v if x is not None]
    return f"{statistics.median(v):.3g} [{min(v):.3g}-{max(v):.3g}] n={len(v)}" if v else "-"
for key, vers in d.items():
    print("==", key)
    rows = {}
    for ver, runs in vers.items():
        for r in runs:
            if "error" in r: rows.setdefault(("ERROR", ""), {}).setdefault(ver, []).append(None); continue
            def put(name, val): rows.setdefault(name, {}).setdefault(ver, []).append(val)
            if "go_to_early" in r: put("Go to early call ms", r["go_to_early"].get("call_ms"))
            if "go_to" in r and "runs" in r["go_to"]:
                put("Go to 1st call ms", r["go_to"]["runs"][0]["call_ms"]); put("Go to 2nd+3rd call ms", r["go_to"]["runs"][1]["call_ms"]); put("Go to 2nd+3rd call ms", r["go_to"]["runs"][2]["call_ms"])
            if "check_diagram" in r and "runs" in r["check_diagram"]:
                for k, x in enumerate(r["check_diagram"]["runs"]): put("System Check call ms" + (" (1st)" if k == 0 else " (2nd,3rd)"), x["call_ms"])
                put("check text sha", r["check_diagram"].get("text_sha"))
            if "drop" in r and "runs" in r["drop"]:
                for x in r["drop"]["runs"]: put("drop release ms", x["release_ms"]); put("drop lines s", x["lines_s"])
            if "save_cycle" in r and "runs" in r["save_cycle"]:
                for x in r["save_cycle"]["runs"]: put("save ms", x["save_ms"]); put("head busy after save s", x["head_busy_after_save_s"]); put("Check after save ms", x["check_after_save_ms"])
            if "h014" in r and "check" in r["h014"]:
                for x in r["h014"]["check"]: put("H014 Check call ms", x["call_ms"])
                put("H014 Export dialog call ms", r["h014"]["export_dialog"]["call_ms"]); put("H014 Export total s", r["h014"]["export_dialog"]["total_s"])
            if "project_report" in r and "total_s" in r["project_report"]:
                pr = r["project_report"]; put("report total s", pr["total_s"]); put("report longest stall ms", pr["longest_ms"]); put("RSS after report MB", pr["rss_after_gc_mb"])
            if "close" in r and "after_close_gc_mb" in r["close"]:
                put("RSS before close MB", r["close"]["before_mb"]); put("RSS after close MB", r["close"]["after_close_gc_mb"])
            if "open_project" in r and "done_s" in r["open_project"]:
                put("open project until idle s", r["open_project"]["done_s"])
    for name, vv in rows.items():
        if name == "check text sha":
            print(f"  {name}: " + "; ".join(f"{v}: {sorted(set(x))}" for v, x in vv.items())); continue
        print(f"  {name:32s} " + " | ".join(f"{v}: {med(x)}" for v, x in sorted(vv.items())))
