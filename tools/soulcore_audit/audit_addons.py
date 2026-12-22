#!/usr/bin/env python3
"""Read-only static API / widget / method / event audit for the 5 SoulCore addons.

Cross-references every extracted WoW API, CreateFrame type, widget method, and
RegisterEvent name against benilla-ui & benilla-app implementations.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ADDONS_ROOT = Path(r"D:\WoW335\WowClient_3.3.5_12340_zhCN\Interface\AddOns")
REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_JSON = REPO_ROOT / "docs" / "soulcore" / "addon_audit_raw.json"

TARGET_ADDONS = ["Journal", "Transmog", "WarbandCamp", "AIO_Client", "GuildLevels"]

RE_BLOCK_COMMENT = re.compile(r"--\[(=*)\[.*?\]\1\]", re.DOTALL)
RE_LINE_COMMENT = re.compile(r"--[^\n]*")
RE_LONG_STR = re.compile(r"\[(=*)\[.*?\]\1\]", re.DOTALL)
RE_DQUOTED = re.compile(r'"(?:\\.|[^"\\])*"')
RE_SQUOTED = re.compile(r"'(?:\\.|[^'\\])*'")

RE_EVENT = re.compile(r'RegisterEvent\s*\(\s*["\']([A-Z0-9_]+)["\']\s*\)')
RE_CREATE_FRAME = re.compile(r'CreateFrame\s*\(\s*["\']([A-Za-z0-9_]+)["\']')
RE_METHOD = re.compile(r':([A-Za-z_][A-Za-z0-9_]*)\s*\(')
RE_FUNC_CALL = re.compile(r'(?<![.\w:])([A-Za-z_][A-Za-z0-9_]*)\s*\(')

# Standard Lua 5.1 globals to exclude from WoW API checks
LUA_STD = {
    "if", "elseif", "while", "until", "for", "return", "function", "local", "and", "or", "not",
    "assert", "collectgarbage", "dofile", "error", "getfenv", "getmetatable", "ipairs", "load",
    "loadfile", "loadstring", "module", "next", "pairs", "pcall", "print", "rawequal", "rawget",
    "rawset", "require", "select", "setfenv", "setmetatable", "tonumber", "tostring", "type",
    "unpack", "xpcall", "format", "gsub", "gmatch", "match", "find", "sub", "len", "lower",
    "upper", "rep", "reverse", "byte", "char", "floor", "ceil", "abs", "min", "max", "sqrt",
    "sin", "cos", "tan", "atan2", "rad", "deg", "random", "randomseed", "huge", "pi",
    "insert", "remove", "sort", "concat", "getn", "tinsert", "tremove", "tsort", "tconcat",
    "strsub", "strlen", "strlower", "strupper", "strfind", "strrep", "strbyte", "strchar",
    "strtrim", "strsplit", "strjoin", "strconcat", "wipe", "unpack",
}


def strip_lua_comments(code: str) -> str:
    code = RE_BLOCK_COMMENT.sub("", code)
    return RE_LINE_COMMENT.sub("", code)


def strip_lua_strings_and_comments(code: str) -> str:
    code = strip_lua_comments(code)
    code = RE_LONG_STR.sub('""', code)
    code = RE_DQUOTED.sub('""', code)
    code = RE_SQUOTED.sub("''", code)
    return code


def collect_benilla_implemented_names() -> dict[str, set[str]]:
    """Collect string-literal registered globals, methods, widget kinds, and events from benilla."""
    ui_src = REPO_ROOT / "crates" / "benilla-ui" / "src"
    app_src = REPO_ROOT / "crates" / "benilla-app" / "src"
    re_set = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*)"')
    all_idents: set[str] = set()
    events: set[str] = set()
    frame_types: set[str] = set()

    for root in (ui_src, app_src):
        for p in root.rglob("*.rs"):
            text = p.read_text(encoding="utf-8", errors="ignore")
            for m in re_set.finditer(text):
                tok = m.group(1)
                all_idents.add(tok)
                if tok.isupper() and "_" in tok and len(tok) >= 6:
                    events.add(tok)
            for m in re.finditer(r'FrameKind::([A-Za-z]+)', text):
                frame_types.add(m.group(1).lower())
    return {
        "idents": all_idents,
        "events": events,
        "frame_types": frame_types,
    }


def main() -> None:
    benilla = collect_benilla_implemented_names()
    benilla_idents = benilla["idents"]
    benilla_events = benilla["events"]

    # Also collect all top-level function definitions inside the 5 addons themselves
    addon_defined_funcs: set[str] = set()
    re_def = re.compile(r'function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(')

    addon_stats: dict[str, dict] = {}
    all_events: dict[str, list[str]] = defaultdict(list)
    all_frame_types: dict[str, list[str]] = defaultdict(list)
    all_methods: dict[str, list[str]] = defaultdict(list)
    all_globals: dict[str, list[str]] = defaultdict(list)

    for addon in TARGET_ADDONS:
        root = ADDONS_ROOT / addon
        if not root.exists():
            addon_stats[addon] = {"exists": False}
            continue
        files = sorted(list(root.rglob("*.lua")) + list(root.rglob("*.xml")))
        total_lines = 0
        ev_set: set[str] = set()
        ft_set: set[str] = set()
        meth_set: set[str] = set()
        glob_set: set[str] = set()
        addon_msg_uses = 0

        for f in files:
            raw = f.read_text(encoding="utf-8", errors="ignore")
            total_lines += raw.count("\n") + 1
            if f.suffix.lower() == ".lua":
                nocomments = strip_lua_comments(raw)
                cleaned = strip_lua_strings_and_comments(raw)
                for m in re_def.finditer(nocomments):
                    addon_defined_funcs.add(m.group(1))
                for m in RE_EVENT.finditer(nocomments):
                    ev_set.add(m.group(1))
                for m in RE_CREATE_FRAME.finditer(nocomments):
                    ft_set.add(m.group(1))
                for m in RE_METHOD.finditer(cleaned):
                    meth_set.add(m.group(1))
                for m in RE_FUNC_CALL.finditer(cleaned):
                    name = m.group(1)
                    if name not in LUA_STD and name[0].isupper():
                        glob_set.add(name)
                if "SendAddonMessage" in nocomments or "CHAT_MSG_ADDON" in nocomments:
                    addon_msg_uses += 1
            else:
                # XML frame tags
                for m in re.finditer(r'<(Frame|Button|CheckButton|EditBox|ScrollFrame|Slider|StatusBar|DressUpModel|PlayerModel|Model|GameTooltip|MessageFrame|ScrollingMessageFrame|SimpleHTML|ColorSelect|Cooldown|Minimap)\b', raw):
                    ft_set.add(m.group(1))

        for e in ev_set:
            all_events[e].append(addon)
        for ft in ft_set:
            all_frame_types[ft].append(addon)
        for m in meth_set:
            all_methods[m].append(addon)
        for g in glob_set:
            all_globals[g].append(addon)

        addon_stats[addon] = {
            "exists": True,
            "file_count": len(files),
            "total_lines": total_lines,
            "events": sorted(ev_set),
            "frame_types": sorted(ft_set),
            "methods": sorted(meth_set),
            "globals_called": sorted(glob_set),
            "addon_msg_files": addon_msg_uses,
        }

    missing_events = {
        e: addons for e, addons in sorted(all_events.items())
        if e not in benilla_events and e not in benilla_idents
    }
    missing_methods = {
        m: addons for m, addons in sorted(all_methods.items())
        if m not in benilla_idents and m not in addon_defined_funcs
    }
    missing_globals = {
        g: addons for g, addons in sorted(all_globals.items())
        if g not in benilla_idents and g not in addon_defined_funcs
    }
    # Filter obvious addon helper prefixes to isolate real WoW API candidates
    wow_api_suspects = {
        g: addons for g, addons in missing_globals.items()
        if not any(g.startswith(p) for p in ("Journal_", "Transmog", "WC_", "Warband", "AIO", "GL_", "GuildLevels", "GOMove"))
    }

    report = {
        "addons": addon_stats,
        "summary": {
            "unique_events": len(all_events),
            "missing_events_count": len(missing_events),
            "unique_frame_types": len(all_frame_types),
            "unique_methods": len(all_methods),
            "missing_methods_count": len(missing_methods),
            "unique_globals_capital": len(all_globals),
            "missing_wow_api_suspects_count": len(wow_api_suspects),
        },
        "frame_types": {k: v for k, v in sorted(all_frame_types.items())},
        "missing_events": missing_events,
        "missing_methods": missing_methods,
        "missing_wow_api_suspects": wow_api_suspects,
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== SOULCORE 5-ADDON STATIC AUDIT ===")
    for a, st in addon_stats.items():
        if st.get("exists"):
            print(
                f"  {a:<14}: files={st['file_count']:<3} lines={st['total_lines']:<6} "
                f"events={len(st['events']):<3} frameTypes={len(st['frame_types']):<2} "
                f"methods={len(st['methods']):<3} addonMsgFiles={st['addon_msg_files']}"
            )
    print(f"Summary: {report['summary']}")
    print(f"FrameTypes: {list(all_frame_types.keys())}")
    print(f"Missing events ({len(missing_events)}): {list(missing_events.keys())}")
    print(f"Missing methods sample ({len(missing_methods)}): {list(missing_methods.keys())[:40]}")
    print(f"Missing WoW API suspects sample ({len(wow_api_suspects)}): {list(wow_api_suspects.keys())[:40]}")
    print(f"Saved JSON: {OUT_JSON}")


if __name__ == "__main__":
    main()
