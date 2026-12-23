#!/usr/bin/env python3
"""
NAME: gen_suites_docs.py

PURPOSE:
    Writes every lf_l3_l4_suites.py call's options into its docstring, from the commands' own parsers
    (lf_l3_l4_toolbox.py suite / roam, lf_create_station.py create / connect / ...), so a script calling
    lf_l3_l4_suites sees every option it can pass. Run it after an option is added or changed: tools/toolbox_check.py
    fails while a docstring and its command disagree.

EXAMPLE:
    tools/gen_suites_docs.py        # (from the toolbox folder) rewrites the docstrings of lf_l3_l4_suites.py

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse, ast, inspect, os, sys, textwrap
TOOLBOX = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else
                          os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # tools/ -> toolbox
sys.path.insert(0, TOOLBOX)
import lf_l3_l4_suites as s, lf_l3_l4_toolbox as tb, lf_create_station as cs  # noqa: E402

W = 116  # + the 4 spaces of the function body = 120
IND = "    "
SKIP = {"help", "mgr", "mgr_port", "test"}


def parser_of(script, path):
    return s._subparser((tb if script == "toolbox" else cs).build_parser(), path)


def key_of(a):
    longs = [o for o in a.option_strings if o.startswith("--")]
    return longs[0].lstrip("-") if longs else a.dest


def kind_of(a):
    if isinstance(a, (argparse._StoreTrueAction, argparse._StoreConstAction)):
        return "True"
    if isinstance(a, argparse._AppendAction):
        return "[...]"
    if a.choices:
        out = []
        for c in map(str, a.choices):  # whole choices only, then "..."
            if len("|".join(out + [c])) > 36:
                return "|".join(out) + "|..."
            out.append(c)
        return "|".join(out)
    if a.default not in (None, "", argparse.SUPPRESS):
        return "default %s" % a.default
    return ""


def help_of(p, a):
    text = p._get_formatter()._expand_help(a) if a.help else ""
    return " ".join(text.split())


def lines_for(p, actions, skip=()):
    out = []
    for a in actions:
        if not a.option_strings or a.dest in SKIP or a.dest in skip:
            continue
        key, kind = key_of(a), kind_of(a)
        head = "%s%s=%s" % (IND * 2, key, (" (%s)" % kind) if kind else "")
        body = help_of(p, a)
        first = head.ljust(36) + " " if len(head) < 36 else head + " "
        wrapped = textwrap.wrap(body, W, initial_indent=first, subsequent_indent=IND * 2 + " " * 4,
                                break_long_words=False, break_on_hyphens=False) or [head]
        if len(wrapped) > 3:  # long help: the first three lines
            wrapped = wrapped[:3]
            wrapped[-1] = wrapped[-1][:W - 4].rstrip() + " ..."
        out += wrapped
    return out


def grouped(p, skip=(), only=None):
    out = []
    for g in p._action_groups:
        acts = [a for a in g._group_actions if a.option_strings and a.dest not in SKIP and a.dest not in skip]
        if not acts or (only and g.title not in only):
            continue
        title = g.title if g.title != "options" else "general"
        out.append("%s%s:" % (IND, title.split(":")[0].split(" (")[0] if len(title) > 60 else title))
        out += lines_for(p, acts, skip)
    return out


def doc(summary, body):
    text = [summary.rstrip()] + ([""] + body if body else [])
    return "\n".join([text[0]] + [(l if l.strip() else "") for l in text[1:]])


suite_p = parser_of("toolbox", ["suite"])
groups = [g.title for g in suite_p._action_groups]
L4 = next(t for t in groups if t.startswith("layer 4"))
L3 = next(t for t in groups if t.startswith("layer 3"))
GEN = next(t for t in groups if t.startswith("generic tab"))
RESET = next(t for t in groups if t.startswith("port reset"))
RUN_ARGS = {"device_list", "upstream", "duration"}
EVERY_RUN = IND + "Every run() option works here too (listed in run()); for this suite:"

docs = {}
docs["run"] = doc(
    s.run.__doc__.split("\n\n")[0].strip() if False else
    "Run suites (one name, a comma list or a list) on `clients` as `lf_l3_l4_toolbox.py suite` does.",
    [IND + "Args: names (http, ftp, ... or 'http,tcp'), mgr (LANforge), clients (device_list: all | virtual | real |",
     IND + "OS | SSID | resource | ports, comma list), upstream (wired port, e.g. 1.1.eth2), duration ('60s', '5m'),",
     IND + "mgr_port (8080).",
     IND + "Returns {\"passed\": bool, \"exit\": 0 | 1, \"error\": text or None, \"endpoints\": {endpoint: passed},",
     IND + "\"summary\": [summary rows], \"folder\": results folder, \"reports\": [report paths], "
     "\"argv\": [command line]};",
     IND + "a run that cannot start (no client matches, nothing created) returns passed False with the error.",
     "", IND + "Options (keyword = the `suite` option without dashes):"] + grouped(suite_p, RUN_ARGS))
for name, group in (("http", L4), ("ftp", L4), ("browser", L4), ("video", L4), ("tcp", L3), ("udp", L3),
                    ("tcp6", L3), ("udp6", L3), ("qos", L3), ("mcast", L3), ("ping", GEN), ("generic", GEN),
                    ("port_reset", RESET)):
    first = inspect.getdoc(getattr(s, name)).split("\n")[0]
    docs[name] = doc(first, ["%sArgs: mgr, clients (as run()), upstream=, duration= ..." % IND, "", EVERY_RUN]
                     + grouped(suite_p, RUN_ARGS, only={group}))
for name, path, own in (("roam_robot", ["roam", "robot"], {"robot_ip", "waypoints", "tests"}),
                        ("roam_attenuators", ["roam", "attenuators"], {"hop", "tests"})):
    p = parser_of("toolbox", path)
    suite_keys = {a.dest for a in suite_p._actions}
    extra = [a for a in p._actions if a.option_strings and a.dest not in suite_keys and a.dest not in SKIP | own]
    first = inspect.getdoc(getattr(s, name)).split("\n\n")[0]
    docs[name] = doc(first, [IND + "Options of `roam %s` (keyword = option without dashes):" % path[1]]
                     + lines_for(p, extra) + ["", IND + "Plus every run() option (traffic, clients, groups and "
                                                  "profiles, ...; listed in run())."])
for name, cmd, args in (("create_stations", "create", ""), ("connect", "connect", "device_list"),
                        ("disconnect", "disconnect", "device_list"), ("delete", "delete", "device_list"),
                        ("groups", "groups", ""), ("profiles", "profiles", ""), ("dut", "dut", ""),
                        ("set_radio", "set_radio", ""), ("vap", "vap", ""), ("vlan", "vlan", ""),
                        ("sniff", "sniff", "")):
    p = parser_of("stations", [cmd])
    first = inspect.getdoc(getattr(s, name)).split("\n\n")[0]
    docs[name] = doc(first, [IND + "Options of `lf_create_station.py %s` (keyword = option without dashes):" % cmd]
                     + grouped(p, {"device_list"} if args else set()))

# rewrite the docstrings in place
path = os.path.join(TOOLBOX, "lf_l3_l4_suites.py")
src = open(path).read()
tree = ast.parse(src)
lines = src.splitlines(keepends=True)
edits = []
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in docs:
        d = node.body[0]
        assert isinstance(d, ast.Expr) and isinstance(d.value, ast.Constant)
        text = docs[node.name]
        body = "\n".join((IND + l) if l.strip() and i else l for i, l in enumerate(text.split("\n")))
        edits.append((d.lineno, d.end_lineno, IND + '"""' + body + ('\n' + IND if "\n" in body else "") + '"""\n'))
for start, end, new in sorted(edits, reverse=True):
    lines[start - 1:end] = [new]
open(path, "w").write("".join(lines))
print("docstrings written:", len(edits))
