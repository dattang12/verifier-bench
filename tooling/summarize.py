#!/usr/bin/env python3
"""Summarize Harbor trial results. STATUS: UNTESTED. NOT RUN.

Usage:
  summarize.py JOBS_ROOT [--md OUT.md] [--json OUT.json]   per-task report
  summarize.py --reward-of DIR    print the reward of the trial(s) under DIR
                                  ("0", "1", a mean if several, or "ERR")
  summarize.py --spent JOBS_ROOT  print total reported cost in USD

Harbor's result-file schema is ASSUMED (no docs were installed when this was
written): one result.json per trial somewhere under the jobs dir. Each value
is looked up under several candidate key paths, and missing values are
reported as n/a, never guessed. Adjust KEYS below after looking at a real
result.json.

Report per task: trials, passes, pass@1 (mean binary reward), mean steps,
total and mean cost, timeouts, errors, and a flag:
  ALWAYS_0   no trial passed (too hard, or a broken task: inspect)
  ALWAYS_1   every trial passed (too easy: no learning signal)
  IN_TARGET  pass@1 within 10%..60%
Overall: mean pass@1, yield (share of tasks with mixed results), tasks in
target, total cost.
"""

import argparse
import glob
import json
import os
import sys

KEYS = {
    "reward": [("verifier_result", "rewards", "reward"), ("verifier_result", "reward"),
               ("rewards", "reward"), ("reward",)],
    "task": [("task_name",), ("task_id",), ("task", "name"), ("config", "task", "path")],
    "cost": [("agent_result", "cost_usd"), ("agent_result", "total_cost_usd"), ("cost_usd",)],
    "tokens_in": [("agent_result", "n_input_tokens"), ("n_input_tokens",)],
    "tokens_out": [("agent_result", "n_output_tokens"), ("n_output_tokens",)],
    "steps": [("agent_result", "n_steps"), ("agent_result", "metadata", "n_turns"), ("n_steps",)],
    "exception": [("exception_info", "exception_type"), ("exception_info", "type"), ("exception",)],
}


def dig(obj, paths):
    for path in paths:
        cur = obj
        for k in path:
            if isinstance(cur, dict) and k in cur:
                cur = cur[k]
            else:
                cur = None
                break
        if cur is not None:
            return cur
    return None


def is_trial_result(obj):
    return isinstance(obj, dict) and (dig(obj, KEYS["reward"]) is not None or "verifier_result" in obj
                                      or "agent_result" in obj or "exception_info" in obj)


def load_trials(root):
    trials = []
    for path in glob.glob(os.path.join(root, "**", "result.json"), recursive=True):
        try:
            with open(path, encoding="utf-8") as fh:
                obj = json.load(fh)
        except (OSError, ValueError):
            continue
        if not is_trial_result(obj):
            continue  # probably a job-level summary
        tdir = os.path.dirname(path)
        reward = dig(obj, KEYS["reward"])
        if reward is None:  # fall back to the verifier's own file
            for cand in ("verifier/reward.txt", "logs/verifier/reward.txt"):
                p = os.path.join(tdir, cand)
                if os.path.exists(p):
                    try:
                        reward = float(open(p).read().strip())
                    except ValueError:
                        pass
        steps = dig(obj, KEYS["steps"])
        if steps is None:
            for cand in ("agent/trajectory.json", "trajectory.json"):
                p = os.path.join(tdir, cand)
                if os.path.exists(p):
                    try:
                        traj = json.load(open(p, encoding="utf-8"))
                        steps = len(traj.get("steps", [])) if isinstance(traj, dict) else len(traj)
                    except (OSError, ValueError):
                        pass
                    break
        task = dig(obj, KEYS["task"])
        if isinstance(task, str) and "/" in task:
            task = task.rstrip("/").split("/")[-1]
        if not task:
            task = os.path.basename(tdir).split("__")[0]
        exc = dig(obj, KEYS["exception"])
        trials.append({
            "task": task,
            "reward": None if reward is None else float(reward),
            "cost": dig(obj, KEYS["cost"]),
            "tokens_in": dig(obj, KEYS["tokens_in"]),
            "tokens_out": dig(obj, KEYS["tokens_out"]),
            "steps": steps,
            "timeout": bool(exc and "timeout" in str(exc).lower()),
            "error": str(exc) if exc and "timeout" not in str(exc).lower() else None,
            "path": tdir,
        })
    return trials


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def fmt(x, nd=2):
    if x is None:
        return "n/a"
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def report(trials):
    by_task = {}
    for t in trials:
        by_task.setdefault(t["task"], []).append(t)
    rows = []
    for task, ts in sorted(by_task.items()):
        scored = [t for t in ts if t["reward"] is not None]
        passes = sum(1 for t in scored if t["reward"] >= 1.0)
        n = len(scored)
        p = passes / n if n else None
        costs = [t["cost"] for t in ts if isinstance(t["cost"], (int, float))]
        if n == 0:
            flag = "NO_DATA"
        elif passes == 0:
            flag = "ALWAYS_0"
        elif passes == n:
            flag = "ALWAYS_1"
        elif 0.10 <= p <= 0.60:
            flag = "IN_TARGET"
        else:
            flag = "OUT_OF_TARGET"
        rows.append({
            "task": task, "trials": len(ts), "scored": n, "passes": passes, "pass_at_1": p,
            "mean_steps": mean([t["steps"] for t in ts]),
            "cost_total": sum(costs) if costs else None,
            "cost_mean": mean(costs) if costs else None,
            "timeouts": sum(t["timeout"] for t in ts),
            "errors": sum(1 for t in ts if t["error"]),
            "unscored": len(ts) - n,
            "flag": flag,
        })
    scored_rows = [r for r in rows if r["scored"]]
    overall = {
        "tasks": len(rows),
        "mean_pass_at_1": mean([r["pass_at_1"] for r in scored_rows]),
        "yield": (sum(1 for r in scored_rows if 0 < r["passes"] < r["scored"]) / len(scored_rows)) if scored_rows else None,
        "in_target": sum(1 for r in rows if r["flag"] == "IN_TARGET"),
        "always_0": [r["task"] for r in rows if r["flag"] == "ALWAYS_0"],
        "always_1": [r["task"] for r in rows if r["flag"] == "ALWAYS_1"],
        "cost_total": sum(r["cost_total"] for r in rows if r["cost_total"] is not None) if rows else None,
        "trials": len(trials),
    }
    return rows, overall


def to_markdown(rows, overall):
    out = ["| task | trials | passes | pass@1 | mean steps | cost total ($) | timeouts | errors | flag |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['task']} | {r['trials']} | {r['passes']} | {fmt(r['pass_at_1'])} | "
                   f"{fmt(r['mean_steps'], 1)} | {fmt(r['cost_total'])} | {r['timeouts']} | {r['errors']} | {r['flag']} |")
    out += [
        "",
        f"- mean pass@1 across tasks: {fmt(overall['mean_pass_at_1'])}",
        f"- yield (share of tasks with mixed results): {fmt(overall['yield'])}",
        f"- tasks in the 10%-60% target band: {overall['in_target']} / {overall['tasks']}",
        f"- tasks at 0%: {', '.join(overall['always_0']) or 'none'}",
        f"- tasks at 100%: {', '.join(overall['always_1']) or 'none'}",
        f"- total reported cost: ${fmt(overall['cost_total'])} over {overall['trials']} trials",
    ]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?")
    ap.add_argument("--reward-of")
    ap.add_argument("--spent")
    ap.add_argument("--md")
    ap.add_argument("--json")
    a = ap.parse_args()

    if a.reward_of:
        rewards = [t["reward"] for t in load_trials(a.reward_of) if t["reward"] is not None]
        if not rewards:
            print("ERR")
        elif len(rewards) == 1:
            print(f"{rewards[0]:g}")
        else:
            print(f"{sum(rewards) / len(rewards):g}")
        return 0
    if a.spent:
        costs = [t["cost"] for t in load_trials(a.spent) if isinstance(t["cost"], (int, float))]
        print(f"{sum(costs):.4f}")
        return 0
    if not a.root:
        ap.error("give JOBS_ROOT, --reward-of DIR or --spent DIR")
    trials = load_trials(a.root)
    if not trials:
        print(f"no trial result.json files found under {a.root}", file=sys.stderr)
        return 1
    rows, overall = report(trials)
    md = to_markdown(rows, overall)
    print(md)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write(md)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"tasks": rows, "overall": overall}, fh, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
