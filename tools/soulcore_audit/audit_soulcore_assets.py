#!/usr/bin/env python3
"""Deep empirical asset & localization audit for SoulCore custom patches.

STRICTLY READ-ONLY on the WoW installation directory.
"""
from __future__ import annotations

import json
import struct
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_mpqs  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
ADDON_AUDIT_JSON = REPO_ROOT / "docs" / "soulcore" / "addon_audit_raw.json"
OUT_JSON = REPO_ROOT / "docs" / "soulcore" / "assets_deep_audit.json"

# Localized block start columns (enUS slot 0) verified against benilla-formats/src/locale.rs
DBC_LOC_COLS = {
    "DBFilesClient\\Map.dbc": [5, 23, 40],
    "DBFilesClient\\AreaTable.dbc": [11],
    "DBFilesClient\\BarberShopStyle.dbc": [2, 19],
    "DBFilesClient\\DungeonEncounter.dbc": [5],
    "DBFilesClient\\Faction.dbc": [23, 40],
    "DBFilesClient\\LFGDungeons.dbc": [1, 32],
    "DBFilesClient\\MapDifficulty.dbc": [3],
    "DBFilesClient\\Spell.dbc": [136, 153, 170, 187],
    "DBFilesClient\\TalentTab.dbc": [1],
    "DBFilesClient\\WorldSafeLocs.dbc": [5],
}


def count_rescued_rows(dbc_bytes: bytes, cols: list[int]) -> dict:
    if not dbc_bytes or len(dbc_bytes) < 20 or dbc_bytes[:4] != b"WDBC":
        return {"error": "invalid WDBC"}
    rows, fields, rec_size, str_size = struct.unpack_from("<IIII", dbc_bytes, 4)
    if rec_size != fields * 4:
        return {"error": "non-uniform record size"}
    str_base = 20 + rows * rec_size
    str_block = dbc_bytes[str_base : str_base + str_size]

    def non_empty(off: int) -> bool:
        return 0 < off < len(str_block) and str_block[off] != 0

    rescued_cells = 0
    rescued_rows = 0
    zh_present_cells = 0
    en_only_rows_sample: list[dict] = []

    def get_str(off: int) -> str:
        if not non_empty(off):
            return ""
        end = str_block.find(b"\x00", off)
        return str_block[off : end if end != -1 else len(str_block)].decode("utf-8", errors="replace")

    for r in range(rows):
        base = 20 + r * rec_size
        row_id = struct.unpack_from("<I", dbc_bytes, base)[0]
        row_rescued = False
        for c in cols:
            if c + 4 >= fields:
                continue
            en_off = struct.unpack_from("<I", dbc_bytes, base + c * 4)[0]
            zh_off = struct.unpack_from("<I", dbc_bytes, base + (c + 4) * 4)[0]
            en_ok = non_empty(en_off)
            zh_ok = non_empty(zh_off)
            if zh_ok:
                zh_present_cells += 1
            elif en_ok:
                rescued_cells += 1
                row_rescued = True
                if len(en_only_rows_sample) < 5:
                    en_only_rows_sample.append({"id": row_id, "col": c, "enUS": get_str(en_off)[:60]})
        if row_rescued:
            rescued_rows += 1

    return {
        "rows": rows,
        "zhcn_non_empty_cells": zh_present_cells,
        "rescued_cells_en_fallback": rescued_cells,
        "rescued_rows": rescued_rows,
        "samples": en_only_rows_sample,
    }


def check_chunk_magic(data: bytes) -> str:
    if not data or len(data) < 4:
        return "EMPTY"
    return data[:4].decode("ascii", errors="replace")


def main() -> None:
    results: dict = {
        "dbc_fallback_rescue": {},
        "islandgeneric_wdt_adt": {},
        "m2_version_samples": {},
        "blp_magic_samples": {},
        "addon_real_missing_method_candidates": [],
    }

    # 1. Count rescued DBC rows in patch-zhCN-Z.MPQ
    z_mpq = audit_mpqs.MpqReader(audit_mpqs.WOW_DATA / "zhCN" / "patch-zhCN-Z.MPQ")
    try:
        for path, cols in DBC_LOC_COLS.items():
            raw = z_mpq.read_file(path)
            if raw:
                results["dbc_fallback_rescue"][path] = count_rescued_rows(raw, cols)
    finally:
        z_mpq.close()

    # 2. Sample islandgeneric WDT/ADT headers in patch-D.MPQ
    d_mpq = audit_mpqs.MpqReader(audit_mpqs.WOW_DATA / "patch-D.MPQ")
    try:
        files = [f for f in d_mpq.listfile() if "islandgeneric" in f.lower()]
        wdt_files = [f for f in files if f.lower().endswith(".wdt")]
        adt_files = [f for f in files if f.lower().endswith(".adt")]
        wdt_info = {}
        for wf in wdt_files:
            hdr = d_mpq.read_file(wf, max_bytes=64)
            if hdr and len(hdr) >= 12:
                mver_magic = hdr[0:4][::-1].decode("ascii", errors="replace")
                mver_size, mver_val = struct.unpack_from("<II", hdr, 4)
                wdt_info[wf] = {"top_chunk": mver_magic, "version": mver_val, "size_field": mver_size}
        adt_versions = Counter()
        for af in adt_files[:10]:
            hdr = d_mpq.read_file(af, max_bytes=32)
            if hdr and len(hdr) >= 12:
                magic = hdr[0:4][::-1].decode("ascii", errors="replace")
                _, ver = struct.unpack_from("<II", hdr, 4)
                adt_versions[f"{magic}_v{ver}"] += 1
        results["islandgeneric_wdt_adt"] = {
            "total_files": len(files),
            "wdt": wdt_info,
            "adt_count": len(adt_files),
            "adt_sampled_headers": dict(adt_versions),
        }
    finally:
        d_mpq.close()

    # 3. Sample M2 & BLP headers from patch-T, patch-M, patch-C, patch-R
    for mpq_name in ["patch-T.MPQ", "patch-M.MPQ", "patch-C.MPQ", "patch-R.MPQ"]:
        p = audit_mpqs.WOW_DATA / mpq_name
        if not p.exists():
            continue
        m = audit_mpqs.MpqReader(p)
        try:
            files = m.listfile()
            m2_files = [f for f in files if f.lower().endswith(".m2")][:50]
            blp_files = [f for f in files if f.lower().endswith(".blp")][:50]
            m2_vers = Counter()
            for mf in m2_files:
                hdr = m.read_file(mf, max_bytes=16)
                if hdr and len(hdr) >= 8:
                    magic = check_chunk_magic(hdr)
                    ver = struct.unpack_from("<I", hdr, 4)[0]
                    m2_vers[f"{magic}_v{ver}"] += 1
                else:
                    m2_vers["READ_FAIL"] += 1
            blp_magics = Counter()
            for bf in blp_files:
                hdr = m.read_file(bf, max_bytes=16)
                if hdr and len(hdr) >= 8:
                    magic = check_chunk_magic(hdr)
                    btype = struct.unpack_from("<I", hdr, 4)[0]
                    blp_magics[f"{magic}_t{btype}"] += 1
                else:
                    blp_magics["READ_FAIL"] += 1
            results["m2_version_samples"][mpq_name] = dict(m2_vers)
            results["blp_magic_samples"][mpq_name] = dict(blp_magics)
        finally:
            m.close()

    # 4. Inspect addon_audit_raw.json missing_methods for potential WoW APIs
    if ADDON_AUDIT_JSON.exists():
        data = json.loads(ADDON_AUDIT_JSON.read_text(encoding="utf-8"))
        wow_prefixes = (
            "Set", "Get", "Is", "Has", "Clear", "Refresh", "Try", "Undress",
            "Register", "Unregister", "Add", "Remove", "Show", "Hide",
            "Enable", "Disable", "Hook", "Send", "Update", "Scroll",
            "Start", "Stop", "Play", "Dress",
        )
        candidates = []
        for meth, addons in sorted(data.get("missing_methods", {}).items()):
            if meth.startswith(wow_prefixes):
                candidates.append({"method": meth, "addons": addons})
        results["addon_real_missing_method_candidates"] = candidates

    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== DEEP EMPIRICAL ASSET AUDIT ===")
    total_rescued_rows = 0
    total_rescued_cells = 0
    for path, st in results["dbc_fallback_rescue"].items():
        if "error" in st:
            print(f"  DBC {path}: ERROR {st['error']}")
            continue
        total_rescued_rows += st["rescued_rows"]
        total_rescued_cells += st["rescued_cells_en_fallback"]
        print(
            f"  DBC {path.split('\\\\')[-1]:<24}: rows={st['rows']:<6} "
            f"zh_ok={st['zhcn_non_empty_cells']:<6} rescued_rows={st['rescued_rows']:<5} "
            f"rescued_cells={st['rescued_cells_en_fallback']}"
        )
        if st["samples"]:
            print(f"    sample: {st['samples'][:2]}")
    print(f"  TOTAL rescued rows={total_rescued_rows}, rescued cells={total_rescued_cells}")
    print(f"  islandgeneric WDT/ADT: {results['islandgeneric_wdt_adt']}")
    print(f"  M2 samples: {results['m2_version_samples']}")
    print(f"  BLP samples: {results['blp_magic_samples']}")
    print(f"  Addon method candidates ({len(results['addon_real_missing_method_candidates'])}): "
          f"{[c['method'] for c in results['addon_real_missing_method_candidates'][:40]]}")
    print(f"Saved: {OUT_JSON}")


if __name__ == "__main__":
    main()
