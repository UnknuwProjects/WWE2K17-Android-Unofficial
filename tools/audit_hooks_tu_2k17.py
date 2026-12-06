#!/usr/bin/env python3
"""Two-way hook-vs-config audit for WWE 2K17 (round 63).

    python3 tools/audit_hooks_tu_2k17.py [--repo ROOT]

Every address the host hooks or calls must have a config entry with
a matching name, and every config entry must be referenced from
src/ or be on the documented unreferenced list with its reason.
Reads the sources and the config only; writes nothing. Exit 0 when
the two directions agree, 1 otherwise.

How a hook site resolves (the round-53 trap): SVR_HOOK_* expands to
REX_EXTERN(__imp__##subroutine) + REX_FUNC(subroutine), so a literal
grep for sub_XXXXXXXX misses every D3D hook. The D3D names in
src/native/wwe2k17_d3d_names.h are #defines (D3DDevice_SetTexture ->
sub_82BA8E58), so a hook site naming D3DDevice_SetTexture IS a hook
on sub_82BA8E58. Names with no #define (D3DResource_*, D3DQuery_*,
*_Lock, bdBuildGammaRampLUT, rex_*, bdPhysical*, NtCreateFile, ...)
resolve through the SDK's XDK layer, not through config -- they are
listed, not failed. REX_HOOK(__imp__NtCreateFile, ...) hooks an SDK
kernel import, not a game function.

Branch status: each site is marked live or dead by a small
preprocessor simulation over the guards at the site
(SVR_NATIVE_RENDERER is defined for every target, so the #else
branches are dead; SVR_NO_DRAW_VERTICES and WWE12_NO_DESC_HOOKS are
defined in the D3D names header; WWE12_NO_BUFFER_UNLOCK,
WWE12_NO_SET_SCISSOR_RECT, WWE12_NO_BEGIN_VERTICES and
WWE12_NO_CREATE_SHADERS are not defined anywhere, so their #if
!defined(...) guards pass). A dead-branch reference still counts as
a reference for the config direction -- the code exists and would
need the symbol if the branch were ever enabled -- but the report
says which entries are dead-branch-only.
"""

import os
import re
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

# Guards the simulation treats as defined. SVR_NATIVE_RENDERER comes
# from cmake/native_renderer.cmake (defined for every target); the
# other two are #defined in src/native/wwe2k17_d3d_names.h.
DEFINED = {"SVR_NATIVE_RENDERER", "SVR_NO_DRAW_VERTICES",
           "WWE12_NO_DESC_HOOKS", "WWE2K17_NATIVE"}

# Config entries with no use site in src/, and why they stay.
# The three tail entries are codegen-internal (proven by their own
# `b` callers, work/2K17-COORDINATES.md section 4). The three cheat
# entries were registered in the round-53 preflight; the round-59
# cheat implementation calls the setter instead of the increment and
# reads back through the getter / full-test instead of has-stock /
# meter-getter, so these three are unused by current code.
KNOWN_UNREFERENCED = {
    "wwe2k17tu_tail_826E3558": "codegen-internal tail entry (b caller)",
    "wwe2k17tu_tail_82E0E38C": "codegen-internal tail entry (b caller)",
    "wwe2k17tu_tail_830CA7D0": "codegen-internal tail entry (b caller)",
    "sub_82541398": "cheat family (has-stock); R59 calls the setter, not this",
    "sub_825414D0": "cheat family (meter getter); R59 reads back via full-test",
    "sub_825440B8": "cheat family (stock increment); R59 calls setter(3)",
}

# D3D names the header maps but no hook site ever uses. Present and
# SynchronizeToPresentationInterval have no SVR_HOOK/REX_HOOK site;
# the comment in the header says Present was never called in 2K16's
# census either.
KNOWN_MAPPED_UNUSED = {"D3DDevice_Present",
                       "D3DDevice_SynchronizeToPresentationInterval"}

# Macro parameters, not real hook names (svr_hook.h and state.cpp
# define hook macros whose bodies mention these tokens).
MACRO_PARAMS = {"subroutine", "fn"}

SITE_PATTERNS = [
    ("REX_HOOK_RAW", re.compile(r"\bREX_HOOK_RAW\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)")),
    ("REX_FUNC", re.compile(r"\bREX_FUNC\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)")),
    ("REX_EXTERN", re.compile(r"\bREX_EXTERN\s*\(\s*(?:__imp__)?([A-Za-z_][A-Za-z0-9_]*)")),
    ("REX_HOOK", re.compile(r"\bREX_HOOK\s*\(\s*(?:__imp__)?([A-Za-z_][A-Za-z0-9_]*)")),
    ("SVR_HOOK_AFTER", re.compile(r"\bSVR_HOOK_AFTER\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)")),
    ("SVR_HOOK_BEFORE", re.compile(r"\bSVR_HOOK_BEFORE\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)")),
    ("SVR_HOOK_RESULT", re.compile(r"\bSVR_HOOK_RESULT\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)")),
    ("REX_STUB", re.compile(r"\bREX_STUB(?:_RETURN)?\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)")),
    ("BD_NOOP_RETURN", re.compile(r"\bBD_NOOP_RETURN\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)")),
]


def strip_comments(text):
    """Remove // and /* */ comments, keeping string literals intact."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif c == "'" and i + 2 < n and text[i + 2] == "'":
            out.append(text[i:i + 3])
            i += 3
        elif text[i:i + 2] == "//":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text[i:i + 2] == "/*":
            j = text.find("*/", i + 2)
            end = n if j < 0 else j + 2
            # Keep the newlines inside the comment so reported line
            # numbers still match the file.
            out.append("\n" * text[i:end].count("\n"))
            i = end
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_aliases(repo):
    """{D3DDevice_* name: sub_XXXXXXXX} from the D3D names header."""
    aliases = {}
    path = os.path.join(repo, "src", "native", "wwe2k17_d3d_names.h")
    # The line carries a trailing comment (the 2K16 address), so the
    # pattern must not anchor at end of line.
    pat = re.compile(r"^#define\s+(D3D\w+|Direct3D\w+)\s+(sub_[0-9A-Fa-f]{8})\b")
    for line in open(path):
        m = pat.match(line.strip())
        if m:
            aliases[m.group(1)] = m.group(2)
    return aliases


def eval_condition(cond):
    """Evaluate a #if condition over defined() only. Unknown macros
    count as not defined; anything else (defined(A) && defined(B),
    !defined(A), defined(A) || defined(B)) is evaluated literally.
    Returns True/False, or None when the condition cannot be read."""
    expr = cond.strip()
    expr = re.sub(r"defined\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)",
                  lambda m: "True" if m.group(1) in DEFINED else "False", expr)
    expr = re.sub(r"defined\s+([A-Za-z_][A-Za-z0-9_]*)",
                  lambda m: "True" if m.group(1) in DEFINED else "False", expr)
    # C operators to Python: ! (not !=), &&, ||.
    expr = re.sub(r"!(?!=)", " not ", expr)
    expr = expr.replace("&&", " and ").replace("||", " or ")
    words = re.findall(r"[A-Za-z]+", expr)
    if any(w not in ("True", "False", "not", "and", "or") for w in words):
        return None
    if re.search(r"[^A-Za-z() \t]", expr):
        return None
    try:
        return bool(eval(expr, {}, {}))
    except Exception:
        return None


def scan_file(path, rel, aliases):
    """All hook sites in one file: (macro, raw name, resolved name or
    None when SDK-side, live?, line)."""
    text = strip_comments(open(path).read())
    lines = text.split("\n")
    sites = []
    # Preprocessor stack: (parent_live, this_branch_live, any_taken).
    stack = []
    live = True
    in_macro_def = False
    for lineno, line in enumerate(lines, 1):
        s = line.strip()
        if in_macro_def:
            # A #define continues while its lines end with a backslash.
            if not s.endswith("\\"):
                in_macro_def = False
            continue
        if s.startswith("#define"):
            if s.endswith("\\"):
                in_macro_def = True
            continue  # macro definitions are not use sites
        if s.startswith("#if "):
            cond = eval_condition(s[4:])
            taken = bool(cond) if cond is not None else False
            stack.append((live, taken, taken))
            live = live and taken
            continue
        if s.startswith("#ifdef "):
            name = s[7:].strip()
            taken = name in DEFINED
            stack.append((live, taken, taken))
            live = live and taken
            continue
        if s.startswith("#ifndef "):
            name = s[8:].strip()
            taken = name not in DEFINED
            stack.append((live, taken, taken))
            live = live and taken
            continue
        if s.startswith("#elif "):
            if stack:
                parent, _taken, any_taken = stack[-1]
                cond = eval_condition(s[6:])
                taken = (not any_taken) and bool(cond) if cond is not None else False
                stack[-1] = (parent, taken, any_taken or taken)
                live = parent and taken
            continue
        if s.startswith("#else"):
            if stack:
                parent, _taken, any_taken = stack[-1]
                taken = not any_taken
                stack[-1] = (parent, taken, True)
                live = parent and taken
            continue
        if s.startswith("#endif"):
            if stack:
                parent, _taken, _any = stack.pop()
                live = parent
            continue
        for macro, pat in SITE_PATTERNS:
            for m in pat.finditer(line):
                name = m.group(1)
                if name in MACRO_PARAMS or name == "__imp__":
                    continue
                # A name that already looks like sub_XXXXXXXX is the
                # game function itself; anything else resolves through
                # the D3D names header, or is SDK-side when unmapped.
                if re.fullmatch(r"sub_[0-9A-Fa-f]{8}", name):
                    resolved = name
                else:
                    resolved = aliases.get(name)
                sites.append((macro, name, resolved, live, lineno))
    return sites


def run_audit(repo=REPO):
    with open(os.path.join(repo, "config", "functions.toml"), "rb") as fh:
        config = tomllib.load(fh)["functions"]
    config_names = {v.get("name", "") for v in config.values()}
    aliases = parse_aliases(repo)
    sites = []
    src = os.path.join(repo, "src")
    for root, _dirs, files in os.walk(src):
        for f in sorted(files):
            if not (f.endswith(".h") or f.endswith(".cpp")):
                continue
            path = os.path.join(root, f)
            sites.extend((os.path.relpath(path, repo),) + s
                         for s in scan_file(path, os.path.relpath(path, repo), aliases))
    referenced = {}
    sdk_side = {}
    for path, macro, name, resolved, live, lineno in sites:
        if resolved is not None:
            referenced.setdefault(resolved, []).append(
                (path, macro, name, live, lineno))
        else:
            sdk_side.setdefault(name, []).append((path, macro, live, lineno))
    failed, lines = [], []
    lines.append("config: %d entries" % len(config_names))
    lines.append("sites: %d hook/call sites in src/ (%d live, %d dead)"
                 % (len(sites), sum(1 for s in sites if s[4]),
                    sum(1 for s in sites if not s[4])))
    lines.append("resolved to a game sub_: %d names" % len(referenced))
    lines.append("SDK-side (no header #define): %d names" % len(sdk_side))
    # Direction 1: every hooked/called game function needs a config entry.
    missing = sorted(set(referenced) - config_names)
    if missing:
        failed.append("hook without config: %s" % ", ".join(missing))
        for name in missing:
            for path, macro, raw, live, lineno in referenced[name]:
                lines.append("FAIL hook without config: %s via %s %s at %s:%d (%s)"
                             % (name, macro, raw, path, lineno,
                                "live" if live else "dead"))
    else:
        lines.append("PASS every hooked/called game function has a config entry")
    # Direction 2: every config entry is referenced, or documented.
    unreferenced = sorted(config_names - set(referenced))
    unexpected = [n for n in unreferenced if n not in KNOWN_UNREFERENCED]
    if unexpected:
        failed.append("config without hook: %s" % ", ".join(unexpected))
        for name in unexpected:
            lines.append("FAIL config without hook: %s" % name)
    for name in sorted(set(unreferenced) & set(KNOWN_UNREFERENCED)):
        lines.append("PASS config without hook (documented): %s -- %s"
                     % (name, KNOWN_UNREFERENCED[name]))
    # The header maps two names nothing uses; anything else mapped
    # but unused is a finding, not a failure.
    mapped_unused = sorted(set(aliases) - {s[2] for s in sites})
    unexpected_unused = [n for n in mapped_unused if n not in KNOWN_MAPPED_UNUSED]
    if unexpected_unused:
        failed.append("mapped but unused: %s" % ", ".join(unexpected_unused))
        for name in unexpected_unused:
            lines.append("FAIL mapped but unused: %s -> %s" % (name, aliases[name]))
    for name in sorted(set(mapped_unused) & KNOWN_MAPPED_UNUSED):
        lines.append("PASS mapped but unused (documented): %s -> %s"
                     % (name, aliases[name]))
    # Dead-branch-only references: the symbol is needed only if the
    # branch is ever enabled. Listed, not failed.
    dead_only = sorted(n for n, uses in referenced.items()
                       if all(not u[3] for u in uses))
    if dead_only:
        lines.append("dead-branch-only references (%d): %s"
                     % (len(dead_only), ", ".join(dead_only)))
        for name in dead_only:
            for path, macro, raw, live, lineno in referenced[name]:
                lines.append("  dead: %s via %s %s at %s:%d"
                             % (name, macro, raw, path, lineno))
    # SDK-side names, grouped: informational.
    for name in sorted(sdk_side):
        uses = sdk_side[name]
        lines.append("sdk-side: %-38s %d site(s), %s"
                     % (name, len(uses),
                        "live" if any(u[2] for u in uses) else "dead"))
    return failed, lines, {"referenced": referenced, "sdk_side": sdk_side,
                           "unreferenced": unreferenced,
                           "mapped_unused": mapped_unused}


def main(argv):
    repo = argv[1] if len(argv) > 1 else REPO
    failed, lines, _detail = run_audit(repo)
    for line in lines:
        print(line)
    if failed:
        print("FAILED: %s" % "; ".join(failed))
        return 1
    print("OK: hook/config audit agrees")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
