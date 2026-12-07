#!/usr/bin/env python3
"""Locking test for tools/audit_hooks_tu_2k17.py (round 63).

    python3 tools/test_audit_hooks_tu_2k17.py [REPO_ROOT]

Two halves, following tools/test_match_preflight_tu_2k17.py:

  * synthetic fixtures (no game data): the #if condition evaluator
    over defined() (the `!` bug this round fixed: !defined(X) with X
    undefined must be True, not unevaluable), and the comment
    stripper preserving line numbers across a /* */ block.
  * the real audit over the repo (no game data needed): the two-way
    check agrees -- every hooked/called game function has a config
    entry, the only unreferenced config entries are the six
    documented ones (3 codegen-internal tails + 3 unused cheat
    family), the only mapped-but-unused D3D names are Present and
    SynchronizeToPresentationInterval, and the only dead-branch-only
    references are SetStreamSource and SetIndices.

Exit 0 only when every check passes; any failure exits 1.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import audit_hooks_tu_2k17 as h  # noqa: E402

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS %s" % name)
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


def test_synthetic():
    check("defined(SVR_NATIVE_RENDERER) is True",
          h.eval_condition("defined(SVR_NATIVE_RENDERER)") is True)
    check("!defined(WWE12_NO_BUFFER_UNLOCK) is True (undefined)",
          h.eval_condition("!defined(WWE12_NO_BUFFER_UNLOCK)") is True)
    check("!defined(WWE12_NO_DESC_HOOKS) is False (defined)",
          h.eval_condition("!defined(WWE12_NO_DESC_HOOKS)") is False)
    check("defined(A) && defined(B) with B undefined is False",
          h.eval_condition("defined(SVR_NATIVE_RENDERER) && "
                           "defined(WWE12_NO_CREATE_SHADERS)") is False)
    check("defined(A) || defined(B) with A defined is True",
          h.eval_condition("defined(SVR_NATIVE_RENDERER) || "
                           "defined(WWE12_NO_CREATE_SHADERS)") is True)
    check("an unreadable condition returns None",
          h.eval_condition("REXGLUE_VERSION >= 3") is None)

    # strip_comments keeps the newlines inside a /* */ block, so a
    # site after the block still reports its true line number.
    src = ("int a;\n/* a block\nspanning three\nlines */\n"
           "REX_FUNC(sub_82B74DF0);\n")
    stripped = h.strip_comments(src)
    check("comment stripper keeps block newlines",
          stripped.count("\n") == src.count("\n"))
    check("comment stripper keeps the site line",
          stripped.split("\n")[4].startswith("REX_FUNC"))


def test_audit(repo):
    failed, _lines, detail = h.run_audit(repo)
    check("hooks audit passes with no failures", failed == [], "%s" % (failed,))
    check("unreferenced config entries are exactly the six documented",
          sorted(detail["unreferenced"]) == sorted(h.KNOWN_UNREFERENCED),
          "%s" % (detail["unreferenced"],))
    check("mapped-but-unused D3D names are exactly the two documented",
          sorted(detail["mapped_unused"]) == sorted(h.KNOWN_MAPPED_UNUSED),
          "%s" % (detail["mapped_unused"],))
    dead_only = sorted(n for n, uses in detail["referenced"].items()
                       if all(not u[3] for u in uses))
    check("dead-branch-only references are SetStreamSource + SetIndices",
          dead_only == ["sub_82BD99C0", "sub_82BD9B68"], "%s" % (dead_only,))
    check("49 game functions are referenced",
          len(detail["referenced"]) == 49, "%d" % len(detail["referenced"]))
    check("51 SDK-side names are listed",
          len(detail["sdk_side"]) == 51, "%d" % len(detail["sdk_side"]))
    check("the D3D alias map has 22 entries",
          len(h.parse_aliases(repo)) == 22)


def main(argv):
    repo = argv[1] if len(argv) > 1 else ROOT
    test_synthetic()
    test_audit(repo)
    print("test_audit_hooks_tu_2k17: %d passed, %d failed" % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
