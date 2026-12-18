#!/usr/bin/env python3
# OuDiaファイルから駅ごとの番線使用実績を集計して data/json/platforms.json を生成する
# (2026-12-17悠征指示「OuDiaがある路線から番線表示を作って」)
#
# 対象OuDia（~/workspace/your_files/）:
#   kurosaki_system_all_v33.oud2        黒崎小岩ライン系統（127駅）
#   yoshida_numbered_v2.oud2            吉田線
#   nakakura_numbered_v2.oud2           中倉線（吉野〜新熱川）
#   okawa_line_numbered_v1.oud2         大川線
#   new_daiya_with_upbound_v7_fix.oud2  中央高速線
#
# .oud2の注意点:
#   - BOM+CRLF。EkiJikokuは走行順（下りは駅順、上りは逆順）で、
#     上りの位置pは駅スロット N-1-p に対応する。
#   - $trk は0-based（n番線 = $(n-1)）。
#   - 通過エントリは時刻なし（裸の「2」や「2$0」）なので時刻ありのみ数える。
#   - 分岐駅のコピー（松川橋・新松原）は駅名で合算する。
#
# 中央高速線のOuDia番線は全駅1〜3番線で、有坂の手書き案内（11〜14番線）や
# 他線の番線と衝突する仮の値のため、駅ページ表示には使わない
# （gen_line_station_pages.py側で「—」行にする）。集計自体はここに残す。
import collections
import json
import os
import re

SITE = os.path.expanduser(
    "~/workspace/goals/imasaka-express-railway-homepage-help/files/site_fixed/今急公式サイト")
OUDIA_DIR = os.path.expanduser("~/workspace/your_files")
OUT = os.path.join(SITE, "data/json/platforms.json")

# key: (ファイル名, 路線表示名, サイトのデータセット名)
SOURCES = {
    "kurosaki": ("kurosaki_system_all_v33.oud2", "黒崎小岩ライン系統", "黒崎小岩ライン"),
    "yoshida": ("yoshida_numbered_v2.oud2", "吉田線", "吉田線"),
    "nakakura": ("nakakura_numbered_v2.oud2", "中倉線", "中倉線"),
    "okawa": ("okawa_line_numbered_v1.oud2", "大川線", "大川線"),
    "chuo_kosoku": ("new_daiya_with_upbound_v7_fix.oud2", "中央高速線", "中央高速線"),
}

ENTRY_RE = re.compile(r"^(\d+);([^$]*)(?:\$(.*))?$")


def parse_oud2(path):
    lines = open(path, "rb").read().decode("utf-8-sig").splitlines()
    names = [l[7:] for l in lines if l.startswith("Ekimei=")]
    types, trains, cur, curdir = [], [], None, None
    for l in lines:
        if l.startswith("Syubetsumei=") and cur is None:
            types.append(l[12:].strip())
        elif l in ("Kudari.", "Nobori."):
            curdir = "下り" if l == "Kudari." else "上り"
        elif l == "Ressya.":
            cur = {"dir": curdir}
        elif cur is not None:
            if l.startswith("Syubetsu="):
                cur["sy"] = int(l[9:])
            elif l.startswith("Ressyamei="):
                cur["name"] = l[10:]
            elif l.startswith("EkiJikoku="):
                cur["ej"] = l[10:].split(",")
            elif l == ".":
                trains.append(cur)
                cur = None
    return names, types, trains


def parse_entry(e):
    """(着時刻, 発時刻, 番線) 時刻なし（通過・空欄）は None"""
    if not e:
        return None
    m = ENTRY_RE.match(e)
    if not m:
        return None
    body, trk = m.group(2), m.group(3)
    arr = dep = None
    if "/" in body:
        a, d = body.split("/", 1)
        arr = a or None
        dep = d or None
    elif body:
        dep = body
    if arr is None and dep is None:
        return None
    return arr, dep, (int(trk) + 1 if trk not in (None, "") else None)


def aggregate(names, types, trains):
    """駅名 -> 番線 -> 実績"""
    n = len(names)
    agg = collections.defaultdict(lambda: collections.defaultdict(lambda: {
        "directions": collections.Counter(),
        "types": collections.Counter(),
        "destinations": collections.Counter(),
        "departures": 0,
        "arrivals_only": 0,
    }))
    for t in trains:
        timed = []
        for p, e in enumerate(t["ej"]):
            pr = parse_entry(e)
            if pr:
                slot = p if t["dir"] == "下り" else n - 1 - p
                timed.append((slot, pr))
        if not timed:
            continue
        dest = names[timed[-1][0]]
        for slot, (arr, dep, trk) in timed:
            if trk is None:
                continue
            a = agg[names[slot]][trk]
            a["directions"][t["dir"]] += 1
            a["types"][types[t["sy"]]] += 1
            if dep:
                a["departures"] += 1
                if dest != names[slot]:
                    a["destinations"][dest] += 1
            else:
                a["arrivals_only"] += 1
    return agg


def counter_list(counter):
    return [{"name": k, "count": v}
            for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))]


def main():
    stations = {}
    sources_meta = {}
    for key, (fname, label, dataset) in SOURCES.items():
        names, types, trains = parse_oud2(os.path.join(OUDIA_DIR, fname))
        agg = aggregate(names, types, trains)
        sources_meta[key] = {"file": fname, "line": label, "dataset": dataset,
                             "stations": len(names), "trains": len(trains)}
        for station, tracks in agg.items():
            entry = stations.setdefault(station, {})
            entry[key] = {
                str(trk): {
                    "directions": dict(a["directions"]),
                    "types": counter_list(a["types"]),
                    "destinations": counter_list(a["destinations"]),
                    "departures": a["departures"],
                    "arrivals_only": a["arrivals_only"],
                }
                for trk, a in sorted(tracks.items())
            }
        print(f"{key}: {fname} 駅{len(names)} 列車{len(trains)} "
              f"番線実績のある駅{len(agg)}")
    data = {
        "_meta": {
            "description": "OuDiaファイルから集計した駅ごとの番線使用実績"
                           "（番線×方向×種別×行先）。駅ページののりば案内生成に使う。"
                           "中央高速線の番線はOuDia上の仮値（全駅1〜3番線）のため表示には使わない。",
            "generated": "2026-12-17",
            "sources": sources_meta,
        },
        "stations": {name: stations[name] for name in sorted(stations)},
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"wrote {OUT}: {len(stations)} stations")


if __name__ == "__main__":
    main()
