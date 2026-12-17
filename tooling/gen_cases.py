#!/usr/bin/env python3
"""Generate hidden test cases, agent-visible examples and tokens for each task.

For every task in tasks/<id>/ this reads tests/task_config.json and:

  1. builds hidden inputs from the task's feature flags (one case per flag
     on its own, one plain case, then random mixes of 2-3 flags),
  2. runs the reference program (common/legacy_ref, in-process) to get the
     expected exit code, stdout, stderr and final work-dir files,
  3. writes tests/hidden/case_NNN/{case.json, tags.txt, input/, expected/},
  4. writes example inputs (different seed, no outputs) to
     environment/examples/ex_N/{input/, args.json},
  5. writes random tokens (judge + legacy lock) where they are still UNSET.

Usage:
  python3 tooling/gen_cases.py --all            # refuses to overwrite cases
  python3 tooling/gen_cases.py --task ID --force
  python3 tooling/gen_cases.py --all --check    # re-run reference, compare to stored cases

Every generated input stays inside what instruction.md documents and what
legacy-run accepts (file names, sizes, options), so every tested behavior is
discoverable by the agent.
"""

import argparse
import hashlib
import json
import random
import re
import secrets
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common"))
import legacy_ref  # noqa: E402

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MAX_FILES, MAX_TOTAL, MAX_ARGS, MAX_ARG_LEN = 32, 256 * 1024, 32, 256
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def csv_text(rows):
    import csv
    import io

    buf = io.StringIO(newline="")
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


# ---------------------------------------------------------------- invoicefmt
WORDS = ["widget", "bracket", "cable", "sensor", "valve", "gasket", "panel", "hinge",
         "filter", "switch", "adapter", "clamp", "spring", "bearing", "nozzle", "relay"]


def gen_invoicefmt(rng, fl, sw):
    rows = []
    for _ in range(rng.randint(3, 8)):
        rows.append([
            f"{rng.choice('ABCDEFGH')}{rng.choice('KLMNPQR')}-{rng.randint(100, 999)}",
            " ".join(rng.sample(WORDS, rng.randint(1, 2))),
            str(rng.randint(1, 20)),
            f"{rng.randint(1, 200)}.{rng.randint(0, 99):02d}",
        ])
    if "large_amounts" in fl:
        for r in rng.sample(rows, min(2, len(rows))):
            r[2], r[3] = str(rng.randint(100, 999)), f"{rng.randint(1000, 9999)}.{rng.randint(0, 99):02d}"
    if "half_cent_amounts" in fl:
        for r in rng.sample(rows, min(3, len(rows))):
            r[2], r[3] = str(rng.choice([1, 3, 5, 7])), f"{rng.randint(0, 50)}.{rng.randint(0, 99):02d}5"
    if "negative_qty" in fl:
        rng.choice(rows)[2] = str(-rng.randint(1, 5))
    if "long_descriptions" in fl:
        for r in rng.sample(rows, min(2, len(rows))):
            r[1] = " ".join(rng.sample(WORDS, 4)) + " assembly"
    if "quoted_fields" in fl:
        rng.choice(rows)[1] = f'{rng.choice(WORDS)}, {rng.choice(WORDS)} "deluxe"'
    if "ties_in_sort" in fl:
        twin = list(rng.choice(rows))
        twin[1] = rng.choice(WORDS)  # same sku and same amount, different description
        rows.insert(rng.randint(0, len(rows)), twin)
    lines = csv_text([["sku", "description", "qty", "unit_price"]] + rows).splitlines()
    if "malformed_rows" in fl:
        bad = rng.choice(["XX-1,missing qty", "ZZ-9,thing,two,1.00", "QQ-5,thing,3,abc",
                          "YY-2,thing,1,2.50,extra"])
        lines.insert(rng.randint(1, len(lines)), bad)
    if "empty_items" in fl:
        lines = lines[:1] + ([""] if rng.random() < 0.5 else [])
    name = rng.choice(["items.csv", "order.csv", "q3_items.csv"])
    args = [name]
    if "title_option" in fl:
        args += ["--title", rng.choice(["Acme Q3", "Northwind Repairs", "Job 1182"])]
    if "out_option" in fl:
        args += ["--out", rng.choice(["inv_out.txt", "bill.txt"])]
    return args, {name: ("\n".join(lines) + "\n").encode()}


# -------------------------------------------------------------------- logsum
COMPONENTS = ["db", "api", "auth", "cache", "queue", "billing", "search", "mailer"]
LEVELS, WEIGHTS = ["INFO", "DEBUG", "WARN", "ERROR", "FATAL"], [5, 3, 2, 2, 1]
MESSAGES = ["request done", "retrying", "slow query 812ms", "token expired", "cache miss",
            "connection reset", "job queued", "disk at 91%"]


def _stamp(sec):
    return f"2026-03-14T{8 + sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}Z"


def gen_logsum(rng, fl, sw):
    comps = rng.sample(COMPONENTS, rng.randint(3, 6))
    if "ties_in_components" in fl:
        k = rng.randint(2, min(4, len(comps)))
        n = k * rng.randint(2, 4)
        comp_seq = [comps[i % k] for i in range(n)]
    else:
        n = rng.randint(6, 18)
        comp_seq = [rng.choice(comps) for _ in range(n)]
    t = rng.randint(0, 3600)
    recs = []
    for i in range(n):
        t += rng.randint(1, 300)
        recs.append([_stamp(t), rng.choices(LEVELS, WEIGHTS)[0], comp_seq[i], rng.choice(MESSAGES)])
    if "unordered_timestamps" in fl:
        for _ in range(3):
            a, b = rng.randrange(n), rng.randrange(n)
            recs[a][0], recs[b][0] = recs[b][0], recs[a][0]
    if "warning_alias" in fl:
        for r in recs:
            if r[1] == "WARN" or rng.random() < 0.2:
                r[1] = "WARNING"
    if "mixed_case_levels" in fl:
        for r in rng.sample(recs, max(1, n // 3)):
            r[1] = rng.choice([r[1].lower(), r[1].capitalize()])
    lines = [f"{r[0]} {r[1]} {r[2]}: {r[3]}" for r in recs]
    if "continuation_lines" in fl:
        for _ in range(rng.randint(1, 3)):
            pos = rng.randint(1, len(lines))
            lines.insert(pos, rng.choice(["    at billing.charge(billing.py:88)", "\tcaused by: timeout",
                                          "  retry 2/3"]))
    if "unparsable_lines" in fl:
        for _ in range(rng.randint(1, 2)):
            lines.insert(rng.randint(0, len(lines)), rng.choice([
                "garbage line without format",
                "2026-03-14 08:00:00 INFO db: space instead of T",
                "2026-03-14T08:00:00Z TRACE db: unknown level",
            ]))
    if "empty_log" in fl:
        lines = [] if rng.random() < 0.5 else ["", ""]
    name = rng.choice(["app.log", "service.log"])
    args = [name]
    if "top_arg" in fl:
        args += ["--top", str(rng.randint(1, 4))]
    if "min_level_arg" in fl:
        args += ["--min-level", rng.choice(["WARN", "ERROR", "INFO", "warn"])]
    text = "\n".join(lines) + ("\n" if lines else "")
    return args, {name: text.encode()}


# ------------------------------------------------------------------ csvrecon
def gen_csvrecon(rng, fl, sw):
    key_col, amt_col = "id", "amount"
    if "custom_columns" in fl:
        key_col, amt_col = rng.choice([("ref", "total"), ("invoice_no", "value")])
    keys, want = set(), rng.randint(4, 9)
    while len(keys) < want:
        if "numeric_keys" in fl:
            keys.add(str(rng.choice([rng.randint(1, 9), rng.randint(10, 99), rng.randint(100, 999)])))
        else:
            keys.add(f"{rng.choice('ABCD')}{rng.randint(100, 999)}")
    keys = sorted(keys)
    rng.shuffle(keys)

    def amt():
        return f"{rng.randint(1, 999)}.{rng.randint(0, 99):02d}"

    left = {k: amt() for k in keys}
    right = dict(left)
    lraw = {k: k for k in keys}
    rraw = {k: k for k in keys}
    if "extra_decimals" in fl:
        for k in rng.sample(keys, 2):
            left[k] = right[k] = f"{rng.randint(1, 99)}.{rng.randint(0, 99):02d}5"
    if "all_matched" not in fl:
        for k in rng.sample(keys, rng.randint(1, 2)):
            right[k] = f"{float(left[k]) + rng.choice([1.0, -2.5, 0.37]):.2f}"
        if "only_one_side" in fl:
            gone = rng.choice(keys)
            del right[gone], rraw[gone]
            new = "999" if "numeric_keys" in fl else "Z999"
            right[new], rraw[new] = amt(), new
    if "near_tolerance" in fl:
        a, b = rng.sample([k for k in keys if k in right], 2)
        right[a] = f"{float(left[a]) + 0.01:.2f}"
        right[b] = f"{float(left[b]) - 0.02:.2f}"
    if "key_whitespace_case" in fl:
        for k in rng.sample([k for k in keys if k in rraw], 2):
            rraw[k] = rng.choice([" " + k.lower() + " ", k.lower(), k + " "])
    if "leading_zeros" in fl:
        for k in rng.sample([k for k in keys if k in rraw], 2):
            rraw[k] = "00" + k.strip()
    header_extra = "quoted_fields" in fl

    def rows_for(side, raw):
        out = []
        for k in raw:
            row = [raw[k], side[k]]
            if header_extra:
                row.append(rng.choice(["paid, late", 'see "note"', "ok", "split, 2 parts"]))
            out.append(row)
        rng.shuffle(out)
        return out

    lrows, rrows = rows_for(left, lraw), rows_for(right, rraw)
    if "duplicate_keys" in fl:
        dup = list(rng.choice(lrows))
        dup[1] = amt()
        lrows.insert(rng.randint(0, len(lrows)), dup)
    if "bad_amount" in fl:
        rng.choice(rrows)[1] = rng.choice(["12.x", "", "1,000.00"])
    header = [key_col, amt_col] + (["memo"] if header_extra else [])
    lname, rname = rng.choice([("left.csv", "right.csv"), ("ledger.csv", "bank.csv")])
    files = {lname: csv_text([header] + lrows).encode(), rname: csv_text([header] + rrows).encode()}
    args = [lname, rname]
    if "custom_columns" in fl:
        args += ["--key", key_col, "--amount", amt_col]
    return args, files


# ------------------------------------------------------------------- invroll
WAREHOUSES = ["north", "south", "east", "west", "dock7", "annex"]
UNICODE_WH = ["Zürich", "Malmö", "Kraków", "São-Paulo"]


def gen_invroll(rng, fl, sw):
    whs = rng.sample(WAREHOUSES, rng.randint(2, 4))
    if "unicode_names" in fl:
        whs[0] = rng.choice(UNICODE_WH)
    skus = [f"{rng.choice(['AB', 'CD', 'EF', 'GH'])}-{rng.randint(10, 99)}" for _ in range(rng.randint(3, 6))]

    def cost():
        return rng.choice([f"{rng.randint(1, 80)}.{rng.randint(0, 99):02d}",
                           f"{rng.randint(1, 9)}.{rng.randint(0, 9999):04d}"])

    recs = [[rng.choice(whs), rng.choice(skus), str(rng.randint(1, 50)), cost()]
            for _ in range(rng.randint(5, 14))]
    if "sku_case_mix" in fl:
        for r in rng.sample(recs, 2):
            r[1] = r[1].lower()
    if "negative_qty" in fl:
        rng.choice(recs)[2] = str(-rng.randint(1, 9))
    if "zero_groups" in fl:
        recs.append(["spare", rng.choice(skus), "0", cost()])
    if "value_ties" in fl:
        q, c = str(rng.randint(2, 9)), f"{rng.randint(1, 20)}.50"
        recs += [["tie-a", "TT-01", q, c], ["tie-b", "TT-02", q, c]]
    lines = []
    for r in recs:
        if "padded_fields" in fl and rng.random() < 0.4:
            lines.append(" " + " | ".join(r) + " ")
        else:
            lines.append("|".join(r))
    rng.shuffle(lines)
    if "comments_blank" in fl:
        for text in [f"{sw['comment_prefix']} stock count week 11", "", f"{sw['comment_prefix']}checked"]:
            lines.insert(rng.randint(0, len(lines)), text)
    if "other_comment_prefix" in fl:
        other = ";" if sw["comment_prefix"] == "#" else "#"
        lines.insert(rng.randint(0, len(lines)), f"{other} note from audit")
    if "bad_line" in fl:
        lines.insert(rng.randint(0, len(lines)), rng.choice(["north|AB-12|five|2.00", "north|AB-12|3",
                                                             "|AB-12|3|1.00"]))
    if "empty_file" in fl:
        lines = [] if rng.random() < 0.5 else [f"{sw['comment_prefix']} nothing yet"]
    name = rng.choice(["stock.txt", "count.txt"])
    args = [name]
    if "by_sku" in fl:
        args += ["--by", "sku"]
    elif rng.random() < 0.3:
        args += ["--by", "warehouse"]
    if "out_option" in fl:
        args += ["--out", "summary.json"]
    text = "\n".join(lines) + ("\n" if lines else "")
    return args, {name: text.encode()}


# ---------------------------------------------------------------- schedmerge
TITLES = ["Standup", "Design review", "Lunch", "1:1", "Planning", "Gym", "Focus", "Retro", "Interview"]


def _hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def gen_schedmerge(rng, fl, sw):
    # Base entries sit in distinct (day, even hour) slots and end within the
    # hour, so the plain case has no overlaps. Additions use hour+1 windows.
    weekdays = DAYS[:5] + (["Sun"] if "sunday_entries" in fl else [])
    slots = rng.sample([(d, h) for d in weekdays for h in (8, 10, 12, 14, 16, 18)], rng.randint(4, 9))
    base = []
    for d, h in slots:
        s = h * 60 + rng.choice([0, 15])
        base.append([d, s, s + rng.choice([15, 30, 45]), rng.choice(TITLES)])
    extra = []
    if "overlaps" in fl:
        e = rng.choice(base)
        extra.append([e[0], e[1] + 10, e[1] + 70, rng.choice(TITLES)])
    if "same_start" in fl:
        e = rng.choice(base)
        extra.append([e[0], e[1], e[1] + rng.choice([20, 50]), rng.choice(TITLES)])
    if "touching" in fl:
        e = rng.choice(base)
        extra.append([e[0], e[2], e[2] + 30, rng.choice(TITLES)])
    lines = [f"{d} {_hm(s)}-{_hm(e)} {t}" for d, s, e, t in base + extra]
    if "midnight" in fl:
        lines.append(rng.choice(["Fri 22:30-01:00 Deploy", "Wed 23:15-00:00 Backup", "Sun 21:00-02:30 Migration"]))
    if "noon_midnight_times" in fl:
        lines += ["Sat 12:00-12:30 Brunch", "Sat 00:00-00:45 Night shift"]
    if "invalid_lines" in fl:
        lines.insert(rng.randint(0, len(lines)), rng.choice(["Mun 09:00-10:00 Typo", "Tue 9:00-10:00 Short",
                                                             "Wed 25:00-26:00 Bad", "Thu 10:00-10:00 Zero"]))
    rng.shuffle(lines)
    if "comments" in fl:
        lines.insert(0, "# team calendar")
        lines.insert(rng.randint(1, len(lines)), "")
    if "multi_file" in fl:
        k = rng.randint(2, 3)
        names = ["a.sched", "b.sched", "c.sched"][:k]
        parts = {n: [] for n in names}
        for i, line in enumerate(lines):
            parts[names[i % k]].append(line)
    else:
        names = [rng.choice(["week.sched", "team.sched"])]
        parts = {names[0]: lines}
    files = {n: ("\n".join(v) + ("\n" if v else "")).encode() for n, v in parts.items()}
    args = list(names)
    if "out_option" in fl:
        args += ["--out", "combined.sched"]
    return args, files


GENERATORS = {
    "invoicefmt": gen_invoicefmt,
    "logsum": gen_logsum,
    "csvrecon": gen_csvrecon,
    "invroll": gen_invroll,
    "schedmerge": gen_schedmerge,
}


# --------------------------------------------------------------------- driver
def validate(args, files):
    assert len(args) <= MAX_ARGS and all(len(a) <= MAX_ARG_LEN for a in args), "args exceed legacy-run limits"
    assert len(files) <= MAX_FILES, "too many files for legacy-run"
    assert sum(len(v) for v in files.values()) <= MAX_TOTAL, "inputs too large for legacy-run"
    for n in files:
        assert NAME_RE.fullmatch(n), f"file name not accepted by legacy-run: {n}"


def fingerprint(args, files):
    h = hashlib.sha256(json.dumps(args).encode())
    for k in sorted(files):
        h.update(k.encode() + b"\0" + hashlib.sha256(files[k]).digest())
    return h.hexdigest()


# Flags that replace the whole input leave too few distinct cases to combine.
SOLO_FLAGS = {"empty_log", "empty_items", "empty_file"}


def flag_plan(rng, flags, n):
    plan = [[f] for f in flags] + [[]]
    pool = [f for f in flags if f not in SOLO_FLAGS]
    while len(plan) < n:
        plan.append(sorted(rng.sample(pool, min(len(pool), rng.randint(2, 3)))))
    return plan[:n]


def make_cases(cfg, seed, n, avoid=()):
    rng = random.Random(seed)
    gen = GENERATORS[cfg["program"]]
    seen, cases = set(avoid), []
    for tags in flag_plan(rng, cfg["flags"], n):
        for _ in range(20):
            args, files = gen(rng, set(tags), cfg["switches"])
            fp = fingerprint(args, files)
            if fp not in seen:
                break
        else:
            raise RuntimeError(f"could not make a distinct case for tags {tags}")
        validate(args, files)
        seen.add(fp)
        cases.append((tags, args, files, fp))
    return cases


def write_files(root, files):
    for name, data in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def set_token(path):
    if not path.exists() or path.read_text().strip() in ("", "UNSET"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(24) + "\n")


def sync_tokens(task_dir):
    """Tokens are gitignored: create them if UNSET and copy them to the service images."""
    set_token(task_dir / "tests" / "judge_token")
    set_token(task_dir / "tests" / "lock_token")
    (task_dir / "environment" / "judge").mkdir(parents=True, exist_ok=True)
    (task_dir / "environment" / "legacy").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(task_dir / "tests" / "judge_token", task_dir / "environment" / "judge" / "token")
    shutil.copyfile(task_dir / "tests" / "lock_token", task_dir / "environment" / "legacy" / "lock_token")


def process(task_dir, force, check):
    cfg = json.loads((task_dir / "tests" / "task_config.json").read_text())
    hidden = task_dir / "tests" / "hidden"
    existing = sorted(hidden.glob("case_*"))

    if check:
        bad = 0
        for cdir in existing:
            case = json.loads((cdir / "case.json").read_text())
            files = {p.name: p.read_bytes() for p in (cdir / "input").iterdir()}
            code, out, err, after = legacy_ref.run(cfg["program"], case["args"], files, cfg["switches"])
            exp_files = {p.name: p.read_bytes() for p in (cdir / "expected" / "files").iterdir()}
            ok = (
                code == int((cdir / "expected" / "exit_code").read_text())
                and out == (cdir / "expected" / "stdout").read_bytes()
                and err == (cdir / "expected" / "stderr").read_bytes()
                and after == exp_files
            )
            bad += not ok
            if not ok:
                print(f"  MISMATCH {cdir.name}")
        print(f"{cfg['task_id']}: checked {len(existing)} cases, {bad} mismatches")
        return bad == 0

    sync_tokens(task_dir)
    if existing and not force:
        print(f"{cfg['task_id']}: {len(existing)} cases exist; use --force to regenerate (task list is frozen; see README 'Task Freezing Policy')")
        return True
    for cdir in existing:
        shutil.rmtree(cdir)

    cases = make_cases(cfg, cfg["seed"], cfg["n_cases"])
    exit_codes = {}
    for i, (tags, args, files, fp) in enumerate(cases):
        cdir = hidden / f"case_{i:03d}"
        code, out, err, after = legacy_ref.run(cfg["program"], args, files, cfg["switches"])
        write_files(cdir / "input", files)
        write_files(cdir / "expected" / "files", after)
        (cdir / "expected" / "files").mkdir(parents=True, exist_ok=True)
        (cdir / "expected" / "exit_code").write_text(f"{code}\n")
        (cdir / "expected" / "stdout").write_bytes(out)
        (cdir / "expected" / "stderr").write_bytes(err)
        (cdir / "case.json").write_text(json.dumps({"args": args, "tags": tags or ["base"], "fingerprint": fp}, indent=2) + "\n")
        (cdir / "tags.txt").write_text("\n".join(tags or ["base"]) + "\n")
        exit_codes[code] = exit_codes.get(code, 0) + 1

    ex_root = task_dir / "environment" / "examples"
    for old in ex_root.glob("ex_*"):
        shutil.rmtree(old)
    examples = make_cases(cfg, cfg["example_seed"], cfg["n_examples"], avoid={c[3] for c in cases})
    for j, (tags, args, files, fp) in enumerate(examples, 1):
        edir = ex_root / f"ex_{j}"
        write_files(edir / "input", files)
        (edir / "args.json").write_text(json.dumps(args) + "\n")

    print(f"{cfg['task_id']}: wrote {len(cases)} cases (exit codes {exit_codes}), {len(examples)} examples")
    return True


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--task")
    g.add_argument("--all", action="store_true")
    ap.add_argument("--force", action="store_true", help="overwrite existing hidden cases")
    ap.add_argument("--check", action="store_true", help="verify stored cases against the reference")
    a = ap.parse_args()
    tasks = sorted((ROOT / "tasks").iterdir()) if a.all else [ROOT / "tasks" / a.task]
    ok = all([process(t, a.force, a.check) for t in tasks if (t / "tests" / "task_config.json").exists()])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
