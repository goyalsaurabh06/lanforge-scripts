#!/usr/bin/env python3
"""
NAME: lf_cli_validate.py

PURPOSE:
lf_cli_validate.py validates a lanforge-scripts branch or pull request before it is merged. It collects the
'VERIFIED CLI:' commands from the commits of the branch (and, with --examples, the example CLIs from the
help text of the scripts), groups them as robot / standalone and real / virtual clients, runs them one by
one on a LANforge testbed from a temporary copy of the branch, and writes a report with PASS / FAIL / WARN /
SKIP and the reason for every CLI. With a Jira ID in the branch name it can also review the diff and the run
against the Jira expected outcomes and post the report on the pull request.

EXAMPLE-1:
Command Line Interface to list the VERIFIED CLIs of the current branch with the static checks, without running anything
python3 lf_cli_validate.py --dry-run

EXAMPLE-2:
Command Line Interface to also list the example CLIs of every script changed on the branch, without running anything
python3 lf_cli_validate.py --dry-run --examples

EXAMPLE-3:
Command Line Interface to check the commands of a branch with your testbed IP and device list filled in, without running anything
python3 lf_cli_validate.py -b CB-56 --dry-run --examples --mgr 192.168.207.75 --device-list 1.59,1.65

EXAMPLE-4:
Command Line Interface to run the VERIFIED CLIs of the current branch (asks for the testbed IP, offering the earlier ones)
python3 lf_cli_validate.py --cli-only

EXAMPLE-5:
Command Line Interface to run the VERIFIED CLIs and the example CLIs of the changed scripts on your testbed and devices
python3 lf_cli_validate.py -b CB-56 --cli-only --examples --mgr 192.168.207.75 --device-list 1.59,1.65

EXAMPLE-6:
Command Line Interface to run the example CLIs of any script, changed on the branch or not
python3 lf_cli_validate.py --cli-only --examples lf_interop_qos.py lf_ftp.py --mgr 192.168.207.75

EXAMPLE-7:
Command Line Interface to run without any question, giving every value on the command line
python3 lf_cli_validate.py --cli-only --examples --mgr 192.168.207.75 --device-list 1.59,1.65 --yes

EXAMPLE-8:
Command Line Interface to run only the robot CLIs, using your robot instead of the robot IP written in each CLI
python3 lf_cli_validate.py --cli-only --examples --kind robot --robot-ip 192.168.204.101 --mgr 192.168.207.75

EXAMPLE-9:
Command Line Interface to run only the CLIs with real clients (virtual clients create stations on the testbed)
python3 lf_cli_validate.py --cli-only --examples --clients real --mgr 192.168.207.75

EXAMPLE-10:
Command Line Interface to also run the CLIs with --config, which change the Wi-Fi settings of the devices
python3 lf_cli_validate.py --cli-only --examples --include-config --mgr 192.168.207.75

EXAMPLE-11:
Command Line Interface to ask before every CLI instead of once per group
python3 lf_cli_validate.py --cli-only --examples --confirm-each --mgr 192.168.207.75

EXAMPLE-12:
Command Line Interface to review the diff and the CLIs against the Jira text copied to the clipboard, without running anything
python3 lf_cli_validate.py -b WIFI-1234-fix --jira-clipboard

EXAMPLE-13:
Command Line Interface to also run the CLIs on the branch and on master and compare the results
python3 lf_cli_validate.py -b WIFI-1234-fix --jira-clipboard --run --baseline --mgr 192.168.207.75

EXAMPLE-14:
Command Line Interface to validate a pull request by number and post the report as a PR comment (asks first)
python3 lf_cli_validate.py --pr 321 --jira-clipboard --run --post --mgr 192.168.207.75

EXAMPLE-15:
Command Line Interface to build report.html of a past run from its result.json, without running anything
python3 lf_cli_validate.py --report-from reports/pr_validate-20261222-051652

NOTES:
Run it from the root of the lanforge-scripts checkout, on a machine that reaches the testbed.
--mgr, --robot-ip and --device-list replace the testbed IP, robot IP and device list written in every CLI;
--device-list is also added to real-client CLIs that choose no devices, so the script does not stop to ask.
When --mgr or --robot-ip is not given, it asks for them and offers the IPs used before (~/.lf_cli_validate_ips.json).
Before running it asks once for the real-client and once for the virtual-client CLIs (--yes skips all questions).
Each CLI runs one at a time and its test duration is limited to 1-3 minutes.
Skipped unless asked for: real application tests, --dowebgui examples (--include-webui) and
--config examples (--include-config).
The testbed is locked while a run uses it. Ctrl-C or Ctrl-Z stops the test that is running (it gets 15 s to clean up),
skips the CLIs not reached yet, frees the testbed and still writes report.md and report.html for what finished.
The report is written to reports/<Jira ID or branch>-<time>/report.md with result.json and the logs/,
and report.html: one page with the verdict, failures by reason and every CLI with links to its log.
Exit code: 0 PASS / CLI_PASS / MANUAL_PASS (unless --strict), 1 FAIL, 2 INCONCLUSIVE, 3 REVIEW_ONLY.
Jira text without a token: --jira-clipboard | --jira-file F | --expected "text" | stdin.
Optional Jira API: JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN.
AI review: Anthropic API with ANTHROPIC_API_KEY (pip install anthropic); model from VALIDATE_MODEL,
default claude-opus-5-5. VALIDATE_LLM (prompt on stdin, answer on stdout) replaces the API call.

SCRIPT_CLASSIFICATION : Tool

SCRIPT_CATEGORIES:   Functional,  Report Generation

STATUS : Beta

VERIFIED_ON:
22-DEC-2026,
Branch cli-validation (lf_ftp.py VERIFIED CLI and example CLIs) on testbed 192.168.207.75

LICENSE :
Copyright (C) 2020-2026 Candela Technologies Inc
Free to distribute and modify. LANforge systems must be licensed.

INCLUDE_IN_README: False

"""
import argparse
import base64
import codecs
import contextlib
import datetime
import getpass
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

JIRA_RE = re.compile(r"[A-Z][A-Z0-9]+-\d+")
VERIFIED_RE = re.compile(r"^VERIFIED CLI:\s*(.*)$", re.I)
CODE_EXT = (".py", ".bash", ".sh", ".pl")
SKIP_DIFF = re.compile(r"(\.lock$|package-lock\.json$|\.min\.js$|\.svg$|\.png$|\.jpg$|\.pdf$|\.csv$)")
MAX_DIFF_TOTAL, MAX_DIFF_FILE, MAX_TAIL = 60000, 8000, 3000
RANK = {"PASS": 0, "INFO": 0, "WARN": 1, "INCONCLUSIVE": 1, "FAIL": 2}


# ------------------------------------------------------------------ utils
def run(cmd, cwd=None, check=True, inp=None, timeout=None):
    """Run a command without a shell and return its stdout; exit with its stderr if it fails and check is set."""
    r = subprocess.run(cmd, cwd=cwd, text=True, encoding="utf-8", errors="replace",
                       capture_output=True, input=inp, timeout=timeout)
    if check and r.returncode != 0:
        sys.exit(f"command failed: {' '.join(map(str, cmd))}\n{r.stderr.strip()}")
    return r.stdout


def git(*args, cwd=None, check=True):
    """Run a git command in cwd and return its stdout."""
    return run(["git", *args], cwd=cwd, check=check)


def worst(levels):
    """Return the most severe level (FAIL, then WARN or INCONCLUSIVE, then PASS or INFO); PASS if there is none."""
    levels = list(levels)
    return max(levels, key=lambda x: RANK.get(x, 1)) if levels else "PASS"


# ------------------------------------------------------------------ Jira
def jira_id_from_branch(branch):
    """Return the Jira ID in a branch name (WIFI-1234-fix-vlc -> WIFI-1234); exit if it has none."""
    m = JIRA_RE.search(branch)
    if not m:
        sys.exit(f"No Jira ID found in branch name '{branch}'")
    return m.group(0)


def adf_to_text(node):
    """Flatten a Jira description in Atlassian Document Format into plain text."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    t = node.get("type")
    if t == "text":
        return node.get("text", "")
    inner = "".join(adf_to_text(c) for c in node.get("content", []))
    if t in ("paragraph", "heading", "listItem", "codeBlock"):
        return inner + "\n"
    return "\n" if t == "hardBreak" else inner


def fetch_jira_api(key):
    """Fetch the summary, status and description of a Jira issue from the API; None if no credentials are set."""
    base = os.environ.get("JIRA_BASE_URL", "").rstrip("/")
    email, token = os.environ.get("JIRA_EMAIL"), os.environ.get("JIRA_API_TOKEN")
    if not (base and email and token):
        return None
    req = urllib.request.Request(f"{base}/rest/api/3/issue/{key}?fields=summary,description,status")
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode())
    req.add_header("Accept", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        f = json.load(r)["fields"]
    return {"key": key, "summary": f["summary"], "status": (f.get("status") or {}).get("name", ""),
            "description": adf_to_text(f.get("description"))}


def jira_manual(key, a):
    """Read the Jira text from --expected, --jira-file, the clipboard or stdin, in the same shape as fetch_jira_api."""
    text = None
    if a.expected:
        text = a.expected
    elif a.jira_file:
        with open(a.jira_file, encoding="utf-8") as f:
            text = f.read()
    elif a.jira_clipboard:
        for cmd in (["powershell.exe", "-NoProfile", "-Command", "Get-Clipboard"],
                    ["pbpaste"], ["xclip", "-o", "-selection", "clipboard"]):
            try:
                text = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
                break
            except (OSError, subprocess.CalledProcessError):
                continue
        if not text:
            sys.exit("Could not read the clipboard; use --jira-file instead")
    else:
        print(f"Paste Jira {key} description, then Ctrl-Z+Enter (Windows) / Ctrl-D (Linux/Mac):")
        text = sys.stdin.read()
    text = (text or "").strip()
    if not text:
        sys.exit("Empty Jira text")
    return {"key": key, "summary": text.splitlines()[0][:120], "status": "(manual)", "description": text}


# ------------------------------------------------------------------ git
def resolve_target(a):
    """Return (branch name, ref to validate, PR number or None), fetching the PR head when --pr is given."""
    if a.pr:
        info = json.loads(run(["gh", "pr", "view", str(a.pr), "--json", "headRefName,baseRefName"], cwd=a.repo))
        if not a.base:
            a.base = info["baseRefName"]
        ref = f"refs/validate/pr-{a.pr}"
        git("fetch", a.remote, f"pull/{a.pr}/head:{ref}", cwd=a.repo)
        return info["headRefName"], ref, a.pr
    branch = a.branch or git("rev-parse", "--abbrev-ref", "HEAD", cwd=a.repo).strip()
    return branch, branch, None


def resolve_base(a):
    """Return the first base ref that exists: <remote>/<base>, <base> or upstream/<base>."""
    a.base = a.base or "master"
    for cand in (f"{a.remote}/{a.base}", a.base, f"upstream/{a.base}"):
        if subprocess.run(["git", "rev-parse", "--verify", "-q", cand], cwd=a.repo,
                          capture_output=True).returncode == 0:
            return cand
    sys.exit(f"base ref '{a.base}' not found; fetch it first")


def list_commits(repo, ref, base):
    """Return the non-merge commits in base..ref, oldest first, with their hash, subject, body and files."""
    out = git("log", "--reverse", "--no-merges", "--format=%H%x1f%s%x1f%B%x1e", f"{base}..{ref}", cwd=repo)
    res = []
    for rec in out.split("\x1e"):
        if not rec.strip():
            continue
        h, subj, body = rec.lstrip("\n").split("\x1f", 2)
        files = [x for x in git("diff-tree", "--no-commit-id", "--name-only", "-r", h.strip(), cwd=repo).split("\n") if x]
        res.append({"hash": h.strip(), "subject": subj, "body": body, "files": files})
    return res


def extract_verified(body):
    """Return the 'VERIFIED CLI:' commands in a commit message, joining lines continued with a backslash."""
    out, pending, parts = [], False, []
    for line in body.splitlines():
        m = VERIFIED_RE.match(line.strip())
        if m:
            if parts:
                out.append(' '.join(parts))
            parts, pending = [], True
            line = m.group(1)
        elif not pending:
            continue
        line = line.strip()
        if not line or line.startswith('```'):
            continue
        if line.endswith('\\'):
            parts.append(line[:-1].rstrip())
        else:
            parts.append(line)
            out.append(' '.join(parts))
            parts, pending = [], False
    if parts:
        out.append(' '.join(parts) + ' \\')  # incomplete continuation fails parsing
    return out


def parse_examples(name, text):
    """Return the example CLIs written in a script's help text, joining their wrapped --flag lines."""
    lines = text.splitlines()
    start_re = re.compile(r"^\s*(python3?\s+)?(\./)?" + re.escape(name) + r"(\s+-|\s*\\?$)")
    examples, section, label, desc = [], "", "", ""
    i = 0
    while i < len(lines):
        raw = lines[i].strip()
        if re.match(r"^(TO |[A-Z][A-Z /_-]{6,}:$)", raw) and not raw.startswith("EXAMPLE"):
            section = raw.rstrip(":")
        if re.match(r"^EXAMPLE[\s_-]*\d*\s*:?", raw, re.I):
            label, desc = raw.rstrip(":"), ""
        elif raw and not start_re.match(raw) and label and not desc and not raw.startswith("--"):
            desc = raw
        if start_re.match(raw):
            parts = [raw]
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if parts[-1].endswith("\\") or nxt.startswith("--") or nxt.startswith("-") and re.match(r"^-\w", nxt):
                    parts.append(nxt)
                    j += 1
                else:
                    break
            cmd = " ".join(p.rstrip("\\").strip() for p in parts)
            cmd = re.sub(r"\s+#\s*noqa.*$", "", cmd)
            cmd = re.sub(r"\s*#\s*noqa[^\s]*", "", cmd)
            cmd = re.sub(r"\s+", " ", cmd).strip()
            if not cmd.startswith("python"):
                cmd = "python3 " + cmd
            if not any(e["cmd"] == cmd for e in examples):
                examples.append({"section": section, "label": label or "example", "desc": desc, "cmd": cmd})
            i = j
            continue
        i += 1
    return examples


def build_diff(repo, base, ref, files):
    """Return the diff of each file between base and ref, truncated per file and in total, and the files left out."""
    parts, used, omitted = [], 0, []
    for f in files:
        if SKIP_DIFF.search(f):
            omitted.append(f)
            continue
        d = git("diff", f"{base}...{ref}", "--", f, cwd=repo)
        if len(d) > MAX_DIFF_FILE:
            d = d[:MAX_DIFF_FILE] + f"\n... [truncated {len(d) - MAX_DIFF_FILE} chars of {f}]\n"
        if used + len(d) > MAX_DIFF_TOTAL:
            omitted.append(f)
            continue
        parts.append(d)
        used += len(d)
    return "\n".join(parts), omitted


# ------------------------------------------------------------------ CLI parsing + static checks
def parse_cli(cli):
    """Split a CLI into tokens and find its script, flags, testbed and robot IP; ok is False if it cannot run safely."""
    try:
        toks = shlex.split(cli, posix=True)
    except ValueError as e:
        return {"ok": False, "err": f"unparseable: {e}", "toks": [], "script": None, "flags": set(), "mgr": None, "port": None,
                "robot": None}
    script = next((t for t in toks if t.endswith(CODE_EXT)), None)
    flags = {t.split("=")[0] for t in toks if t.startswith("--")}

    def val(name):
        for i, t in enumerate(toks):
            if t == name and i + 1 < len(toks):
                return toks[i + 1]
            if t.startswith(name + "="):
                return t.split("=", 1)[1]
        return None
    bad = [t for t in toks if t in (";", "&&", "||", "|", ">", ">>", "<", "&") or "$(" in t or "`" in t]
    return {"ok": script is not None and not bad,
            "err": None if script and not bad else ("no script found" if not script else f"shell operators not allowed: {bad}"),
            "toks": toks, "script": script, "flags": flags, "mgr": val("--mgr"), "port": val("--mgr_port") or "8080",
            "robot": val("--robot_ip") or val("--robo_ip")}


# ------------------------------------------------------------------ run rules
# Test durations in a VERIFIED CLI are limited to this range for the validation run.
MIN_RUN_MINUTES, MAX_RUN_MINUTES = 1, 3

# Tests that need more than the CLI (apps, browsers, meetings on the devices) are skipped:
# anything under real_application_tests/, these scripts, and these options.
REAL_APP_SCRIPTS = {
    "lf_interop_youtube.py", "lf_interop_zoom.py", "lf_interop_teams.py", "lf_interop_vlc.py",
    "lf_interop_real_browser_test.py", "ookla.py", "ctvlc.py", "vlc_android.py", "vlc_robot.py",
    "youtube_android_test.py", "teams_android.py", "teams_android_app.py", "android_zoom.py",
}
REAL_APP_FLAG_PREFIXES = ("--yt_", "--zoom_", "--teams_", "--rb_")

# Meaning (in milliseconds) of a duration written without a unit, which differs per script.
_MS, _SEC, _MIN = 1, 1000, 60000
BARE_DURATION_UNIT = {
    ("lf_interop_ping.py", "--ping_duration"): _MIN,
    ("lf_multi_traffic.py", "--ping_duration"): _MIN,
    ("lf_interop_video_streaming.py", "--duration"): _MIN,
    ("lf_interop_throughput.py", "--test_duration"): _SEC,
    ("lf_interop_qos.py", "--test_duration"): _SEC,
    ("lf_webpage.py", "--duration"): _SEC,
    ("lf_ftp.py", "--traffic_duration"): _SEC,
    ("lf_sniff_radio.py", "--duration"): _SEC,
    ("lf_wifi_capacity_test.py", "--duration"): _MS,
    ("lf_wifi_capacity_test.py", "-d"): _MS,
    ("lf_interference.py", "--duration"): _MS,
    ("lf_interference.py", "-d"): _MS,
    ("lf_wifi_mobility_test.py", "--test_duration"): _MS,
    ("lf_mixed_traffic.py", "--duration"): _MS,
    ("lf_mixed_traffic.py", "--pr_duration"): _MS,
    ("lf_mixed_traffic.py", "--duration_min"): _MS,
    ("lf_mixed_traffic.py", "--duration_max"): _MS,
}
SHORT_DURATION_FLAGS = {
    "lf_wifi_capacity_test.py": ("-d",), "lf_interference.py": ("-d",), "lf_snp_test.py": ("-d",),
    "lf_ping_sweep.py": ("-dur",), "lf_client_visualization.py": ("-duration",),
}
# Options that mention a duration but do not set how long the test runs.
NOT_RUN_TIME = {"--duration_to_skip", "--robot_wait_duration", "--live_chart_duration", "--duration_based"}
NOT_RUN_TIME_FOR = {("connectivity.py", "--test_duration"), ("lf_wifi_msgs.py", "--duration")}


def is_duration_flag(script, flag):
    """Return True if the flag sets how long the test of this script runs."""
    if flag in SHORT_DURATION_FLAGS.get(script, ()):
        return True
    return (flag.startswith("--") and "dur" in flag and flag not in NOT_RUN_TIME
            and (script, flag) not in NOT_RUN_TIME_FOR)


def cap_duration(script, flag, value):
    """Return the duration limited to 1-3 minutes, written in the same style; raise ValueError if its unit is unknown."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(ms|s|m|h|d)?", value.strip(), re.I)
    if not m:
        raise ValueError(value)
    suffix = (m.group(2) or "").lower()
    unit = ({"ms": _MS, "s": _SEC, "m": _MIN, "h": 60 * _MIN, "d": 1440 * _MIN}[suffix] if suffix
            else BARE_DURATION_UNIT.get((script, flag)))
    if unit is None:
        raise ValueError(value)
    length = float(m.group(1)) * unit
    limited = min(max(length, MIN_RUN_MINUTES * _MIN), MAX_RUN_MINUTES * _MIN)
    if limited == length:
        return value
    return f"{limited // _MIN:.0f}m" if suffix else f"{limited / unit:.0f}"


def apply_run_rules(parsed):
    """Mark real application tests to be skipped and limit the durations in parsed['toks']."""
    parsed.update(skip=None, blocked=None, changes=[])
    if not parsed["ok"]:
        return
    path = parsed["script"].replace("\\", "/")
    script = os.path.basename(path)
    if ("real_application_tests/" in path or script in REAL_APP_SCRIPTS
            or any(f.startswith(REAL_APP_FLAG_PREFIXES) for f in parsed["flags"])):
        parsed["skip"] = "real application test, cannot be validated from the CLI alone"
        return
    toks = parsed["toks"]
    for i, tok in enumerate(toks):
        flag, eq, value = tok.partition("=")
        if not is_duration_flag(script, flag):
            continue
        if not eq:
            if i + 1 >= len(toks):
                continue
            value = toks[i + 1]
        try:
            new = cap_duration(script, flag, value)
        except ValueError:
            parsed["blocked"] = (f"cannot tell how long '{flag} {value}' runs; add a unit if the script "
                                 "accepts one, or add it to BARE_DURATION_UNIT")
            continue
        if new != value:
            parsed["changes"].append(f"{flag} {value} -> {new}")
            if eq:
                toks[i] = f"{flag}={new}"
            else:
                toks[i + 1] = new


def locate_script(repo, ref, script):
    """Return (run_dir, repo-relative path) of a CLI script on ref, or None if it is absent.

    VERIFIED CLIs are normally written relative to py-scripts/, so look there
    when the path does not exist relative to the repo root.
    """
    for run_dir in ("", "py-scripts"):
        path = os.path.normpath(os.path.join(run_dir, script)).replace(os.sep, "/")
        if subprocess.run(["git", "cat-file", "-e", f"{ref}:{path}"], cwd=repo, capture_output=True).returncode == 0:
            return run_dir, path
    return None


def added_flags(diff_text):
    """Return the --flags added by add_argument lines in the diff."""
    flags = set()
    for ln in diff_text.splitlines():
        if ln.startswith("+") and "add_argument" in ln:
            flags.update(re.findall(r"""['"](--[\w-]+)['"]""", ln))
    return flags


def static_checks(repo, ref, commits, cli_items, changed_files, diff_text):
    """Return the INFO / WARN / FAIL findings about the commits and VERIFIED CLIs that need no testbed."""
    out = []

    def add(level, msg):
        out.append({"level": level, "msg": msg})
    if not cli_items:
        add("FAIL", "No 'VERIFIED CLI:' line in any commit - the PR is unverified.")
    for c in commits:
        code = [f for f in c["files"] if f.endswith(CODE_EXT)]
        if code and not extract_verified(c["body"]):
            add("WARN", f"Commit {c['hash'][:8]} changes {', '.join(code[:3])} but has no VERIFIED CLI.")
    all_flags = set()
    for it in cli_items:
        p = it["parsed"]
        tag = f"CLI #{it['id']}"
        if not p["ok"]:
            add("FAIL", f"{tag} cannot be run: {p['err']}")
            continue
        all_flags |= p["flags"]
        if p.get("skip"):
            add("INFO", f"{tag} skipped ({p['script']}): {p['skip']}.")
            continue
        if p.get("blocked"):
            add("WARN", f"{tag} will not be run: {p['blocked']}.")
        for change in p.get("changes", []):
            add("INFO", f"{tag} changed for this run: {change}")
        found = locate_script(repo, ref, p["script"])
        if not found:
            add("WARN", f"{tag} runs {p['script']} which does not exist on the branch (wrong path?).")
            path = None
        else:
            p["run_dir"], path = found
        if path and path not in changed_files:
            add("WARN", f"{tag} runs {p['script']} but the diff does not touch it (OK only if it imports the changed code).")
        if not p["mgr"]:
            add("INFO", f"{tag} has no --mgr, so no testbed reachability check or lock.")
        elif re.search(r"[<>]|x\.x|xxx|0\.0\.0\.0|YOUR|IP_HERE", p["mgr"], re.I):
            add("WARN", f"{tag} has a placeholder --mgr value: {p['mgr']}")
    uncovered = sorted(added_flags(diff_text) - all_flags)
    if uncovered:
        add("WARN", "Flags added/changed in the diff but not used by any VERIFIED CLI: " + ", ".join(uncovered))
    return out


# ------------------------------------------------------------------ LLM
def ask_llm(prompt):
    """Send a prompt to the LLM (the VALIDATE_LLM command or the Anthropic API) and return its answer or an error in brackets."""
    cmd = os.environ.get("VALIDATE_LLM")
    if cmd:
        try:
            r = subprocess.run(shlex.split(cmd), input=prompt, text=True, encoding="utf-8", errors="replace",
                               capture_output=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"[LLM not runnable: {e}]"
        return r.stdout.strip() if r.returncode == 0 else f"[LLM call failed: {r.stderr.strip()}]"
    try:
        import anthropic
    except ImportError:
        return "[LLM not runnable: the anthropic package is not installed (pip install anthropic)]"
    try:
        with anthropic.Anthropic().beta.messages.stream(
                model=os.environ.get("VALIDATE_MODEL", "claude-opus-5-5"),
                max_tokens=64000,
                output_config={"effort": "high"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                messages=[{"role": "user", "content": prompt}]) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError as e:
        return f"[LLM call failed: ANTHROPIC_API_KEY is missing or invalid: {e}]"
    except anthropic.RateLimitError as e:
        return f"[LLM call failed: rate limited: {e}]"
    except anthropic.APIStatusError as e:
        return f"[LLM call failed: HTTP {e.status_code}: {e}]"
    except anthropic.APIConnectionError as e:
        return f"[LLM not runnable: cannot reach the Anthropic API: {e}]"
    if msg.stop_reason == "refusal":
        return "[LLM call failed: the model declined the request]"
    return "".join(b.text for b in msg.content if b.type == "text").strip()


def ask_json(prompt):
    """Ask the LLM and return (the first JSON object in its answer or None, the raw answer)."""
    txt = ask_llm(prompt)
    m = re.search(r"\{.*\}", txt, re.S)
    if m:
        try:
            return json.loads(m.group(0)), txt
        except json.JSONDecodeError:
            pass
    return None, txt


EXTRACT_PROMPT = """TASK: EXTRACT
From this Jira ticket, list every distinct expected outcome / acceptance criterion as a short, testable sentence.
Return ONLY JSON: {{"outcomes": ["...", "..."]}}

Jira {key} - {summary}
{desc}"""

REVIEW_PROMPT = """TASK: REVIEW
You review a pull request for the lanforge-scripts repo against its Jira expected outcomes.

Expected outcomes:
{outcomes}

VERIFIED CLI commands from the commits:
{clis}

Automated static findings (already computed, take them into account):
{findings}

Changed files: {files}
Diff (may be truncated per file):
{diff}

For each outcome decide: is it implemented by the diff (cite file/function), and which CLI ids exercise that code path.
Return ONLY JSON:
{{"outcomes":[{{"id":1,"implemented":"yes|partial|no","cli_coverage":[1],"evidence":"...","verdict":"PASS|WARN|FAIL"}}],
 "uncovered_changes":["..."],"risks":["..."]}}"""

JUDGE_PROMPT = """TASK: JUDGE
These VERIFIED CLI commands were executed on the testbed from the PR branch{bl_note}.
Rule-based signals are listed per run; log tails are included. Judge each CLI, then each Jira expected outcome.

Expected outcomes:
{outcomes}

Runs:
{runs}

Return ONLY JSON:
{{"cli":[{{"id":1,"verdict":"PASS|FAIL|INCONCLUSIVE","evidence":"...","baseline":"same|improved|regressed|n/a"}}],
 "outcomes":[{{"id":1,"verdict":"PASS|WARN|FAIL","evidence":"..."}}],
 "overall":"PASS|WARN|FAIL","summary":"..."}}"""

SIGNALS = [("Traceback", r"Traceback \(most recent call last\)"), ("Exception", r"\b\w+(Error|Exception):"),
           ("FAIL text", r"\bFAIL(ED)?\b"), ("PASS text", r"\bPASS(ED)?\b"),
           ("Connection problem", r"Connection refused|Max retries exceeded|timed out|No route to host")]


def scan_signals(text):
    """Return how often a log shows tracebacks, exceptions, FAIL / PASS text and connection problems."""
    return [f"{n} x{len(re.findall(p, text))}" for n, p in SIGNALS if re.search(p, text)]


# ------------------------------------------------------------------ execution
@contextlib.contextmanager
def worktree(repo, ref):
    """Check out ref in a temporary git worktree, yield its path and remove it afterwards."""
    d = tempfile.mkdtemp(prefix="lf_cli_validate_")
    wt = os.path.join(d, "wt")
    git("worktree", "add", "--detach", wt, ref, cwd=repo)
    try:
        yield wt
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=repo, capture_output=True)
        shutil.rmtree(d, ignore_errors=True)


@contextlib.contextmanager
def testbed_lock(mgr, stale=4 * 3600):
    """Hold a lock file on the testbed while it is used; take over a lock whose run has ended."""
    path = os.path.join(tempfile.gettempdir(), "lf_cli_validate_" + re.sub(r"[^0-9A-Za-z.]", "_", mgr) + ".lock")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) > stale:
        os.remove(path)
    busy = f"testbed {mgr} is locked by another validation ({path}); delete it if stale"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        if os.name == "nt":
            raise RuntimeError(busy)
        try:
            with open(path) as f:
                os.kill(int(f.read().strip()), 0)
        except (ProcessLookupError, ValueError):
            print(f"  removing stale lock {path} (its validation is no longer running)")
            os.remove(path)
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except OSError:
            raise RuntimeError(busy)
        else:
            raise RuntimeError(f"testbed {mgr} is in use by validation pid {open(path).read().strip()} "
                               f"({path}); stop that run with Ctrl-C first")
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.remove(path)


def reachable(mgr, port, timeout=3):
    """Return True if a TCP connection to mgr:port opens within the timeout."""
    try:
        socket.create_connection((mgr, int(port)), timeout).close()
        return True
    except (OSError, ValueError):
        return False


def run_live(toks, cwd, timeout):
    """Run a CLI, echoing its output as it arrives so that prompts can be answered.

    Return (the exit code or "TIMEOUT", the combined stdout and stderr).
    """
    decoder = codecs.getincrementaldecoder("utf-8")("replace")
    chunks, expired = [], threading.Event()
    proc = subprocess.Popen(toks, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env=dict(os.environ, PYTHONUNBUFFERED="1"))

    def stop():
        expired.set()
        proc.kill()
    timer = threading.Timer(timeout, stop)
    timer.start()
    stopped = False
    try:
        while True:
            data = proc.stdout.read1(4096)
            chunk = decoder.decode(data, final=not data)
            chunks.append(chunk)
            sys.stdout.write(chunk)
            sys.stdout.flush()
            if not data:
                break
        proc.wait()
    except KeyboardInterrupt:
        stopped = True
        print("\n  Stopping this test: giving it up to 15 s to clean up (Ctrl-C again to stop it now)...")
        try:
            if hasattr(signal, "SIGCONT"):
                proc.send_signal(signal.SIGCONT)
            proc.send_signal(signal.SIGINT)
            rest, _ = proc.communicate(timeout=15)
            chunks.append(decoder.decode(rest or b"", final=True))
        except (KeyboardInterrupt, subprocess.TimeoutExpired, OSError, ValueError):
            proc.kill()
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
    return ("STOPPED" if stopped else "TIMEOUT" if expired.is_set() else proc.returncode), "".join(chunks)


def run_one(parsed, cwd, logfile, timeout):
    """Run one CLI, save its log and return its status, exit code, log signals, time and failure reason."""
    toks = list(parsed["toks"])
    if toks[0] in ("python", "python3"):
        toks[0] = sys.executable
    root = os.path.realpath(cwd)
    cwd = os.path.join(cwd, parsed.get("run_dir", ""))
    target = os.path.realpath(os.path.join(cwd, parsed["script"]))
    if os.path.commonpath([root, target]) != root or not os.path.isfile(target):
        return {"status": "script_missing", "rc": None, "signals": [], "tail": "", "log": None, "secs": 0}
    t0 = time.time()
    try:
        rc, text = run_live(toks, cwd, timeout)
    except OSError as e:
        rc, text = "ERROR", str(e)
    with open(logfile, "w", encoding="utf-8") as f:
        f.write(text)
    errs = [re.sub(r"\s+[\w.-]+\.py \d+$", "", re.sub(r"^\d+\.\d+\s+(INFO|WARNING|ERROR|CRITICAL)\s+", "", ln.strip()))
            for ln in text.splitlines()
            if re.search(r"Error|ERROR|CRITICAL|not found|no devices|Can't run|Traceback", ln)
            and "zero test results" not in ln and "Traceback (most recent call last)" not in ln]
    return {"status": "ran", "rc": rc, "signals": scan_signals(text), "tail": text[-MAX_TAIL:],
            "log": os.path.basename(logfile), "secs": round(time.time() - t0, 1),
            "reason": ("stopped with Ctrl-C while it was running; its log has the output up to then" if rc == "STOPPED"
                       else errs[-1][:200] if errs else "")}


def harvest(wt, dest):
    """Copy the files the CLIs created in the worktree (reports etc.) before it is deleted."""
    os.makedirs(dest, exist_ok=True)
    n = 0
    for rel in git("ls-files", "--others", "--exclude-standard", cwd=wt).split("\n"):
        src = os.path.join(wt, rel)
        if rel and os.path.isfile(src) and os.path.getsize(src) < 50 * 1024 * 1024 and n < 300:
            tgt = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(tgt), exist_ok=True)
            shutil.copy2(src, tgt)
            n += 1
    return n


def execute(a, repo, ref, base, cli_items, outdir):
    """Run the runnable CLIs one by one on the branch (and on base with --baseline) and return a record per CLI."""
    runs = []
    runnable = [it for it in cli_items if it["parsed"]["ok"] and not it["parsed"].get("skip")]
    mgrs = sorted({it["parsed"]["mgr"] for it in runnable if it["parsed"]["mgr"]})
    down, robots_down = set(), set()
    if not a.skip_preflight:
        for m in mgrs:
            port = next(it["parsed"]["port"] for it in runnable if it["parsed"]["mgr"] == m)
            if not reachable(m, port):
                print(f"  ! testbed {m}:{port} is not reachable from this machine - its CLIs will be skipped")
                down.add(m)
        for rb in sorted({it["parsed"]["robot"] for it in runnable if it["parsed"]["robot"]}):
            host, _, port = rb.partition(":")
            if not reachable(host, port or 80):
                print(f"  ! robot {host}:{port or 80} is not reachable from this machine - its CLIs will be skipped")
                robots_down.add(rb)
    logdir, artdir = os.path.join(outdir, "logs"), os.path.join(outdir, "artifacts")
    os.makedirs(logdir, exist_ok=True)
    with contextlib.ExitStack() as stack:
        for m in mgrs:
            if m not in down:
                stack.enter_context(testbed_lock(m))
        wt_branch = stack.enter_context(worktree(repo, ref))
        wt_base = stack.enter_context(worktree(repo, base)) if a.baseline else None
        for it in runnable:
            if any((r["branch"] or {}).get("rc") == "STOPPED" or r["skipped"] == "stopped with Ctrl-C" for r in runs):
                runs.append({"id": it["id"], "kind": it["kind"], "clients": it["clients"], "source": it["source"],
                             "cli": it["run_cli"], "branch": None, "baseline": None,
                             "skipped": "not run: the validation was stopped before this CLI"})
                continue
            p, i = it["parsed"], it["id"]
            rec = {"id": i, "kind": it["kind"], "clients": it["clients"], "source": it["source"], "cli": it["run_cli"], "branch": None, "baseline": None, "skipped": None}
            if p.get("blocked"):
                rec["skipped"] = p["blocked"]
            elif p["mgr"] in down:
                rec["skipped"] = "testbed unreachable"
            elif p["robot"] in robots_down:
                rec["skipped"] = "robot unreachable"
            else:
                print(f"\n[CLI #{i}] ({it['kind']}) {it['run_cli']}")
                ok = a.yes or not a.confirm_each
                if not ok:
                    try:
                        ok = input("Run this on the testbed? [y/N] ").strip().lower() == "y"
                    except EOFError:
                        ok = False
                    except KeyboardInterrupt:
                        ok, rec["skipped"] = False, "stopped with Ctrl-C"
                if rec["skipped"]:
                    pass
                elif not ok:
                    rec["skipped"] = "declined"
                else:
                    rec["branch"] = run_one(p, wt_branch, os.path.join(logdir, f"cli{i}.branch.log"), a.timeout)
                    print(f"  branch: rc={rec['branch']['rc']} {rec['branch']['signals']}")
                    if wt_base:
                        rec["baseline"] = run_one(p, wt_base, os.path.join(logdir, f"cli{i}.baseline.log"), a.timeout)
                        print(f"  base  : {rec['baseline']['status']} rc={rec['baseline']['rc']} {rec['baseline']['signals']}")
            runs.append(rec)
            if (rec["branch"] or {}).get("rc") == "STOPPED" or rec["skipped"] == "stopped with Ctrl-C":
                print(f"\nValidation stopped after CLI #{i}: writing the report for the CLIs that finished...")
        n = harvest(wt_branch, artdir)
        if n:
            print(f"\nCopied {n} generated file(s) to {artdir}")
    return runs


# ------------------------------------------------------------------ reporting
def fmt_runs_for_llm(runs):
    """Format the run records with their log tails as text for the LLM judge."""
    blocks = []
    for r in runs:
        if r["skipped"] or not r["branch"]:
            blocks.append(f"CLI #{r['id']} {r['cli']}\n  NOT RUN: {r['skipped']}")
            continue
        b = r["branch"]
        s = f"CLI #{r['id']} {r['cli']}\n  branch: status={b['status']} rc={b['rc']} secs={b['secs']} signals={b['signals']}\n  tail:\n{b['tail']}"
        if r["baseline"]:
            o = r["baseline"]
            s += f"\n  baseline(master): status={o['status']} rc={o['rc']} signals={o['signals']}\n  tail:\n{o['tail'][-1500:]}"
        blocks.append(s)
    return "\n\n".join(blocks)


def run_level(r):
    """Return PASS, WARN or FAIL for one run record from its exit code and log signals."""
    if r["skipped"] or not r["branch"]:
        return "WARN"
    b = r["branch"]
    if b["rc"] == "STOPPED":
        return "WARN"
    if b["status"] != "ran":
        return "FAIL"
    if b["rc"] != 0 or any(x.startswith(("Traceback", "Exception", "Connection problem")) for x in b["signals"]):
        return "FAIL"
    return "WARN" if any(x.startswith("FAIL text") for x in b["signals"]) else "PASS"


def md_report(res):
    """Return the Markdown report: summary, results per group with reasons, static checks and the commands as run."""
    cli_only = res["jira"]["status"] == "cli-only"
    rs = res.get("results") or []
    ran = [x for x in rs if x["status"] != "NOT RUN"]
    counts = {st: sum(x["status"] == st for x in rs) for st in ("PASS", "WARN", "FAIL", "SKIP")}
    L = [f"# CLI validation: {res['jira']['key']} ({res['branch']})", "",
         f"**Overall: {res['overall']}**" + ("" if cli_only else
                                             f"  |  Jira: {res['jira']['summary']} ({res['jira']['status']})"), ""]
    if ran:
        L += [f"**{counts['PASS']} passed, {counts['FAIL']} failed, {counts['WARN']} warning, "
              f"{counts['SKIP']} skipped** (of {len(rs)} CLIs)", ""]
    if not cli_only:
        L += ["## Expected outcomes", ""]
        outcome_rows = {}
        for src in ("review", "judge"):
            for o in (res.get(src) or {}).get("outcomes", []) or []:
                outcome_rows.setdefault(o.get("id"), {})[src] = o
        L += ["| # | Expected outcome | Diff review | Run result |", "|---|---|---|---|"]
        for i, text in enumerate(res["outcomes"], 1):
            rv, jd = outcome_rows.get(i, {}).get("review", {}), outcome_rows.get(i, {}).get("judge", {})
            L.append(f"| {i} | {text} | {rv.get('verdict', '-')} - {rv.get('evidence', '')} | {jd.get('verdict', '-')} - {jd.get('evidence', '')} |".replace("\n", " "))
        L.append("")
    if ran:
        icon = {"PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "SKIP": "⏭️"}
        with_base = any(x.get("baseline_rc") is not None for x in rs)
        L += ["## Results"]
        for source, title in (("verified", "VERIFIED CLIs (from the commits)"), ("example", "Example CLIs (from the help text)")):
            for kind in ("robot", "standalone"):
                group = [x for x in rs if x["source"] == source and x["kind"] == kind]
                if not group:
                    continue
                L += ["", f"### {title}: {kind}", "",
                      "| # | Result | Clients | Reason | Time (s) | " + ("Baseline rc | " if with_base else "") + "Log |",
                      "|---|---|---|---|---|" + ("---|" if with_base else "") + "---|"]
                for x in group:
                    reason = (x["reason"] or "").replace("|", "/").replace("`", "'")
                    L.append(f"| {x['id']} | {icon.get(x['status'], '')} {x['status']} | {x['clients']} | {reason} | "
                             f"{x['secs'] if x['secs'] is not None else ''} | "
                             + (f"{x['baseline_rc'] if x.get('baseline_rc') is not None else '-'} | " if with_base else "")
                             + f"{x['log'] or ''} |")
        L.append("")
    L += ["## Static checks", ""]
    L += [f"- **{c['level']}** {c['msg']}" for c in res["static"]] or ["_none_"]
    changed = [x for x in rs if x["changes"]]
    L += ["", "## Commands" + (" as they were run" if ran else ""), "",
          f"{len(changed)} of {len(rs)} CLIs were changed by lf_cli_validate.py for this testbed; "
          "each one shows what was changed and the command as written.", "",
          f"<details open><summary>All {len(rs)} commands</summary>", ""]
    for x in rs:
        L += [f"{x['id']}. ({x['source']}, {x['kind']}, {x['clients']}, {x['where']})", "", f"    {x['cli']}", ""]
        if x["changes"]:
            L += ["   Changed: " + "; ".join(f"`{c}`" for c in x["changes"]), "",
                  "   As written:", "", f"    {x['original']}", ""]
    L += ["</details>"]
    rv = res.get("review") or {}
    if rv.get("uncovered_changes"):
        L += ["", "## Changes not covered by any CLI", ""] + [f"- {x}" for x in rv["uncovered_changes"]]
    if rv.get("risks"):
        L += ["", "## Risks", ""] + [f"- {x}" for x in rv["risks"]]
    if (res.get("judge") or {}).get("summary"):
        L += ["", "## Run summary", "", res["judge"]["summary"]]
    if res.get("omitted"):
        L += ["", f"_Files omitted from LLM diff (size/type): {', '.join(res['omitted'])}_"]
    if res.get("llm_raw_notes"):
        L += ["", "## LLM output that was not valid JSON", ""] + [f"```\n{t[:3000]}\n```" for t in res["llm_raw_notes"]]
    if not cli_only:
        L += ["", "## Manual approvals", "", json.dumps(res.get("approvals", []), indent=2), "",
              f"Pending outcomes: {res.get('pending', [])}"]
    return "\n".join(L) + "\n"


def post_comment(a, branch, pr, body_file):
    """Post the report as a comment on the pull request of the branch with gh, asking first unless --yes."""
    num = pr
    if not num:
        out = run(["gh", "pr", "list", "--head", branch, "--json", "number", "--limit", "1"], check=False)
        try:
            num = json.loads(out)[0]["number"]
        except (ValueError, IndexError, KeyError):
            print("No open PR found for this branch; not posting.")
            return
    repo_name = run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], check=False).strip()
    print(f"\nAbout to comment on {repo_name}#{num} using {body_file}")
    if not a.yes:
        try:
            if input("Post this comment? [y/N] ").strip().lower() != "y":
                return
        except EOFError:
            return
    with open(body_file, encoding="utf-8") as f:
        body = f.read()[:60000]
    tmp = body_file + ".post.md"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(body)
    print(run(["gh", "pr", "comment", str(num), "--body-file", tmp], check=False).strip() or "posted")


def safe_cli(p, allowed):
    # Restrict command shape, not the behavior of untrusted Python code.
    """Return True if the CLI is a plain 'python3 <relative .py> ...' aimed at an allowed testbed."""
    t = p["toks"]
    if len(t) < 2 or t[0] not in ("python", "python3") or t[1] != p["script"]:
        return False
    path = p["script"]
    return (path.endswith(".py") and not os.path.isabs(path) and
            ".." not in path.split("/") and "\\" not in path and
            p["mgr"] in allowed and bool(p["mgr"]))


def rows(obj, key, ids, allowed):
    """Return the LLM rows of obj[key] by id when every id has a valid verdict and evidence, else None."""
    if not isinstance(obj, dict) or not isinstance(obj.get(key), list):
        return None
    result = {}
    for row in obj[key]:
        if not isinstance(row, dict) or type(row.get("id")) is not int:
            return None
        i = row["id"]
        if i in result or i not in ids or row.get("verdict") not in allowed:
            return None
        if not isinstance(row.get("evidence"), str) or not row["evidence"].strip():
            return None
        result[i] = row
    return result if set(result) == set(ids) else None


def gate(static, outcomes, review, judge, runs, executed, extraction_ok, approvals):
    """Return (overall verdict, outcome ids still waiting for manual approval) for a full validation."""
    ids = set(range(1, len(outcomes)+1))
    rv = rows(review, "outcomes", ids, {"PASS", "WARN", "FAIL"})
    jd = rows(judge, "outcomes", ids, {"PASS", "WARN", "FAIL"})
    jc = rows(judge, "cli", {r["id"] for r in runs}, {"PASS", "FAIL", "INCONCLUSIVE"})
    # Even malformed responses cannot conceal explicit failure signals.
    for obj in (review, judge):
        if isinstance(obj, dict):
            if obj.get("overall") == "FAIL":
                return "FAIL", []
            for key in ("outcomes", "cli"):
                rr = obj.get(key)
                if isinstance(rr, list) and any(isinstance(x, dict) and (x.get("verdict") == "FAIL" or x.get("baseline") == "regressed") for x in rr):
                    return "FAIL", []
    if any(c["level"] == "FAIL" for c in static) or any(run_level(r) == "FAIL" for r in runs):
        return "FAIL", []
    if not executed:
        return "REVIEW_ONLY", sorted(ids)
    # Infrastructure, missing extraction and skipped executions are not waivable.
    if not ids or not extraction_ok or not runs or any(run_level(r) != "PASS" for r in runs) or rv is None or jd is None or jc is None:
        return "INCONCLUSIVE", []
    if any(x["verdict"] != "PASS" for x in jc.values()):
        return "INCONCLUSIVE", []
    pending = set(ids)  # v3 requires human attestation until trusted domain assertions are configured
    approved = {x["id"] for x in approvals if x.get("evidence") and x.get("reviewer")}
    if pending - approved:
        return "INCONCLUSIVE", sorted(pending - approved)
    if any(c["level"] == "WARN" for c in static) or judge.get("overall") != "PASS":
        # A WARN overall can be resolved only when attributable to manually reviewed outcomes.
        if any(c["level"] == "WARN" for c in static) or not pending or judge.get("overall") != "WARN":
            return "INCONCLUSIVE", []
    return ("MANUAL_PASS" if pending else "PASS"), []


def cli_gate(static, runs):
    """Return the verdict for --cli-only from the CLI runs alone; static warnings do not block."""
    if any(c["level"] == "FAIL" for c in static) or any(run_level(r) == "FAIL" for r in runs):
        return "FAIL"
    if not runs or any(run_level(r) != "PASS" for r in runs):
        return "INCONCLUSIVE"
    return "CLI_PASS"


# ------------------------------------------------------------------ main
def html_report(res, a, outdir):
    """Write report.html: a single self-contained page with the verdict, failures by reason and every CLI with log links."""
    import html
    esc = html.escape
    rs = res.get("results") or []
    states = ("FAIL", "WARN", "PASS", "SKIP", "NOT RUN")
    label = {"PASS": "Passed", "FAIL": "Failed", "WARN": "Warning", "SKIP": "Skipped", "NOT RUN": "Not run"}
    counts = {st: sum(x["status"] == st for x in rs) for st in states}
    total_secs = sum(x["secs"] or 0 for x in rs)
    stamp = re.search(r"(\d{8})-(\d{6})$", os.path.basename(os.path.normpath(outdir)))
    when = (datetime.datetime.strptime("".join(stamp.groups()), "%Y%m%d%H%M%S").strftime("%d %b %Y, %H:%M")
            if stamp else datetime.datetime.now().strftime("%d %b %Y, %H:%M"))
    testbed = a.mgr or ", ".join(a.allowed_mgr or []) or "-"
    if counts["FAIL"]:
        verdict, tone = f"{counts['FAIL']} of {len(rs)} CLIs failed", "bad"
    elif counts["WARN"]:
        verdict, tone = f"No failures, {counts['WARN']} of {len(rs)} CLIs need a look", "warn"
    elif counts["PASS"]:
        verdict, tone = f"All {counts['PASS']} CLIs that ran passed", "good"
    else:
        verdict, tone = "Nothing ran", "idle"
    ran = counts["PASS"] + counts["FAIL"] + counts["WARN"]
    rate = f"{round(100 * counts['PASS'] / ran)}%" if ran else "-"
    ring, start = [], 0.0
    for st in states:
        if counts[st] and rs:
            part = 100 * counts[st] / len(rs)
            ring.append(f"<circle class='arc a-{st.replace(' ', '')}' r='15.915' cx='21' cy='21' "
                        f"stroke-dasharray='{part:.3f} {100 - part:.3f}' stroke-dashoffset='{25 - start:.3f}'>"
                        f"<title>{label[st]}: {counts[st]}</title></circle>")
            start += part
    donut = (f"<svg viewBox='0 0 42 42' class='donut'><circle class='track' r='15.915' cx='21' cy='21'></circle>"
             f"{''.join(ring)}<text x='21' y='20.5' class='big'>{rate}</text>"
             f"<text x='21' y='26' class='small'>pass rate</text></svg>")
    legend = "".join(f"<li><i class='dot d-{st.replace(' ', '')}'></i>{label[st]} <b>{counts[st]}</b></li>"
                     for st in states if counts[st])
    icon = {"PASS": "&#10003;", "FAIL": "&#10005;", "WARN": "!", "SKIP": "&#8631;", "NOT RUN": "&#8226;"}
    tiles = "".join(f"<div class='tile t-{st.replace(' ', '')}'><i>{icon[st]}</i><div><b>{counts[st]}</b>"
                    f"<span>{label[st]}</span></div></div>"
                    for st in states if counts[st] or st in ("PASS", "FAIL"))
    tiles += (f"<div class='tile t-time'><i>&#9719;</i><div><b>{round(total_secs / 60)}</b>"
              f"<span>minutes of tests</span></div></div>"
              f"<div class='tile t-total'><i>#</i><div><b>{len(rs)}</b><span>CLIs in total</span></div></div>")
    clean = {x["id"]: re.sub(r"^\d{4}-\d\d-\d\d[ T][\d:,.]+\s+(\S+\s+)?(DEBUG|INFO|WARNING|ERROR|CRITICAL):?\s*", "",
                             re.sub(r"^(exit code \d+):?\s*", "", x["reason"] or "")).strip()
             or (re.match(r"exit code \d+", x["reason"] or "") or [""])[0].capitalize() + ", no error text in the log"
             for x in rs}
    groups = {}
    for x in rs:
        if x["status"] in ("FAIL", "WARN"):
            groups.setdefault(re.sub(r"'[^']*'|\"[^\"]*\"", "'…'", clean[x["id"]]), []).append(x)
    causes = "".join(
        f"<li class='cause c-{xs[0]['status']}'><div class='why'>"
        f"{esc(clean[xs[0]['id']] if len({clean[x['id']] for x in xs}) == 1 else why)}</div><div class='chips'>"
        + "".join(f"<a class='chip' href='#cli{x['id']}' title='{esc(clean[x['id']])}'>#{x['id']}</a>" for x in xs)
        + f"</div><div class='n'>{len(xs)} CLI{'s' if len(xs) > 1 else ''}</div></li>"
        for why, xs in sorted(groups.items(), key=lambda g: -len(g[1])))
    rows = []
    for x in rs:
        script = re.search(r"([\w.-]+\.py)\b", x["cli"] or "")
        logname = os.path.basename(x["log"]) if x["log"] else ""
        logpath = os.path.join(outdir, "logs", logname) if logname else ""
        base = f"logs/{logname.replace('.branch.', '.baseline.')}" if logname else ""
        tail = ""
        if logpath and os.path.isfile(logpath):
            with open(logpath, encoding="utf-8", errors="replace") as f:
                tail = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", "".join(f.readlines()[-40:]))
        links = (f"<a class='btn' href='logs/{esc(logname)}' target='_blank'>Log</a>" if logname else "")
        links += (f"<a class='btn ghost' href='{esc(base)}' target='_blank'>Baseline log</a>"
                  if base and os.path.isfile(os.path.join(outdir, base)) else "")
        secs = "" if x["secs"] is None else f"{round(x['secs'])} s"
        tags = "".join(f"<span class='tag'>{esc(t)}</span>" for t in (x["source"], x["kind"], x["clients"]) if t)
        body = f"<h4>Command as it was run</h4><pre class='cmd'>{esc(x['cli'] or '')}</pre>"
        if x.get("changes"):
            body += ("<h4>Changed by lf_cli_validate.py</h4><ul class='changes'>"
                     + "".join(f"<li>{esc(c)}</li>" for c in x["changes"]) + "</ul>"
                     + f"<h4>As written</h4><pre class='cmd'>{esc(x.get('original') or '')}</pre>")
        if x.get("where"):
            body += f"<p class='muted'>From {esc(x['where'])}</p>"
        if tail:
            body += f"<h4>Last lines of the log</h4><pre class='log'>{esc(tail)}</pre>"
        rows.append(
            f"<details class='row r-{x['status'].replace(' ', '')}' id='cli{x['id']}' data-status='{x['status']}'>"
            f"<summary><span class='num'>#{x['id']}</span>"
            f"<span class='pill p-{x['status'].replace(' ', '')}'>{label[x['status']]}</span>"
            f"<span class='what'><b>{esc(script.group(1) if script else 'CLI')}</b>{tags}</span>"
            f"<span class='reason'>{esc(clean[x['id']] if x['status'] in ('FAIL', 'WARN') else x['reason'] or '')}</span>"
            f"<span class='secs'>{secs}</span>"
            f"<span class='links'>{links}</span></summary><div class='body'>{body}</div></details>")
    filters = "".join(f"<button data-f='{st}'>{label[st]} ({counts[st]})</button>" for st in states if counts[st])
    css = """
:root{--bg:#f4f6fb;--card:#fff;--ink:#0f172a;--muted:#64748b;--line:#e2e8f0;
--good:#059669;--good-s:#d1fae5;--bad:#e11d48;--bad-s:#ffe4e6;--warn:#d97706;--warn-s:#fef3c7;
--skip:#64748b;--skip-s:#e2e8f0;--accent:#4f46e5;--accent-s:#e0e7ff;
--hero:linear-gradient(120deg,#0f172a 0%,#1e1b4b 45%,#4338ca 100%);--shadow:0 1px 2px rgba(15,23,42,.05),0 4px 16px rgba(15,23,42,.06)}
@media (prefers-color-scheme:dark){:root{--bg:#0b1020;--card:#131a2e;--ink:#e2e8f0;--muted:#94a3b8;--line:#25304a;
--good:#34d399;--good-s:rgba(52,211,153,.14);--bad:#fb7185;--bad-s:rgba(251,113,133,.14);--warn:#fbbf24;
--warn-s:rgba(251,191,36,.14);--skip:#94a3b8;--skip-s:rgba(148,163,184,.14);--accent:#818cf8;--accent-s:rgba(129,140,248,.16);
--shadow:0 4px 18px rgba(0,0,0,.35)}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:14px/1.55 Inter,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.hero{background:var(--hero);color:#fff;padding:34px 0 78px}
.wrap{max-width:1180px;margin:0 auto;padding:0 22px}
.hero .wrap{display:flex;gap:30px;align-items:center;flex-wrap:wrap}
.hero .left{flex:1 1 520px}.eyebrow{text-transform:uppercase;letter-spacing:.12em;font-size:11px;opacity:.7}
.hero h1{margin:4px 0 14px;font-size:26px;letter-spacing:-.01em}
.verdict{display:inline-flex;align-items:center;gap:10px;font-size:19px;font-weight:600;padding:8px 16px;
border-radius:999px;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18)}
.verdict:before{content:"";width:10px;height:10px;border-radius:50%;background:#94a3b8;box-shadow:0 0 0 4px rgba(148,163,184,.25)}
.verdict.bad:before{background:#fb7185;box-shadow:0 0 0 4px rgba(251,113,133,.3)}
.verdict.good:before{background:#34d399;box-shadow:0 0 0 4px rgba(52,211,153,.3)}
.verdict.warn:before{background:#fbbf24;box-shadow:0 0 0 4px rgba(251,191,36,.3)}
.meta{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}.meta span{font-size:12.5px;padding:4px 10px;border-radius:8px;
background:rgba(255,255,255,.08);color:rgba(255,255,255,.75)}.meta b{color:#fff;font-weight:600;margin-left:4px}
.chart{display:flex;align-items:center;gap:20px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);
border-radius:18px;padding:16px 22px}
.donut{width:150px;height:150px}.donut circle{fill:none;stroke-width:5.2}.track{stroke:rgba(255,255,255,.12)}
.a-PASS{stroke:#34d399}.a-FAIL{stroke:#fb7185}.a-WARN{stroke:#fbbf24}.a-SKIP,.a-NOTRUN{stroke:#94a3b8}
.donut text{fill:#fff;text-anchor:middle}.donut .big{font-size:8.5px;font-weight:700}.donut .small{font-size:3.4px;opacity:.75}
.legend{list-style:none;margin:0;padding:0;display:grid;gap:6px;font-size:13px;color:rgba(255,255,255,.85)}
.legend b{color:#fff;margin-left:4px}.dot{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:8px}
.d-PASS{background:#34d399}.d-FAIL{background:#fb7185}.d-WARN{background:#fbbf24}.d-SKIP,.d-NOTRUN{background:#94a3b8}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:-48px 0 30px}
.tile{display:flex;gap:14px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:16px;
padding:16px 18px;box-shadow:var(--shadow)}.tile i{font-style:normal;width:42px;height:42px;border-radius:12px;display:grid;
place-items:center;font-size:18px;font-weight:700;background:var(--accent-s);color:var(--accent)}
.tile b{display:block;font-size:28px;line-height:1.05;letter-spacing:-.02em}.tile span{color:var(--muted);font-size:13px}
.t-PASS i{background:var(--good-s);color:var(--good)}.t-FAIL i{background:var(--bad-s);color:var(--bad)}
.t-WARN i{background:var(--warn-s);color:var(--warn)}.t-SKIP i,.t-NOTRUN i{background:var(--skip-s);color:var(--skip)}
.t-PASS b{color:var(--good)}.t-FAIL b{color:var(--bad)}.t-WARN b{color:var(--warn)}
h3{font-size:17px;margin:30px 0 12px;display:flex;align-items:center;gap:10px}
h3 small{font-weight:500;color:var(--muted);font-size:13px}
.causes{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.cause{border-radius:14px;padding:12px 16px;display:flex;gap:16px;align-items:center;flex-wrap:wrap;
background:var(--card);border:1px solid var(--line);border-left:5px solid var(--bad);box-shadow:var(--shadow)}
.cause.c-WARN{border-left-color:var(--warn)}
.cause .why{flex:1 1 420px;font:12.5px/1.5 "JetBrains Mono",ui-monospace,Menlo,Consolas,monospace;word-break:break-word}
.cause .n{font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;background:var(--bad-s);color:var(--bad);white-space:nowrap}
.cause.c-WARN .n{background:var(--warn-s);color:var(--warn)}
.chips{display:flex;gap:5px;flex-wrap:wrap}.chip{font-size:12px;font-weight:600;padding:2px 9px;border-radius:999px;
background:var(--accent-s);color:var(--accent);text-decoration:none}.chip:hover{background:var(--accent);color:#fff}
.tools{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:12px;background:var(--card);
border:1px solid var(--line);border-radius:14px;padding:8px;box-shadow:var(--shadow)}
.tools button{border:0;background:none;color:var(--muted);border-radius:9px;padding:6px 12px;cursor:pointer;
font:inherit;font-weight:600}.tools button:hover{background:var(--bg);color:var(--ink)}
.tools button.on{background:var(--accent);color:#fff}
.tools input{margin-left:auto;min-width:260px;border:1px solid var(--line);background:var(--bg);color:var(--ink);
border-radius:9px;padding:7px 12px;font:inherit;outline:none}.tools input:focus{border-color:var(--accent)}
.row{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--skip);border-radius:12px;
margin-bottom:8px;transition:box-shadow .15s,transform .15s}.row:hover{box-shadow:var(--shadow);transform:translateY(-1px)}
.r-PASS{border-left-color:var(--good)}.r-FAIL{border-left-color:var(--bad)}.r-WARN{border-left-color:var(--warn)}
.row[open]{box-shadow:var(--shadow)}
.row summary{list-style:none;display:flex;gap:14px;align-items:center;padding:12px 16px;cursor:pointer}
.row summary::-webkit-details-marker{display:none}
.row summary:after{content:"›";color:var(--muted);font-size:20px;transition:transform .15s}
.row[open] summary:after{transform:rotate(90deg)}
.num{width:34px;color:var(--muted);font-weight:600;font-variant-numeric:tabular-nums}
.pill{width:84px;display:inline-flex;align-items:center;justify-content:center;gap:6px;font-size:12px;font-weight:700;
border-radius:999px;padding:3px 0}.pill:before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor}
.p-PASS{background:var(--good-s);color:var(--good)}.p-FAIL{background:var(--bad-s);color:var(--bad)}
.p-WARN{background:var(--warn-s);color:var(--warn)}.p-SKIP,.p-NOTRUN{background:var(--skip-s);color:var(--skip)}
.what{width:240px;display:flex;flex-wrap:wrap;gap:4px;align-items:center}.what b{width:100%;font-weight:650}
.tag{font-size:11px;font-weight:600;color:var(--muted);background:var(--bg);border-radius:6px;padding:1px 7px}
.reason{flex:1;color:var(--muted);font-size:13px;word-break:break-word}.r-FAIL .reason{color:var(--bad)}
.r-WARN .reason{color:var(--warn)}
.secs{width:56px;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
.links{width:180px;display:flex;gap:6px;justify-content:flex-end}
.btn{font-size:12px;font-weight:600;padding:5px 12px;border-radius:8px;background:var(--accent);color:#fff;
text-decoration:none;white-space:nowrap;box-shadow:0 2px 6px rgba(79,70,229,.3)}.btn:hover{filter:brightness(1.1)}
.btn.ghost{background:var(--accent-s);color:var(--accent);box-shadow:none}
.body{border-top:1px dashed var(--line);padding:6px 20px 18px}.body h4{margin:14px 0 6px;font-size:12px;
text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
pre{margin:0;padding:12px 14px;border-radius:10px;overflow:auto;font:12px/1.5 "JetBrains Mono",ui-monospace,Menlo,Consolas,monospace}
pre.cmd{background:var(--accent-s);color:var(--ink);white-space:pre-wrap;word-break:break-all}
pre.log{background:#0b1020;color:#cbd5e1;max-height:360px}.changes{margin:0;padding-left:18px}.muted{color:var(--muted)}
footer{margin:34px 0 50px;color:var(--muted);font-size:13px}footer a{color:var(--accent);font-weight:600}
.hidden{display:none}
@media print{.tools{display:none}.row{break-inside:avoid}.hero{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""
    js = """
const rows=[...document.querySelectorAll('.row')],btns=[...document.querySelectorAll('.tools button')],q=document.getElementById('q');
let f='ALL';function apply(){const t=q.value.toLowerCase();rows.forEach(r=>r.classList.toggle('hidden',
(f!=='ALL'&&r.dataset.status!==f)||(t&&!r.textContent.toLowerCase().includes(t))));
btns.forEach(b=>b.classList.toggle('on',b.dataset.f===f));}
btns.forEach(b=>b.onclick=()=>{f=b.dataset.f;apply();});q.oninput=apply;
document.querySelectorAll('.chip').forEach(c=>c.onclick=()=>{f='ALL';q.value='';apply();
const d=document.querySelector(c.getAttribute('href'));if(d)d.open=true;});
window.onbeforeprint=()=>rows.forEach(r=>r.open=true);apply();
"""
    meta = [("Testbed", testbed), ("Devices", a.device_list), ("Robot", a.robot_ip), ("Run", when),
            ("Overall", res.get("overall"))]
    page = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>CLI validation: {esc(res.get('branch') or '')}</title><style>{css}</style></head><body>"
        "<section class='hero'><div class='wrap'><div class='left'><div class='eyebrow'>CLI validation report</div>"
        f"<h1>{esc(res.get('branch') or '')}</h1><div class='verdict {tone}'>{esc(verdict)}</div><div class='meta'>"
        + "".join(f"<span>{k}<b>{esc(str(v))}</b></span>" for k, v in meta if v)
        + f"</div></div><div class='chart'>{donut}<ul class='legend'>{legend}</ul></div></div></section>"
        f"<div class='wrap'><div class='tiles'>{tiles}</div>"
        + (f"<h3>Why CLIs failed <small>{len(groups)} cause{'s' if len(groups) != 1 else ''}, "
           f"most common first</small></h3><ul class='causes'>{causes}</ul>" if causes else "")
        + f"<h3>Every CLI <small>click one for its command and log</small></h3><div class='tools'>"
        f"<button data-f='ALL'>All ({len(rs)})</button>{filters}"
        "<input id='q' placeholder='Search script, reason or command'></div>"
        + "".join(rows)
        + "<footer>Also in this folder: <a href='report.md'>report.md</a> &middot; <a href='result.json'>result.json</a> "
        "&middot; <a href='logs/'>all logs</a></footer>"
        f"</div><script>{js}</script></body></html>")
    path = os.path.join(outdir, "report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def main():
    """Parse the options, collect and check the CLIs, run them if asked and write the report."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-b", "--branch", help="branch to validate; its name must contain the Jira ID (default: current branch)")
    ap.add_argument("--pr", type=int, help="PR number (fetched via gh/git from --remote)")
    ap.add_argument("--remote", default="origin", help="git remote for --base and --pr (default: origin)")
    ap.add_argument("--base", default=None, help="branch to compare against (default: master, or the PR's base with --pr)")
    ap.add_argument("--approve", action="store_true", help="Interactively attest unverified outcomes; never override failures")
    ap.add_argument("--allowed-mgr", action="append", default=[],
                    help="Approved testbed hostname/IP; repeat as needed (the --mgr IP is always allowed)")
    ap.add_argument("--repo", default=".", help="path to the lanforge-scripts checkout; use its root (default: current folder)")
    ap.add_argument("--run", action="store_true", help="execute VERIFIED CLIs on the testbed")
    ap.add_argument("--baseline", action="store_true", help="also run each CLI on the base branch")
    ap.add_argument("--yes", action="store_true", help="no confirmation prompts")
    ap.add_argument("--skip-preflight", action="store_true", help="do not check that the testbed is reachable before running")
    ap.add_argument("--timeout", type=int, default=1800, help="seconds per CLI")
    ap.add_argument("--post", action="store_true", help="post the report as a PR comment (gh)")
    ap.add_argument("--strict", action="store_true", help="WARN also gives exit code 1")
    ap.add_argument("--dry-run", action="store_true", help="only extraction + static checks")
    ap.add_argument("--cli-only", action="store_true",
                    help="only execute the VERIFIED CLIs (implies --run); no Jira, no LLM")
    ap.add_argument("--kind", choices=("all", "robot", "standalone"), default="all",
                    help="which CLIs to run: robot (--robot_test/--robot_ip/--do_robo/--robo_ip or a robot script), "
                         "standalone (the rest), or all (default)")
    ap.add_argument("--robot-ip", help="use this robot IP in every robot CLI that sets --robot_ip or --robo_ip")
    ap.add_argument("--mgr", help="use this testbed IP in every CLI that sets --mgr; it is allowed without --allowed-mgr")
    ap.add_argument("--examples", nargs="*", metavar="SCRIPT",
                    help="also run the example CLIs written in the scripts' help text: of the named scripts, "
                         "or with no names of every py-scripts/*.py changed on the branch")
    ap.add_argument("--include-webui", action="store_true", help="also run --dowebgui example CLIs")
    ap.add_argument("--include-config", action="store_true",
                    help="also run CLIs with --config, which change the Wi-Fi settings of the devices")
    ap.add_argument("--clients", choices=("all", "real", "virtual"), default="all",
                    help="which CLIs to run: virtual (--clients_type Virtual/Both, --num_stations, --num_sta), "
                         "real (the rest), or all (default; asks before the virtual ones)")
    ap.add_argument("--device-list", help="use this --device_list (e.g. 1.12,1.13) in every CLI that sets one, and add "
                                          "it to real-client CLIs that choose no devices, so the script does not stop to ask")
    ap.add_argument("--confirm-each", action="store_true",
                    help="ask before every CLI instead of once per group at the start")
    ap.add_argument("--report-from", metavar="RUN_DIR",
                    help="only build report.html of a past run from its result.json, e.g. "
                         "reports/pr_validate-20261222-051652; runs nothing")
    ap.add_argument("--jira-file", help="read the Jira description from this text file")
    ap.add_argument("--expected", help="give the Jira description / expected outcomes directly as text")
    ap.add_argument("--jira-clipboard", action="store_true", help="read the Jira description from the clipboard")
    ap.add_argument("--no-jira-api", action="store_true",
                    help="do not fetch from the Jira API; paste the description at the prompt instead")
    a = ap.parse_args()
    if hasattr(signal, "SIGTSTP"):
        signal.signal(signal.SIGTSTP, signal.default_int_handler)

    a.repo = os.path.abspath(a.repo)
    if a.report_from:
        rundir = os.path.abspath(a.report_from)
        try:
            with open(os.path.join(rundir, "result.json"), encoding="utf-8") as f:
                res = json.load(f)
        except (OSError, ValueError) as e:
            sys.exit(f"Cannot read {rundir}/result.json: {e}")
        if not res.get("results"):
            clis = {c["id"]: c for c in res.get("clis") or []}
            res["results"] = []
            for r in res.get("runs") or []:
                b, c = r.get("branch"), clis.get(r["id"], {})
                r.setdefault("skipped", None)
                status = run_level(r) if b else "SKIP"
                errs = [re.sub(r"\s+[\w.-]+\.py \d+$", "",
                               re.sub(r"^\d+\.\d+\s+(INFO|WARNING|ERROR|CRITICAL)\s+", "", x.strip()))
                        for x in ((b or {}).get("tail") or "").splitlines()
                        if re.search(r"Error|Exception|Traceback|FAIL|not found|timed out", x)]
                reason = ("" if status == "PASS" else r["skipped"] if not b else
                          ((f"exit code {b['rc']}" if b["rc"] else "") + (": " if b["rc"] and errs else "")
                           + (errs[-1].strip()[:200] if errs else "")) or ", ".join(b["signals"]))
                res["results"].append({
                    "id": r["id"], "source": c.get("source") or r.get("source") or "verified",
                    "kind": c.get("kind") or r.get("kind") or "standalone",
                    "clients": c.get("clients") or r.get("clients") or "real", "status": status, "reason": reason,
                    "secs": (b or {}).get("secs"), "log": (b or {}).get("log"), "cli": c.get("run_cli") or r["cli"],
                    "original": c.get("cli") or r["cli"], "changes": [],
                    "where": f"commit {c['commit']}" if c.get("commit") else ""})
        if not res["results"]:
            sys.exit(f"{rundir}/result.json has no CLI results to report (nothing was run)")
        for flag, field in (("--mgr", "mgr"), ("--robot_ip", "robot_ip"), ("--device_list", "device_list")):
            if not getattr(a, field):
                found = [m.group(1) for x in res["results"]
                         for m in [re.search(rf"{flag}\s+(\S+)", x["cli"] or "")] if m]
                setattr(a, field, found[0] if found else None)
        print(f"Report: {html_report(res, a, rundir)}")
        sys.exit(0)
    branch, ref, pr = resolve_target(a)
    key = (jira_id_from_branch(branch) if JIRA_RE.search(branch) or not (a.cli_only or a.dry_run)
           else re.sub(r"[^\w.-]", "_", branch))
    base = resolve_base(a)
    ref = git("rev-parse", ref, cwd=a.repo).strip()
    base = git("rev-parse", base, cwd=a.repo).strip()
    commits = list_commits(a.repo, ref, base)
    if not commits:
        sys.exit(f"No commits on {branch} ahead of {base}")

    changed = [x for x in git("diff", "--name-only", f"{base}...{ref}", cwd=a.repo).split("\n") if x]
    diff_text, omitted = build_diff(a.repo, base, ref, changed)
    candidates = [(cli, c["hash"][:8], "verified") for c in commits for cli in extract_verified(c["body"])]
    example_notes = []
    if a.examples is not None:
        for name in a.examples or [f for f in changed if f.startswith("py-scripts/") and f.endswith(".py")]:
            found = locate_script(a.repo, ref, name)
            if not found:
                hits = [p for p in git("ls-tree", "-r", "--name-only", ref, cwd=a.repo).split("\n")
                        if os.path.basename(p) == os.path.basename(name)]
                found = (os.path.dirname(hits[0]), hits[0]) if len(hits) == 1 else None
            if not found:
                example_notes.append({"level": "WARN", "msg": f"--examples: {name} does not exist on the branch."})
                continue
            examples = parse_examples(os.path.basename(found[1]), git("show", f"{ref}:{found[1]}", cwd=a.repo))
            if not examples:
                example_notes.append({"level": "INFO", "msg": f"--examples: no example CLIs found in {found[1]}."})
            candidates += [(e["cmd"], found[1], "example") for e in examples]

    if (a.run or a.cli_only) and not a.dry_run:
        store = os.path.expanduser("~/.lf_cli_validate_ips.json")
        try:
            with open(store, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            saved = {}
        needs_robot = any(f in cli for cli, _, _ in candidates for f in ("--robot_ip", "--robo_ip"))
        for attr, slot, label, wanted in (("mgr", "mgr", "testbed IP (--mgr)", True),
                                          ("robot_ip", "robot", "robot IP (--robot-ip)", needs_robot)):
            if getattr(a, attr) or not wanted or a.yes or not sys.stdin.isatty():
                continue
            past = saved.get(slot, [])
            print(f"\nNo {label} given." + (" Saved from earlier runs:" if past else ""))
            for n, ip in enumerate(past, 1):
                print(f"  {n}. {ip}")
            try:
                ans = input(("Pick a number, type" if past else "Type") +
                            " a new value, or press Enter to keep what is written in each CLI: ").strip()
            except EOFError:
                ans = ""
            if ans.isdigit():
                ans = past[int(ans) - 1] if 1 <= int(ans) <= len(past) else ""
            if ans:
                setattr(a, attr, ans)
        for attr, slot in (("mgr", "mgr"), ("robot_ip", "robot")):
            if getattr(a, attr):
                saved[slot] = ([getattr(a, attr)] + [ip for ip in saved.get(slot, []) if ip != getattr(a, attr)])[:10]
        with contextlib.suppress(OSError):
            with open(store, "w", encoding="utf-8") as f:
                json.dump(saved, f, indent=2)
    if a.mgr:
        a.allowed_mgr.append(a.mgr)

    device_scripts = set()
    if a.device_list:
        device_scripts = {os.path.basename(x.split(":", 1)[-1]) for x in
                          git("grep", "-l", "-e", "--device_list", ref, "--", "*.py", cwd=a.repo, check=False).split("\n")
                          if x}
    cli_items, seen = [], set()
    for cli, origin, source in candidates:
        if cli in seen:
            continue
        seen.add(cli)
        parsed = parse_cli(cli)
        apply_run_rules(parsed)
        kind = ("robot" if {"--robot_test", "--robot_ip", "--do_robo", "--robo_ip"} & parsed["flags"]
                or "robot" in os.path.basename(parsed["script"] or "") else "standalone")
        for flag, value, field in (("--mgr", a.mgr, "mgr"), ("--robot_ip", a.robot_ip, "robot"),
                                   ("--robo_ip", a.robot_ip, "robot"), ("--device_list", a.device_list, None)):
            if value and flag in parsed["flags"]:
                toks = parsed["toks"]
                for i, t in enumerate(toks):
                    old = toks[i + 1] if t == flag and i + 1 < len(toks) else t.split("=", 1)[1] if t.startswith(flag + "=") else None
                    if old is not None and old != value:
                        parsed["changes"].append(f"{flag} {old} -> {value}")
                    if t == flag and i + 1 < len(toks):
                        toks[i + 1] = value
                    elif t.startswith(flag + "="):
                        toks[i] = f"{flag}={value}"
                if field:
                    parsed[field] = value
        if source == "example" and parsed["ok"]:
            parsed["run_dir"] = os.path.dirname(origin)
            if not a.include_webui and {"--dowebgui", "--do_webgui"} & parsed["flags"] and not parsed.get("skip"):
                parsed["skip"] = "webui example (use --include-webui to run)"
        low = [t.lower() for t in parsed["toks"]]
        clients = ("virtual" if {"--num_stations", "--num_sta"} & parsed["flags"]
                   or any(t == "--clients_type" and i + 1 < len(low) and low[i + 1] in ("virtual", "both")
                          for i, t in enumerate(low))
                   or {"--clients_type=virtual", "--clients_type=both"} & set(low) else "real")
        if (a.device_list and clients == "real" and parsed["ok"]
                and os.path.basename(parsed["script"]) in device_scripts
                and not {"--device_list", "--resources", "--group_name", "--profile_name",
                         "--file_name", "--existing_sta_list", "--use_existing_sta_list"} & parsed["flags"]):
            parsed["toks"] += ["--device_list", a.device_list]
            parsed["flags"].add("--device_list")
            parsed["changes"].append(f"added --device_list {a.device_list}")
        if not a.include_config and "--config" in parsed["flags"] and not parsed.get("skip"):
            parsed["skip"] = "changes the Wi-Fi config of the devices (use --include-config to run)"
        if a.kind != "all" and kind != a.kind and not parsed.get("skip"):
            parsed["skip"] = f"{kind} CLI, not selected by --kind {a.kind}"
        if a.clients != "all" and clients != a.clients and not parsed.get("skip"):
            parsed["skip"] = f"{clients}-client CLI, not selected by --clients {a.clients}"
        cli_items.append({"id": len(cli_items) + 1, "kind": kind, "clients": clients, "source": source, "cli": cli,
                          "run_cli": shlex.join(parsed["toks"]) or cli, "commit": origin, "parsed": parsed})
    static = static_checks(a.repo, ref, commits, [it for it in cli_items if it["source"] == "verified"],
                           set(changed), diff_text) + example_notes

    counts = {(s, k): sum(it["source"] == s and it["kind"] == k for it in cli_items)
              for s in ("verified", "example") for k in ("robot", "standalone")}
    print(f"Branch {branch} -> Jira {key} | {len(commits)} commit(s) | {len(changed)} file(s) | "
          f"VERIFIED CLIs: {counts['verified', 'robot']} robot, {counts['verified', 'standalone']} standalone"
          + (f" | example CLIs: {counts['example', 'robot']} robot, {counts['example', 'standalone']} standalone"
             if a.examples is not None else "")
          + f" | real {sum(it['clients'] == 'real' for it in cli_items)}, "
            f"virtual {sum(it['clients'] == 'virtual' for it in cli_items)}")
    for c in static:
        print(f"  [{c['level']}] {c['msg']}")
    if a.dry_run:
        for source in ("verified", "example"):
            for kind in ("robot", "standalone"):
                group = [x for x in cli_items if x["source"] == source and x["kind"] == kind]
                if source == "example" and a.examples is None:
                    continue
                print(f"\n  {source.capitalize()} {kind} CLIs ({len(group)}):")
                for it in group:
                    p = it["parsed"]
                    note = (f"SKIP ({p['skip']}) " if p.get("skip")
                            else "NOT RUNNABLE " if p.get("blocked") or not p["ok"] else "")
                    print(f"    CLI #{it['id']} [{it['clients']}]: {note}{it['run_cli']}")
        sys.exit(1 if any(c["level"] == "FAIL" for c in static) else 3)

    raw_notes, outcomes, review, extraction_ok, outcomes_txt = [], [], None, False, ""
    if a.cli_only:
        a.run = True
        jira = {"key": key, "summary": "not validated", "status": "cli-only", "description": ""}
    else:
        jira = None if (a.jira_file or a.expected or a.jira_clipboard or a.no_jira_api) else fetch_jira_api(key)
        jira = jira or jira_manual(key, a)

        ex, txt = ask_json(EXTRACT_PROMPT.format(key=key, summary=jira["summary"], desc=jira["description"]))
        outcomes = [o for o in (ex or {}).get("outcomes", []) if isinstance(o, str) and o.strip()] if isinstance((ex or {}).get("outcomes"), list) else []
        extraction_ok = bool(outcomes)
        if not outcomes:
            raw_notes.append(txt)
            outcomes = [jira["description"]]
        outcomes_txt = "\n".join(f"{i}. {o}" for i, o in enumerate(outcomes, 1))

        review, txt = ask_json(REVIEW_PROMPT.format(
            outcomes=outcomes_txt, clis="\n".join(f"{it['id']}. {it['cli']}" for it in cli_items) or "(none)",
            findings="\n".join(f"- {c['level']}: {c['msg']}" for c in static) or "(none)",
            files=", ".join(changed), diff=diff_text))
        if review is None:
            raw_notes.append(txt)

    runs, judge = [], None
    if a.run:
        ts0 = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        outdir = os.path.join(a.repo, "reports", f"{key}-{ts0}")
    else:
        outdir = os.path.join(a.repo, "reports", f"{key}-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}")
    os.makedirs(outdir, exist_ok=True)
    if a.run and cli_items:
        for it in cli_items:
            p = it["parsed"]
            if p.get("skip"):
                continue
            if it["source"] == "example" and (not p["ok"] or not safe_cli(p, a.allowed_mgr)):
                p["skip"] = "example CLI not runnable here (testbed not in --allowed-mgr, or not a plain python CLI)"
                static.append({"level": "INFO", "msg": f"CLI #{it['id']} (example) skipped: {p['skip']}"})
                continue
            if not p["ok"] or not safe_cli(p, a.allowed_mgr):
                static.append({"level": "FAIL", "msg": f"CLI #{it['id']} rejected by execution policy"})
                p["ok"] = False
        try:
            if not a.yes and not a.confirm_each:
                runnable = [it for it in cli_items if it["parsed"]["ok"] and not it["parsed"].get("skip")]
                for group in ("real", "virtual"):
                    items = [it for it in runnable if it["clients"] == group]
                    if not items:
                        continue
                    mgrs = ", ".join(sorted({it["parsed"]["mgr"] for it in items if it["parsed"]["mgr"]})) or "the testbed"
                    question = (f"\nRun {len(items)} real-client CLI(s) on {mgrs}? [y/N] " if group == "real" else
                                f"\nRun {len(items)} virtual-client CLI(s) on {mgrs}? They create stations on "
                                "the testbed. [y/N] ")
                    try:
                        ok = input(question).strip().lower() == "y"
                    except EOFError:
                        ok = False
                    if not ok:
                        for it in items:
                            it["parsed"]["skip"] = f"{group}-client CLI, declined at the start"
                        static.append({"level": "INFO", "msg": f"{len(items)} {group}-client CLI(s) declined at the start."})
            runs = execute(a, a.repo, ref, base, cli_items, outdir)
        except RuntimeError as e:
            sys.exit(str(e))
        if not a.cli_only:
            judge, txt = ask_json(JUDGE_PROMPT.format(
                bl_note=" and from the base branch for comparison" if a.baseline else "",
                outcomes=outcomes_txt, runs=fmt_runs_for_llm(runs)))
            if judge is None:
                raw_notes.append(txt)

    approvals = []
    if a.cli_only:
        overall, pending = cli_gate(static, runs), []
    else:
        overall, pending = gate(static, outcomes, review, judge, runs, a.run, extraction_ok, approvals)
    if a.approve and overall == "INCONCLUSIVE" and pending and sys.stdin.isatty():
        print("Review the complete Jira description and collected logs/artifacts before attesting:")
        print(jira["description"])
        print("Evidence directory:", outdir)
        if input("Is the extracted checklist complete? [y/N] ").strip().lower() != "y":
            pending = []
        for i in pending:
            print(f"Outcome {i}: {outcomes[i-1]}")
            evidence = input("Manual verification evidence (blank to skip): ").strip()
            if evidence and input("Attest this outcome was verified? [y/N] ").lower() == "y":
                approvals.append({"id": i, "evidence": evidence, "reviewer": getpass.getuser(),
                                  "time": datetime.datetime.now(datetime.timezone.utc).isoformat(), "ref": ref})
        overall, pending = gate(static, outcomes, review, judge, runs, a.run, extraction_ok, approvals)

    by_run, results = {r["id"]: r for r in runs}, []
    for it in cli_items:
        p, r = it["parsed"], by_run.get(it["id"])
        b = r["branch"] if r else None
        if b and b["rc"] == "STOPPED":
            status, reason = "SKIP", b["reason"]
        elif b:
            status = run_level(r)
            reason = ("script not found on the branch" if b["status"] != "ran" else
                      "" if status == "PASS" else
                      (f"exit code {b['rc']}" + (f": {b['reason']}" if b.get("reason") else "")) if b["rc"] != 0 else
                      b.get("reason") or ", ".join(b["signals"]))
        else:
            status = "SKIP" if a.run else "NOT RUN"
            reason = ((r["skipped"] if r else None) or p.get("skip") or p.get("blocked") or p.get("err")
                      or ("rejected by execution policy (testbed not in --mgr/--allowed-mgr)" if a.run else ""))
        results.append({"id": it["id"], "source": it["source"], "kind": it["kind"], "clients": it["clients"],
                        "status": status, "reason": reason, "secs": b["secs"] if b else None,
                        "log": b["log"] if b else None, "cli": it["run_cli"], "original": it["cli"],
                        "changes": p.get("changes") or [],
                        "where": f"commit {it['commit']}" if it["source"] == "verified" else it["commit"],
                        "baseline_rc": r["baseline"]["rc"] if r and r.get("baseline") else None})
    res = {"jira": jira, "branch": branch, "ref": ref, "base": base, "outcomes": outcomes,
           "static": static, "clis": [{k: v for k, v in it.items() if k != "parsed"} for it in cli_items],
           "results": results,
           "review": review, "runs": runs, "judge": judge, "overall": overall,
           "omitted": omitted, "llm_raw_notes": raw_notes, "approvals": approvals, "pending": pending}
    report = os.path.join(outdir, "report.md")
    with open(report, "w", encoding="utf-8") as f:
        f.write(md_report(res))
    with open(os.path.join(outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, default=str)
    html_path = html_report(res, a, outdir)
    print(f"\nRESULTS: {sum(x['status'] == 'PASS' for x in results)} passed, "
          f"{sum(x['status'] == 'FAIL' for x in results)} failed, {sum(x['status'] == 'WARN' for x in results)} warning, "
          f"{sum(x['status'] == 'SKIP' for x in results)} skipped")
    for x in results:
        print(f"  #{x['id']:<3} {x['status']:<7} {x['source']}/{x['kind']}/{x['clients']:<8} {x['reason'] or ''}"[:200])
    print(f"\nOVERALL: {overall}\nReport: {report}" + (f"\nHTML report: {html_path}" if html_path else ""))

    if a.post:
        post_comment(a, branch, pr, report)
    sys.exit({"PASS": 0, "CLI_PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2, "REVIEW_ONLY": 3, "MANUAL_PASS": 2 if a.strict else 0}[overall])


if __name__ == "__main__":
    main()
