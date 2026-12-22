#!/usr/bin/env python3
"""Read-only offline MPQ & DBC inspector for SoulCore 3.3.5a custom patches.

STRICTLY READ-ONLY: never writes to the WoW client directory.
Outputs a structured JSON summary and prints a concise report.
"""
from __future__ import annotations

import bz2
import json
import os
import re
import struct
import sys
import zlib
from pathlib import Path

WOW_DATA = Path(r"D:\WoW335\WowClient_3.3.5_12340_zhCN\Data")
REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_JSON = REPO_ROOT / "docs" / "soulcore" / "mpq_audit_raw.json"

TARGET_PATCHES = [
    "patch-7.MPQ",
    "patch-C.MPQ",
    "patch-D.MPQ",
    "patch-M.MPQ",
    "patch-R.MPQ",
    "patch-T.MPQ",
    "zhCN/patch-zhCN-U.MPQ",
    "zhCN/patch-zhCN-Z.MPQ",
]

# MPQ crypt table (standard StormLib initialization)
def _build_crypt_table() -> list[int]:
    seed = 0x00100001
    table = [0] * 0x500
    for index1 in range(0x100):
        index2 = index1
        for _ in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB
            temp1 = (seed & 0xFFFF) << 0x10
            seed = (seed * 125 + 3) % 0x2AAAAB
            temp2 = seed & 0xFFFF
            table[index2] = temp1 | temp2
            index2 += 0x100
    return table


CRYPT = _build_crypt_table()


def _hash_string(name: str, hash_type: int) -> int:
    seed1 = 0x7FED7FED
    seed2 = 0xEEEEEEEE
    for ch in name.upper().encode("ascii", errors="ignore"):
        value = CRYPT[(hash_type << 8) + ch]
        seed1 = (value ^ ((seed1 + seed2) & 0xFFFFFFFF)) & 0xFFFFFFFF
        seed2 = (ch + seed1 + seed2 + ((seed2 << 5) & 0xFFFFFFFF) + 3) & 0xFFFFFFFF
    return seed1


def _decrypt_block(data: bytes, key: int) -> bytes:
    if len(data) < 4:
        return data
    seed = 0xEEEEEEEE
    out = bytearray(len(data))
    count = len(data) // 4
    for i in range(count):
        seed = (seed + CRYPT[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        ch = struct.unpack_from("<I", data, i * 4)[0]
        ch = (ch ^ ((key + seed) & 0xFFFFFFFF)) & 0xFFFFFFFF
        key = ((((~key << 0x15) & 0xFFFFFFFF) + 0x11111111) | (key >> 0x0B)) & 0xFFFFFFFF
        seed = (ch + seed + ((seed << 5) & 0xFFFFFFFF) + 3) & 0xFFFFFFFF
        struct.pack_into("<I", out, i * 4, ch)
    if len(data) % 4:
        out[count * 4 :] = data[count * 4 :]
    return bytes(out)


MPQ_FILE_IMPLODE = 0x00000100
MPQ_FILE_COMPRESS = 0x00000200
MPQ_FILE_ENCRYPTED = 0x00010000
MPQ_FILE_FIX_KEY = 0x00020000
MPQ_FILE_SINGLE_UNIT = 0x01000000
MPQ_FILE_DELETE_MARKER = 0x02000000
MPQ_FILE_EXISTS = 0x80000000


class MpqReader:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.fp = path.open("rb")
        header = self.fp.read(32)
        if header[:4] != b"MPQ\x1a":
            raise ValueError(f"Not an MPQ archive: {path}")
        (
            self.header_size,
            self.archive_size,
            self.format_version,
            self.sector_size_shift,
            self.hash_table_offset,
            self.block_table_offset,
            self.hash_table_entries,
            self.block_table_entries,
        ) = struct.unpack_from("<IIHHIIII", header, 4)
        self.sector_size = 512 << self.sector_size_shift

        self.fp.seek(self.hash_table_offset)
        ht_raw = self.fp.read(self.hash_table_entries * 16)
        ht_dec = _decrypt_block(ht_raw, _hash_string("(hash table)", 3))
        self.hash_table = [
            struct.unpack_from("<IIHHII", ht_dec, i * 16)[:4]
            for i in range(self.hash_table_entries)
        ] if False else [
            struct.unpack_from("<IIHHI", ht_dec, i * 16)
            for i in range(self.hash_table_entries)
        ]

        self.fp.seek(self.block_table_offset)
        bt_raw = self.fp.read(self.block_table_entries * 16)
        bt_dec = _decrypt_block(bt_raw, _hash_string("(block table)", 3))
        self.block_table = [
            struct.unpack_from("<IIII", bt_dec, i * 16)
            for i in range(self.block_table_entries)
        ]

    def close(self) -> None:
        self.fp.close()

    def _find_entry(self, name: str):
        norm = name.replace("/", "\\")
        index = _hash_string(norm, 0) & (self.hash_table_entries - 1)
        name_a = _hash_string(norm, 1)
        name_b = _hash_string(norm, 2)
        start = index
        while True:
            ha, hb, locale, platform, block_idx = self.hash_table[index]
            if block_idx == 0xFFFFFFFF:
                return None
            if block_idx != 0xFFFFFFFE and ha == name_a and hb == name_b:
                if block_idx < len(self.block_table):
                    return self.block_table[block_idx], norm
            index = (index + 1) & (self.hash_table_entries - 1)
            if index == start:
                return None

    def read_file(self, name: str, max_bytes: int | None = None) -> bytes | None:
        found = self._find_entry(name)
        if not found:
            return None
        (file_pos, comp_size, file_size, flags), norm = found
        if (flags & MPQ_FILE_EXISTS) == 0 or (flags & MPQ_FILE_DELETE_MARKER):
            return None
        if file_size == 0:
            return b""

        key = _hash_string(norm.rsplit("\\", 1)[-1], 3)
        if flags & MPQ_FILE_FIX_KEY:
            key = ((key + file_pos) ^ file_size) & 0xFFFFFFFF

        self.fp.seek(file_pos)
        raw = self.fp.read(comp_size)
        if flags & MPQ_FILE_SINGLE_UNIT:
            if flags & MPQ_FILE_ENCRYPTED:
                raw = _decrypt_block(raw, key)
            if (flags & MPQ_FILE_COMPRESS) and len(raw) < file_size:
                return _decompress_data(raw, file_size)
            return raw

        if (flags & MPQ_FILE_COMPRESS) == 0 and (flags & MPQ_FILE_IMPLODE) == 0:
            if flags & MPQ_FILE_ENCRYPTED:
                out = bytearray()
                for s_idx in range(0, len(raw), self.sector_size):
                    chunk = raw[s_idx : s_idx + self.sector_size]
                    out.extend(_decrypt_block(chunk, (key + s_idx // self.sector_size) & 0xFFFFFFFF))
                return bytes(out[:file_size])
            return raw[:file_size]

        sector_count = (file_size + self.sector_size - 1) // self.sector_size
        offsets_len = (sector_count + 1) * 4
        if len(raw) < offsets_len:
            return None
        offsets_raw = raw[:offsets_len]
        if flags & MPQ_FILE_ENCRYPTED:
            offsets_raw = _decrypt_block(offsets_raw, (key - 1) & 0xFFFFFFFF)
        offsets = struct.unpack(f"<{sector_count + 1}I", offsets_raw)

        out = bytearray()
        for i in range(sector_count):
            start, end = offsets[i], offsets[i + 1]
            if end < start or end > len(raw):
                return None
            sector = raw[start:end]
            if flags & MPQ_FILE_ENCRYPTED:
                sector = _decrypt_block(sector, (key + i) & 0xFFFFFFFF)
            expected = min(self.sector_size, file_size - i * self.sector_size)
            if len(sector) < expected and (flags & MPQ_FILE_COMPRESS):
                dec = _decompress_data(sector, expected)
                if dec is None:
                    return None
                out.extend(dec)
            else:
                out.extend(sector[:expected])
            if max_bytes is not None and len(out) >= max_bytes:
                break
        return bytes(out[: max_bytes if max_bytes is not None else file_size])

    def listfile(self) -> list[str]:
        data = self.read_file("(listfile)")
        if not data:
            return []
        text = data.decode("utf-8", errors="ignore")
        return [line.strip() for line in re.split(r"[\r\n;]+", text) if line.strip()]


def _decompress_data(data: bytes, expected_size: int) -> bytes | None:
    if not data:
        return b""
    mask = data[0]
    payload = data[1:]
    try:
        if mask == 0x02:
            return zlib.decompress(payload)
        if mask == 0x10:
            return bz2.decompress(payload)
        if mask == 0x00:
            return payload[:expected_size]
        if mask == 0x12:
            # bzip2 then zlib (rare)
            return zlib.decompress(bz2.decompress(payload))
    except Exception:
        return None
    return None


def parse_dbc_header(data: bytes) -> dict | None:
    if not data or len(data) < 20 or data[:4] != b"WDBC":
        return None
    rows, fields, rec_size, str_size = struct.unpack_from("<IIII", data, 4)
    return {
        "rows": rows,
        "fields": fields,
        "record_size": rec_size,
        "string_block_size": str_size,
        "total_bytes": len(data),
    }


def lookup_map_920(data: bytes) -> dict | None:
    hdr = parse_dbc_header(data)
    if not hdr or hdr["record_size"] != hdr["fields"] * 4:
        return None
    rows, fields, rec_size = hdr["rows"], hdr["fields"], hdr["record_size"]
    str_base = 20 + rows * rec_size
    str_block = data[str_base : str_base + hdr["string_block_size"]]

    def get_str(off: int) -> str:
        if off <= 0 or off >= len(str_block):
            return ""
        end = str_block.find(b"\x00", off)
        if end == -1:
            end = len(str_block)
        return str_block[off:end].decode("utf-8", errors="replace")

    for r in range(rows):
        base = 20 + r * rec_size
        map_id = struct.unpack_from("<I", data, base)[0]
        if map_id == 920:
            dir_off = struct.unpack_from("<I", data, base + 4)[0]
            enus_off = struct.unpack_from("<I", data, base + 5 * 4)[0] if fields > 5 else 0
            zhcn_off = struct.unpack_from("<I", data, base + 9 * 4)[0] if fields > 9 else 0
            loading_screen = struct.unpack_from("<I", data, base + 61 * 4)[0] if fields > 61 else 0
            return {
                "id": map_id,
                "directory": get_str(dir_off),
                "name_enUS": get_str(enus_off),
                "name_zhCN": get_str(zhcn_off),
                "loading_screen_col61": loading_screen,
                "fields": fields,
            }
    return None


def main() -> None:
    report: dict = {
        "wow_data": str(WOW_DATA),
        "alternate_mpq_present": (WOW_DATA / "alternate.MPQ").exists(),
        "alternate_mpq_size": (WOW_DATA / "alternate.MPQ").stat().st_size
        if (WOW_DATA / "alternate.MPQ").exists()
        else 0,
        "locale_zhcn_wow_ini": None,
        "locale_zhcn_fonts": [],
        "patches": {},
    }

    # Check locale-zhCN.MPQ for Wow.ini and Fonts
    locale_mpq = WOW_DATA / "zhCN" / "locale-zhCN.MPQ"
    if locale_mpq.exists():
        m = MpqReader(locale_mpq)
        try:
            ini = m.read_file("Wow.ini")
            if ini:
                report["locale_zhcn_wow_ini"] = ini.decode("utf-8", errors="replace").strip()
            for entry in m.listfile():
                if entry.lower().startswith("fonts\\") or entry.lower().startswith("fonts/"):
                    report["locale_zhcn_fonts"].append(entry)
            # Probe known zhCN font paths directly even if absent from listfile
            for probe in [
                r"Fonts\ARKai_T.TTF",
                r"Fonts\ARKai_C.TTF",
                r"Fonts\ARHei.TTF",
                r"Fonts\ZYKai_T.TTF",
                r"Fonts\ZYKai_C.TTF",
                r"Fonts\ZYHei.TTF",
                r"Fonts\FRIZQT__.TTF",
                r"Fonts\ARIALN.TTF",
                r"Fonts\MORPHEUS.TTF",
                r"Fonts\SKURRI.TTF",
            ]:
                if m._find_entry(probe) and probe not in report["locale_zhcn_fonts"]:
                    report["locale_zhcn_fonts"].append(f"[probed] {probe}")
        finally:
            m.close()

    for rel in TARGET_PATCHES:
        p = WOW_DATA / rel
        if not p.exists():
            report["patches"][rel] = {"exists": False}
            continue
        info: dict = {
            "exists": True,
            "size_bytes": p.stat().st_size,
            "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
            "listfile_count": 0,
            "dbcs": [],
            "fonts": [],
            "maps_summary": {},
            "map_920": None,
            "m2_count": 0,
            "wmo_count": 0,
            "blp_count": 0,
            "adt_count": 0,
            "wdt_count": 0,
        }
        try:
            m = MpqReader(p)
            try:
                files = m.listfile()
                info["listfile_count"] = len(files)
                maps_seen: dict[str, int] = {}
                for f in files:
                    fl = f.lower().replace("/", "\\")
                    if fl.endswith(".dbc"):
                        hdr_bytes = m.read_file(f, max_bytes=20 if "map.dbc" not in fl else None)
                        hdr = parse_dbc_header(hdr_bytes) if hdr_bytes else None
                        entry_info = {"name": f, "header": hdr}
                        if fl.endswith("\\map.dbc") and hdr_bytes:
                            m920 = lookup_map_920(hdr_bytes)
                            if m920:
                                info["map_920"] = m920
                        info["dbcs"].append(entry_info)
                    elif fl.startswith("fonts\\"):
                        info["fonts"].append(f)
                    elif fl.endswith(".m2"):
                        info["m2_count"] += 1
                    elif fl.endswith(".wmo"):
                        info["wmo_count"] += 1
                    elif fl.endswith(".blp"):
                        info["blp_count"] += 1
                    elif fl.endswith(".adt"):
                        info["adt_count"] += 1
                    elif fl.endswith(".wdt"):
                        info["wdt_count"] += 1
                    if fl.startswith("world\\maps\\"):
                        parts = fl.split("\\")
                        if len(parts) >= 3:
                            maps_seen[parts[2]] = maps_seen.get(parts[2], 0) + 1
                info["maps_summary"] = maps_seen
            finally:
                m.close()
        except Exception as e:
            info["error"] = str(e)
        report["patches"][rel] = info

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== SOULCORE 8-MPQ OFFLINE AUDIT ===")
    print(f"alternate.MPQ present={report['alternate_mpq_present']} size={report['alternate_mpq_size']}")
    print(f"zhCN Wow.ini: {repr(report['locale_zhcn_wow_ini'])}")
    print(f"zhCN Fonts: {report['locale_zhcn_fonts']}")
    for rel, info in report["patches"].items():
        if not info.get("exists"):
            print(f"  {rel}: MISSING")
            continue
        print(
            f"  {rel}: {info['size_mb']} MB | files={info['listfile_count']} "
            f"| DBC={len(info['dbcs'])} | ADT={info['adt_count']} | WDT={info['wdt_count']} "
            f"| M2={info['m2_count']} | WMO={info['wmo_count']} | BLP={info['blp_count']}"
        )
        if info.get("map_920"):
            print(f"    -> Map 920: {info['map_920']}")
        if info.get("maps_summary"):
            print(f"    -> Maps: {info['maps_summary']}")
        if info.get("dbcs"):
            for d in info["dbcs"][:15]:
                print(f"    -> DBC: {d['name']} {d['header']}")
            if len(info["dbcs"]) > 15:
                print(f"    -> ... (+{len(info['dbcs']) - 15} more DBCs)")
    print(f"Saved JSON: {OUT_JSON}")


if __name__ == "__main__":
    main()
