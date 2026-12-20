#!/usr/bin/env python3
"""駅時刻表の事前生成（静的化）。

旧 timetable.html は開くたびに路線JSONを fetch し、方面選択時に
直通先計算のため全37路線JSON（計約44MB）を読み込んでいた。
このスクリプトは駅×路線ごとの静的ページ timetable/<路線>/<駅>.html と
検索用インデックス data/js/tt-index.js を事前生成する。

データ更新時はこのスクリプトを再実行すること:
    python3 tools/gen_timetable_pages.py

注意: operations.json（日付指定の臨時列車・運休）は静的ページに
反映できないため、中身がある場合は警告して停止する。
平日／休日ダイヤは両方をページ内に生成し、タブで切り替える
（差異がある路線のみ。現状は青山線のみ）。
"""
import html
import json
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSON_DIR = os.path.join(ROOT, "data", "json")
OUT_DIR = os.path.join(ROOT, "timetable")

LINE_FILES = [
    ("中央高速線", "#e60012"), ("今宮高速線", "#7f3f98"), ("中倉線", "#ffaa00"),
    ("黒崎小岩ライン", "#004A99"), ("今宮本線", "#004A99"), ("松代線", "#00b050"),
    ("吉田線", "#009944"), ("吉野線", "#5aa500"), ("大川線", "#00a0e9"),
    ("大野線", "#d600c8"), ("朝日線・小出線", "#ff6600"),
    ("横倉空港線・河合本線・横倉スカイアクセス線", "#c9a800"),
    ("水上線・西田線", "#00b7b7"), ("青山線", "#3050c0"), ("秋川本線", "#b03060"),
    ("北倉線", "#607d8b"), ("多田本線", "#795548"), ("山北線", "#558b2f"),
    ("新沢線", "#00838f"), ("河田線", "#6a1b9a"), ("和阪線", "#a67c00"),
    ("浜田本線", "#00695c"), ("扶桑本線", "#ad1457"), ("浜見線", "#4e342e"),
    ("森浜線", "#33691e"), ("赤倉本線", "#d81b60"), ("赤倉港線", "#283593"),
    ("新拠点線", "#4527a0"), ("小岩線・小阪線", "#6d4c41"), ("拠点本線", "#0277bd"),
    ("都心環状線", "#9e9d24"), ("吹雪環状線", "#3949ab"), ("赤津線", "#006064"),
    ("河津高速線・拠点高速線", "#bf360c"), ("横倉空港線（横倉）", "#7a6a00"),
    ("磯電線・技輪ドーム線・拠点小岩ライン", "#ad1457"), ("臨海線", "#00838f"),
]
LINE_COLOR = dict(LINE_FILES)
DATASET_INDEX = {name: i for i, (name, _) in enumerate(LINE_FILES)}
# 種別色（2026-12-18悠征指定）: 各停=黒・無表示、準急=緑、急行=赤、
# 快速急行=オレンジ、空港快速=オレンジ、通勤快速=ピンク、ライナー=水色、
# 特急=赤に下線、寝台特急=紫。指定外の種別は従来色を維持。
TYPE_COLORS = {
    "各停": "#10243e", "普通": "#10243e", "臨時": "#8d6e63",
    "準急": "#2e9e44", "急行": "#d9001b", "通急": "#e07b00",
    "快急": "#f97316", "空快": "#f97316", "通快": "#ec4899",
    "特急": "#d9001b", "臨特急": "#d9001b",
    "ライ": "#0284c7", "ライナー": "#0284c7",
    "寝特": "#7f3f98", "臨寝特": "#7f3f98",
    "快速": "#2563eb", "特快": "#7c3aed",
    "ホ快速": "#e07b00", "休快速": "#e07b00", "フェリー": "#0277bd",
}
# 愛称が種別欄に入っている特急（特〇表示の対象）
NAMED_EXPRESS_TYPES = {"秋津", "すいせい", "横倉", "うみ", "きぼ", "空港",
                       "しまなみ", "てんりゅう", "うみかぜ", "臨横倉"}
# 特〇の〇＝列車名の頭文字（ひらがな）。漢字名は読みの頭文字
NAME_HEAD_KANA = {"秋津": "あ", "横倉": "よ", "空港": "く", "赤城": "あ",
                  "加賀": "か", "春": "は", "天空": "て", "銀鳥": "ぎ"}
LOCAL_TYPES = {"各停", "普通"}
# 時刻表に出さない種別。臨時列車（臨時・臨特急・臨寝特・臨横倉など
# 種別が「臨」で始まるもの）は出さない（2026-12-19悠征指示）
HIDDEN_TYPES = {"回送", "試運転", "試", "貨物"}

def is_hidden(train):
    ty = train.get("type") or ""
    return ty in HIDDEN_TYPES or ty.startswith("臨")
# 高速線（2026-12-18悠征指示: 下線なし、特〇ではなく〇のみ。
# 例: す＝すいせい）
HIGH_SPEED_LINES = {"中央高速線", "今宮高速線", "河津高速線・拠点高速線"}
# 高速線は列車名ごとに色分け（2026-12-19悠征指示）。
# 中央・今宮は列車位置ページ（location.html）の既存色に合わせる
HIGH_SPEED_NAME_COLORS = {
    "すいせい": "#d9001b", "てんりゅう": "#009b8f",
    "うみかぜ": "#1b9bd8", "しまなみ": "#f08300",
    "うみくら": "#1b9bd8", "きぼう": "#f08300",
    "秋津": "#d9001b", "横倉": "#7c3aed", "空港": "#0284c7",
}
# 種別の正式名称（列車情報ページの表示名用。2026-12-19悠征指示）
FORMAL_TYPE_NAMES = {
    "各停": "各駅停車", "普通": "普通", "準急": "準急", "急行": "急行",
    "快速": "快速", "快急": "快速急行", "空快": "空港快速",
    "通快": "通勤快速", "特快": "特別快速", "ホ快速": "ホーム快速",
    "ホリ快": "ホリデー快速", "休快速": "休日快速",
    "特急": "特急", "臨特急": "臨時特急",
    "寝特": "寝台特急", "臨寝特": "臨時寝台特急",
    "ライ": "ライナー", "ライナー": "ライナー",
    "臨時": "臨時", "フェリー": "フェリー",
}


def is_high_speed(line, label):
    return line in HIGH_SPEED_LINES or "高速線" in (label or "")

# 正式路線区分（2026-12-18悠征指摘: 笹沢は笹山線表記など）。
# データセット名ではなく、駅が属する正式区分で表示する。境界駅は複数。
DISPLAY_NAMES = {
    "横倉空港線・河合本線・横倉スカイアクセス線": "横倉スカイアクセス線",
    "横倉空港線（横倉）": "横倉空港線",
    "磯電線・技輪ドーム線・拠点小岩ライン": "拠点小岩ライン",
}
LABEL_COLORS = {
    "赤倉都市線": "#004A99", "今宮線": "#004A99", "笹山線": "#00b050",
    "松代線": "#00b050", "横倉スカイアクセス線": "#c9a800", "横倉空港線": "#7a6a00",
    "中央線": "#ffaa00", "中倉線": "#ffaa00", "水上線": "#00b7b7", "西田線": "#00b7b7",
    "小岩線": "#6d4c41", "小阪線": "#6d4c41", "河津高速線": "#bf360c",
    "拠点高速線": "#bf360c", "朝日線": "#ff6600", "小出線": "#ff6600",
    "拠点小岩ライン": "#ad1457",
}
_km_cache = None
def _km_names(dataset):
    global _km_cache
    if _km_cache is None:
        _km_cache = load_json("km.json")
    return list(_km_cache.get(dataset, {}))

def _range(dataset, first, last):
    names = _km_names(dataset)
    return set(names[names.index(first):names.index(last) + 1])

def formal_labels(dataset, station):
    """駅が属する正式区分（境界駅は複数）。"""
    if dataset == "黒崎小岩ライン":
        seg = {
            "赤倉都市線": _range(dataset, "新赤倉", "有坂"),
            "今宮線": _range(dataset, "東秋津", "今宮"),
            "横倉スカイアクセス線": _range(dataset, "新田", "横倉空港") | {"松川橋"},
            "松代線": _range(dataset, "柴崎学園前", "平城山") | {"新松原"},
            "笹山線": _range(dataset, "平城山", "笹沢"),
        }
        all_names = set(_km_names(dataset))
        seg["黒崎小岩ライン"] = (all_names - seg["赤倉都市線"] - seg["今宮線"]
            - (seg["横倉スカイアクセス線"] - {"松川橋"})
            - (seg["松代線"] - {"新松原"}) - seg["笹山線"] | {"有坂", "東秋津"})
        order = ["黒崎小岩ライン", "赤倉都市線", "今宮線",
                 "横倉スカイアクセス線", "松代線", "笹山線"]
        return [x for x in order if station in seg[x]] or ["黒崎小岩ライン"]
    if dataset == "中倉線":
        labels = []
        if station in _range(dataset, "有坂", "吉野"):
            labels.append("中央線")
        if station in _range(dataset, "吉野", "新熱川"):
            labels.append("中倉線")
        return labels or ["中倉線"]
    if dataset == "水上線・西田線":
        labels = []
        if station in _range(dataset, "新金川", "東出"):
            labels.append("水上線")
        if station in _range(dataset, "東出", "新川山"):
            labels.append("西田線")
        return labels or ["水上線"]
    if dataset == "小岩線・小阪線":
        labels = []
        if station in _range(dataset, "第一拠点", "横電小岩"):
            labels.append("小岩線")
        if station in _range(dataset, "横電小岩", "和阪"):
            labels.append("小阪線")
        return labels or ["小岩線"]
    if dataset == "河津高速線・拠点高速線":
        if station in {"河合", "横倉", "横倉空港", "山下", "大井山", "秋津", "東秋津"}:
            return ["河津高速線"]
        return ["拠点高速線"]
    if dataset == "朝日線・小出線":
        labels = []
        if station not in _range(dataset, "青木", "新長井"):
            labels.append("朝日線")
        if station in _range(dataset, "小出", "新長井"):
            labels.append("小出線")
        return labels or ["朝日線"]
    return [DISPLAY_NAMES.get(dataset, dataset)]

# 境界駅の方向別ラベル（下り, 上り）。無い駅は区分名を連結表示。
DIR_LABELS = {
    ("黒崎小岩ライン", "有坂"): ("黒崎小岩ライン", "赤倉都市線"),
    ("黒崎小岩ライン", "東秋津"): ("今宮線", "黒崎小岩ライン"),
    ("黒崎小岩ライン", "平城山"): ("笹山線", "松代線"),
    ("中倉線", "吉野"): ("中倉線", "中央線"),
    ("水上線・西田線", "東出"): ("西田線", "水上線"),
    ("小岩線・小阪線", "横電小岩"): ("小阪線", "小岩線"),
}

def board_label(dataset, station, direction):
    pair = DIR_LABELS.get((dataset, station))
    if pair:
        return pair[0] if direction == "下り" else pair[1]
    return "・".join(formal_labels(dataset, station))

def page_label(dataset, station):
    return "・".join(formal_labels(dataset, station))

TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def parse_time(s):
    m = TIME_RE.match(s or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def esc(s):
    return html.escape(str(s), quote=True)


def load_json(name):
    with open(os.path.join(JSON_DIR, name), encoding="utf-8") as f:
        return json.load(f)


# ---------- ナイトエクスプレス秋川（定期10号・11号）の明示チェーン ----------
# 2026-12-20悠征指摘で判明した表示崩れの根本修正。
# この2本はフラグメント境界が旅客停車駅で接続しないため、下の通常ルール
# （同名・接続駅一致・30分以内・一意）では連結できない:
#   10号: 秋川本線1010Mは新熱川（運転停車）で終わり、今宮本線1010Mは
#         西秋川始発で秋川区間と重複し新熱川〜今宮は全駅通過、
#         黒崎7009は今宮・新松原・鶴原通過で本小岩が最初の時刻付き停車。
#         → 対応付けが成立せず、7009が本小岩始発表示になっていた。
#   11号: 黒崎7006→今宮本線1011Mは今宮で接続するが、今宮本線側は
#         新熱川（運転停車）を含む秋川区間が全駅通過で西秋川に直行し、
#         秋川本線1011M（門前台〜西秋川）が孤立していた。
# そのため列番で明示的に対応付ける（列番は変更しない、2026-12-20確定）。
# 新熱川は両方向とも運転停車（旅客扱いなし）。10号は0:35発の時刻付き、
# 11号は時刻なしで「運転停車」と表示する。
NEXA_NAME = "ナイトエクスプレス秋川"
NEXA_CHAINS = [
    [("秋川本線", "1010M"), ("今宮本線", "1010M"),
     ("黒崎小岩ライン", "7009")],   # 10号 西秋川→有坂
    [("黒崎小岩ライン", "7006"), ("今宮本線", "1011M"),
     ("秋川本線", "1011M")],        # 11号 有坂→西秋川
]
NEXA_FRAGMENTS = {frag for chain in NEXA_CHAINS for frag in chain}


def is_nexa_regular(line, train):
    return ((line, train.get("id")) in NEXA_FRAGMENTS
            and (train.get("name") or "") == NEXA_NAME)


# ---------- 直通対応付け（旧 timetable.html の buildThroughMaps と同一ルール） ----------
def build_through_maps(by_line):
    items = []
    for line, trains in by_line.items():
        for idx, t in enumerate(trains):
            evs = [(s["station"], parse_time(s["time"])) for s in t["stops"]]
            evs = [(st, m) for st, m in evs if m is not None]
            if line == "和阪線" and t.get("name") == "天空":
                continue
            if is_nexa_regular(line, t):
                continue  # 明示チェーンで対応付ける（通常ルール対象外）
            if is_hidden(t):
                continue
            if len(evs) >= 2:
                items.append(dict(line=line, idx=idx, train=t,
                                  fs=evs[0][0], fm=evs[0][1],
                                  ls=evs[-1][0], lm=evs[-1][1]))
    by_first = defaultdict(list)
    for it in items:
        by_first[(it["fs"], it["fm"])].append(it)
    nxt, prv = {}, {}

    def key(it):
        return (it["line"], it["idx"])

    for a in items:
        nm = a["train"].get("name")
        if not nm or key(a) in nxt:
            continue
        best = []
        max_gap = 90 if nm == "天空" else 30
        for gap in range(max_gap + 1):
            cs = [b for b in by_first.get((a["ls"], (a["lm"] + gap) % 1440), [])
                  if b["line"] != a["line"] and b["train"].get("name") == nm
                  and key(b) not in prv]
            if cs:
                best = cs
                break
        if len(best) == 1:
            nxt[key(a)] = key(best[0])
            prv[key(best[0])] = key(a)
    for a in items:
        t = a["train"]
        if t.get("name") or a["ls"] != "今宮" or t.get("type") != "普通" or key(a) in nxt:
            continue
        if a["line"] not in ("今宮本線", "黒崎小岩ライン"):
            continue
        other = "黒崎小岩ライン" if a["line"] == "今宮本線" else "今宮本線"
        cs = [b for b in by_first.get(("今宮", a["lm"]), [])
              if b["line"] == other and not b["train"].get("name")
              and b["train"].get("type") == "普通" and key(b) not in prv]
        if len(cs) == 1:
            nxt[key(a)] = key(cs[0])
            prv[key(cs[0])] = key(a)
    # ナイトエクスプレス秋川定期2本の明示チェーン（冒頭のNEXA_CHAINS参照）。
    # フラグメントが見つからない場合は表示崩れが再発するので停止する。
    for chain in NEXA_CHAINS:
        keys = []
        for line, tid in chain:
            found = [i for i, t in enumerate(by_line.get(line, []))
                     if t.get("id") == tid
                     and (t.get("name") or "") == NEXA_NAME]
            if len(found) != 1:
                raise ValueError(
                    f"ナイトエクスプレス秋川フラグメント {line}|{tid} が"
                    f"{len(found)}本（1本のはず）。列番・データを確認すること")
            keys.append((line, found[0]))
        for a, b in zip(keys, keys[1:]):
            nxt[a] = b
            prv[b] = a
    return nxt, prv


def chain_end(line, idx, mp):
    cur = (line, idx)
    seen = set()
    while cur in mp and cur not in seen:
        seen.add(cur)
        cur = mp[cur]
    return cur


def true_terminal(by_line, line, idx, mp, first):
    end_line, end_idx = chain_end(line, idx, mp)
    t = by_line[end_line][end_idx]
    evs = [s["station"] for s in t["stops"] if parse_time(s["time"]) is not None]
    if not evs:
        return ""
    return evs[0] if first else evs[-1]


def canonical_stations(trains):
    best = None
    for t in trains:
        if (best is None or len(t["stops"]) > len(best["stops"]) or
                (len(t["stops"]) == len(best["stops"]) and t.get("direction") == "下り"
                 and best.get("direction") != "下り")):
            best = t
    if not best:
        return []
    rows = [s["station"] for s in best["stops"]]
    if best.get("direction") == "上り":
        rows.reverse()
    return [s for i, s in enumerate(rows) if i == 0 or s != rows[i - 1]]


def train_label(train, line):
    """列車情報ページ等の表示名。種別は正式名称（快急→快速急行など）、
    高速線は列車名＋号数、ライナーは名前のみ（「ライ 黒崎ライナー」にしない）。
    2026-12-19悠征指示。"""
    ty, nm = train.get("type") or "", train.get("name") or ""
    if line in HIGH_SPEED_LINES and nm:
        m = re.match(r"(\d+)", str(train.get("id") or ""))
        if m:
            num = int(m.group(1))
            if line == "中央高速線" and 1000 <= num <= 4999:
                num %= 1000
            prefix = "臨時" if ty.startswith("臨") else ""
            return f"{prefix}{nm}{num}号"
        return nm
    if nm and "ライナー" in nm:
        return nm
    formal = FORMAL_TYPE_NAMES.get(ty, ty)
    if nm and formal and not nm.startswith(formal) and nm != ty:
        return f"{formal}{nm}"
    return nm or formal


def is_limited(train):
    return train.get("type") in NAMED_EXPRESS_TYPES or \
        train.get("type") in ("特急", "臨特急")


def type_color(train, high_speed=False):
    if high_speed:
        c = HIGH_SPEED_NAME_COLORS.get(train.get("name") or "")
        if c:
            return c
    if is_limited(train):
        return TYPE_COLORS["特急"]
    return TYPE_COLORS.get(train.get("type")) or "#607d8b"


def limited_head(train):
    """特〇の〇＝列車名の頭文字（ひらがな）。"""
    for src in (train.get("name") or "", train.get("type") or ""):
        if src:
            head = NAME_HEAD_KANA.get(src, src[0] if "ぁ" <= src[0] <= "ん" else "")
            if head:
                return head
    return ""


def type_mark(train, high_speed=False):
    """時刻の上に出す種別文字（2026-12-18悠征指定）。各停・普通は無表示。
    高速線は特を付けず頭文字のみ（す＝すいせい）。"""
    ty, nm = train.get("type") or "", train.get("name") or ""
    if ty in LOCAL_TYPES:
        return ""
    if is_limited(train):
        return limited_head(train) if high_speed else "特" + limited_head(train)
    return {"準急": "準", "急行": "急", "快急": "快急", "空快": "空急",
            "通快": "通快", "ライ": "ラ", "ライナー": "ラ",
            "寝特": "寝特", "臨寝特": "寝特", "快速": "快", "特快": "特快",
            "ホ快速": "ホ快", "休快速": "休快", "臨時": "臨",
            "フェリー": "船", "通急": "通急"}.get(ty, ty)


def type_tag(train, line):
    """凡例用の種別名。"""
    if is_limited(train):
        return "特急"
    return {"快急": "快速急行", "空快": "空港快速", "通快": "通勤快速",
            "ライ": "ライナー", "寝特": "寝台特急", "臨寝特": "寝台特急",
            "特快": "特別快速"}.get(train.get("type"), train.get("type") or "")


# 黒崎小岩ライン系統の正式区分チェーン（2026-12-18悠征指摘:
# 松川橋の黒崎小岩ライン上りに空港快速が入っていた。空港快速は
# 横倉スカイアクセス線。発車後に進入する区間で区分を振り分ける）。
KURO_TERMINALS = {
    "赤倉都市線": {"下り": "有坂", "上り": "新赤倉"},
    "黒崎小岩ライン": {"下り": "東秋津", "上り": "有坂"},
    "今宮線": {"下り": "今宮", "上り": "東秋津"},
    "横倉スカイアクセス線": {"下り": "松川橋", "上り": "横倉空港"},
    "松代線": {"下り": "平城山", "上り": "新松原"},
    "笹山線": {"下り": "笹沢", "上り": "平城山"},
}
_kuro_pair_section = None


def kuro_section(a, b):
    """黒崎系統で駅a→bの区間が属する正式区分。"""
    global _kuro_pair_section
    if _kuro_pair_section is None:
        names = _km_names("黒崎小岩ライン")

        def chain(first, last, prefix=None):
            seg = names[names.index(first):names.index(last) + 1]
            return ([prefix] if prefix else []) + seg

        chains = {
            "赤倉都市線": chain("新赤倉", "有坂"),
            "黒崎小岩ライン": chain("有坂", "東秋津"),
            "今宮線": chain("東秋津", "今宮"),
            "横倉スカイアクセス線": chain("新田", "横倉空港", "松川橋"),
            "松代線": chain("柴崎学園前", "平城山", "新松原"),
            "笹山線": chain("平城山", "笹沢"),
        }
        _kuro_pair_section = {}
        for label, stations in chains.items():
            for x, y in zip(stations, stations[1:]):
                _kuro_pair_section[(x, y)] = label
                _kuro_pair_section[(y, x)] = label
    return _kuro_pair_section.get((a, b), "黒崎小岩ライン")


def departures_all(by_line, nxt, prv, line, orig_map):
    """{方向: {駅名: [発車...]}} を1パスで作る。"""
    out = {"下り": defaultdict(list), "上り": defaultdict(list)}
    for idx, t in enumerate(by_line[line]):
        direction = t.get("direction")
        if direction not in out or is_hidden(t):
            continue
        if line == "今宮本線" and t.get("id") == "1010M" \
                and is_nexa_regular(line, t):
            # 10号の今宮本線フラグメントは秋川本線区間と重複する西秋川発と
            # 運転停車の新熱川しか時刻がなく、発車標には出さない
            # （西秋川発は秋川本線側の発車標に表示される）
            continue
        timed = [(ri, s) for ri, s in enumerate(t["stops"])
                 if parse_time(s["time"]) is not None]
        events = [s for _, s in timed]
        if len(events) < 2:
            continue
        own_dest = events[-1]["station"]
        dest = true_terminal(by_line, line, idx, nxt, False) or own_dest
        origin = true_terminal(by_line, line, idx, prv, True)
        seen = {}
        for i in range(len(events) - 1):
            seen[events[i]["station"]] = i
        for station, i in seen.items():
            if station == "新熱川" and is_nexa_regular(line, t):
                continue  # 運転停車のため旅客発車として出さない
            mins = parse_time(events[i]["time"])
            raw_idx = timed[i][0]
            # 分岐駅の次には入らない枝線の || エントリが並ぶため飛ばす
            next_station = next(
                (s["station"] for s in t["stops"][raw_idx + 1:]
                 if s["time"] != "||"), "")
            section = (kuro_section(station, next_station)
                       if line == "黒崎小岩ライン" else None)
            out[direction][station].append(dict(
                sort_min=mins + 1440 if mins < 240 else mins,
                hour=mins // 60, minute=mins % 60, dest=dest, own_dest=own_dest,
                origin=origin, leg_from=events[0]["station"], train=t,
                orig=orig_map[line][idx], section=section))
    for direction in out:
        for station in out[direction]:
            out[direction][station].sort(key=lambda d: d["sort_min"])
    return out


# ---------- ページ生成 ----------
HEADER = """<header>
<div class="logo"><h1><img src="../../images/imakyulogo.png" alt="今急電鉄 ロゴ" class="logo-img"></h1></div>
<nav>
<a href="../../index.html">ホーム</a>
<a href="../../route.html">路線・駅</a>
<a href="../../timetable.html">時刻表</a>
<a href="../../search/index.html">乗換案内</a>
<a href="https://raff-1073.github.io/Imakyu-ticket/">I-net</a>
<a href="../../celeste.html" class="nav-celeste"><img src="../../images/celeste-logo.png" alt="セレストクラス" class="nav-celeste-logo"></a>
</nav>
</header>"""

FOOTER = """<footer class="site-footer">
<div class="footer-inner">
<div class="footer-brand"><h2>今急電鉄</h2><p>IMAKYU RAILWAY</p></div>
<div class="footer-links">
<div><h3>ご利用案内</h3><a href="../../timetable.html">時刻表</a><a href="../../route.html">駅情報</a></div>
<div><h3>サイトについて</h3><a href="../../contact.html">お問い合わせ</a></div>
</div>
</div>
<div class="footer-bottom"><p>© 2026 Imakyu Railway. All Rights Reserved.</p></div>
</footer>"""


def representative_terminals(boards, fallback, station):
    """方向ごとの方面代表駅を行先から生成する。

    区分終端駅（fallback）行きが実際にあればそれを代表とし、無ければ
    最も多い行先（同数なら所要時間が長い方）を代表とする。
    boards: {day: {方向: [発車...]}}、fallback: {方向: 区分終端駅}
    """
    out = {}
    for direction in ("下り", "上り"):
        deps = [d for day in boards for d in boards[day][direction]]
        fb = fallback.get(direction) or ""
        if not deps:
            out[direction] = fb
            continue
        dests = Counter(d["dest"] for d in deps if d["dest"] != station)
        if fb and fb != station and fb in dests:
            out[direction] = fb
        elif dests:
            def longest(dest):
                best = 0
                for d in deps:
                    if d["dest"] != dest:
                        continue
                    times = [parse_time(s["time"]) for s in d["train"]["stops"]]
                    times = [t for t in times if t is not None]
                    if times:
                        dur = (times[-1] - d["sort_min"] % 1440) % 1440
                        best = max(best, dur)
                return best
            out[direction] = max(dests, key=lambda x: (dests[x], longest(x)))
        else:
            out[direction] = fb
    return out


def board_html(line, station, direction, terminal, deps, day_label,
               label_override=None):
    label = label_override or board_label(line, station, direction)
    high_speed = is_high_speed(line, label)
    color = LABEL_COLORS.get(label, LINE_COLOR[line])
    if not deps:
        where = (f"（{esc(terminal)}方面）"
                 if terminal and terminal != station else "")
        return (f'<div class="tt-empty">{esc(direction)}{where}に'
                f'発車する列車はありません。</div>')
    dest_count = Counter(d["dest"] for d in deps)
    primary = dest_count.most_common(1)[0][0]
    others = [d for d in dest_count if d != primary]
    first_chars = Counter(d[0] for d in others)
    mark_of = lambda d: "" if d == primary else (d[:2] if first_chars[d[0]] > 1 else d[0])
    by_hour = defaultdict(list)
    for d in deps:
        by_hour[d["hour"]].append(d)
    parts = [f'<div class="board" data-dir="{esc(direction)}" '
             f'data-dataset="{esc(line)}" data-color="{color}">',
             f'<div class="board-head" style="background:{color}">'
             f'<span class="bh-line">{esc(label)}</span>'
             f'<span class="bh-dir">{esc(direction)}　{esc(terminal)}方面</span>'
             f'<span class="bh-tt">{esc(day_label)}</span></div>',
             f'<div class="board-station"><span class="bs-name">{esc(station)}</span>'
             f'<span class="bs-sub">駅　発車時刻表</span></div>']
    for hour in by_hour:
        parts.append(f'<div class="b-hour"><div class="b-hour-num"><b>{hour}</b>'
                     f'<small>時</small></div><div class="b-mins">')
        for d in by_hour[hour]:
            t = d["train"]
            is_local = t.get("type") in LOCAL_TYPES
            mc = "" if is_local else type_color(t, high_speed)
            # 時刻の上: 種別文字（種別色）＋行先マーク（灰色）。
            # 各停は行先のみ（2026-12-18悠征指定）
            tmark, dmark = type_mark(t, high_speed), mark_of(d["dest"])
            # 当駅始発には●（2026-12-18悠征指示）。直通列車は
            # 直通先の始発駅で判定する
            is_origin = station == (d["origin"] or d["leg_from"])
            style = f' style="color:{mc};--tc:{mc}"' if mc else ""
            cls = "b-min" + ("" if is_local else " express") + \
                  (" ltd" if is_limited(t) and not high_speed else "")
            mark_html = ""
            if tmark or dmark or is_origin:
                mark_html = ('<span class="b-mark">'
                             + ('<span class="b-origin-mark">●</span>'
                                if is_origin else "")
                             + (f'<span class="b-type-mark">{esc(tmark)}</span>'
                                if tmark else "")
                             + (f'<span class="b-dest-mark">{esc(dmark)}</span>'
                                if dmark else "")
                             + "</span>")
            # 時刻タップで列車情報ページへ（2026-12-18悠征指示:
            # ポップアップではなくページ遷移）。d=データセット番号、
            # t=列車index、s=遷移元駅、m=発車分、c=路線色
            href = (f'../train.html?d={DATASET_INDEX[line]}&t={d["orig"]}'
                    f'&s={quote(station)}&m={d["sort_min"]}'
                    f'&c={quote(color)}')
            parts.append(
                f'<a class="{cls}"{style} data-min="{d["sort_min"]}" '
                f'href="{esc(href)}" '
                f'aria-label="{esc(train_label(t, line))} {esc(d["dest"])}行 '
                f'{d["hour"]}:{d["minute"]:02d}発'
                f'{"・当駅始発" if is_origin else ""}の列車情報">'
                + mark_html
                + f'{d["minute"]:02d}</a>')
        parts.append("</div></div>")
    type_set = {}
    for d in deps:
        t = d["train"]
        if t.get("type") in LOCAL_TYPES:
            continue
        if is_limited(t):
            # 凡例は各路線の特急に合わせて書く（例: 特い＝特急いまみや）
            name = t.get("name") or t.get("type") or ""
            if high_speed:
                label = f"{limited_head(t)}＝{name}"
            else:
                kind = "臨時特急" if t.get("type") == "臨特急" else "特急"
                label = f"特{limited_head(t)}＝{kind}{name}"
        else:
            tag = type_tag(t, line)
            if not tag:
                continue
            mark = type_mark(t, high_speed)
            label = f"{mark}＝{tag}" if mark and mark != tag else tag
        if label not in type_set:
            type_set[label] = type_color(t, high_speed)
    legend = ['<div class="board-legend"><div class="bl-row">'
              + ('<span><b>●</b>＝当駅始発</span>'
                 if any(station == (d["origin"] or d["leg_from"]) for d in deps)
                 else "")
              + f'<span><b>無印</b>＝{esc(primary)}行</span>'
              + "".join(f'<span><b>{esc(mark_of(d))}</b>＝{esc(d)}行</span>' for d in others)
              + "</div>"]
    if type_set:
        legend.append('<div class="bl-row">' + "".join(
            f'<span class="bl-type"><i style="background:{c}"></i>'
            f'<span style="color:{c};font-weight:700">{esc(tag)}</span></span>'
            for tag, c in type_set.items())
            + '<span>※時刻の上の文字は種別（各停は無表示）です</span></div>')
    if any(d["dest"] != d["own_dest"] for d in deps):
        legend.append('<div class="bl-row"><span>※行き先は直通先の最終駅を表示しています</span></div>')
    legend.append("</div>")
    parts.append("".join(legend) + "</div>")
    return "".join(parts)


def page_html(label, station, boards, other_labels, color="#004A99",
              terminal=None, has_deps=None):
    """other_labels: [(正式区分名, 色), ...]
    boards: {day_label: {direction: board_html}} day_label は '毎日' or '平日'/'休日'
    terminal: {方向: 代表行先駅}（方面表示用）。has_deps: {方向: 発車有無}。
    下り／上りの方面は方面タブ（ボタン）だけに書く（2026-12-19悠征指示。
    上部の路線バッジ＋方面チップはスマホで崩れるため廃止）。
    発車が無い方向はタブ自体を出さない（上りしかない駅は下りを出さない、逆も同じ）。
    路線選択（他の路線チップ）は駅名のすぐ下に置く（2026-12-19悠征指示）。
    """
    terminal = terminal or {}
    has_deps = has_deps or {}
    avail_dirs = [d for d in ("下り", "上り") if has_deps.get(d)] or ["下り"]
    default_dir = avail_dirs[0]

    def dir_name(direction):
        term = terminal.get(direction) or ""
        if term:
            return f"{direction} {term}方面"
        return direction

    day_labels = list(boards.keys())
    tabs = []
    if len(day_labels) > 1:
        tabs.append('<div class="tt-tabs" role="tablist">' + "".join(
            f'<button type="button" class="tt-tab" data-day="{esc(d)}">{esc(d)}ダイヤ</button>'
            for d in day_labels) + "</div>")
    # 上り／下り切替（2026-12-18悠征指示で復活。既定は発車のある方向。
    # 発車が無い方向のタブは出さない 2026-12-19悠征指示）
    dir_tabs = ('<div class="tt-tabs tt-dir-tabs" role="tablist" aria-label="方面">'
                + "".join(
                    '<button type="button" class="tt-tab tt-dir-tab'
                    + (" selected" if d == default_dir else "")
                    + f'" data-dir="{d}">{esc(dir_name(d))}</button>'
                    for d in avail_dirs)
                + "</div>")
    sections = []
    for day in day_labels:
        hidden = "" if day == day_labels[0] else " hidden"
        sections.append(
            f'<div class="tt-day" data-day="{esc(day)}"{hidden}>'
            + "".join(
                f'<div class="tt-dir" data-dir="{d}"'
                + ("" if d == default_dir else " hidden")
                + f'>{boards[day][d]}</div>'
                for d in avail_dirs)
            + "</div>")
    others = ""
    if other_labels:
        links = "".join(
            f'<a class="tt-chip" href="../{quote(lb)}/{quote(station)}.html">'
            f'<span class="tt-chip-dot" style="background:{c}"></span>{esc(lb)}</a>'
            for lb, c in other_labels)
        others = (f'<div class="tt-step tt-others"><div class="tt-step-label">{esc(station)}駅の'
                  f'他の路線</div><div class="tt-chips">{links}</div></div>')
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="description" content="今坂急行電鉄 {esc(label)} {esc(station)}駅の発車時刻表。">
<title>{esc(station)}駅 {esc(label)} 時刻表｜今坂急行電鉄</title>
<link rel="stylesheet" href="../../style.css">
<link rel="stylesheet" href="../tt.css">
</head>
<body>
{HEADER}
<main>
<section class="tt-page" data-station="{esc(station)}">
<p class="tt-crumb"><a href="../../timetable.html">時刻表</a> ＞ {esc(label)} ＞ {esc(station)}駅</p>
<h2 class="tt-title">{esc(station)}駅　{esc(label)}</h2>
{others}
{''.join(tabs)}
{dir_tabs}
{''.join(sections)}
<p class="tt-note">※掲載時刻はダイヤに基づく発車時刻です。通過列車は掲載していません。時刻をタップするとその列車の情報ページへ移動します。</p>
</section>
</main>
{FOOTER}
<script src="../tt.js"></script>
</body>
</html>
"""


TT_CSS = """/* 駅時刻表（事前生成ページ＋検索ページ共通） */
.tt-page{max-width:920px;margin:0 auto;padding:28px 16px 56px;}
.tt-title{color:#004A99;font-size:26px;margin:0 0 6px;}
.tt-summary{display:flex;flex-wrap:wrap;align-items:center;gap:7px 10px;margin:8px 0 2px;}
.tt-summary-line{color:#fff;font-size:14px;font-weight:800;letter-spacing:.04em;border-radius:6px;padding:4px 12px;}
.tt-summary-dir{background:#eef2f7;border:1px solid #c9d4e2;border-radius:999px;padding:4px 13px;font-size:14px;font-weight:700;color:#10243e;}
.tt-lead{color:#445;font-size:14px;margin:0 0 18px;}
.tt-crumb{font-size:13px;color:#678;margin:0 0 8px;}
.tt-crumb a{color:#004A99;}
.tt-controls{position:relative;display:flex;flex-wrap:wrap;gap:12px;align-items:center;background:#fff;border:1px solid #dde3ea;border-radius:12px;padding:14px 16px;box-shadow:0 4px 18px rgba(0,40,90,.06);}
.tt-controls label{font-weight:700;color:#004A99;font-size:14px;}
.tt-input-wrap{position:relative;flex:1;min-width:200px;}
.tt-controls input{width:100%;font-size:16px;padding:9px 12px;border:2px solid #c9d4e2;border-radius:8px;box-sizing:border-box;}
.tt-suggest{position:absolute;left:0;right:0;top:calc(100% + 4px);background:#fff;border:1px solid #c9d4e2;border-radius:8px;box-shadow:0 10px 28px rgba(0,40,90,.16);z-index:50;overflow:hidden;}
.tt-suggest:empty{display:none;}
.tt-suggest-item{padding:9px 12px;cursor:pointer;font-size:14.5px;color:#10243e;}
.tt-suggest-item:hover,.tt-suggest-item.active{background:#eef4fc;}
.tt-suggest-item .tt-suggest-lines{color:#678;font-size:12px;margin-left:8px;}
#ttBtn{background:#004A99;color:#fff;border:none;border-radius:8px;padding:10px 22px;font-size:14.5px;cursor:pointer;}
#ttBtn:hover{background:#0a5cbd;}
.tt-step{margin-top:18px;}
.tt-others{margin:12px 0 2px;}
.tt-step:empty{display:none;}
.tt-step-label{font-size:13px;font-weight:700;color:#004A99;margin-bottom:8px;}
.tt-step-label .tt-step-station{color:#10243e;font-size:15px;}
.tt-chips{display:flex;flex-wrap:wrap;gap:9px;}
.tt-chip{display:inline-flex;align-items:center;gap:8px;background:#fff;border:2px solid #c9d4e2;border-radius:999px;padding:9px 18px;font-size:15px;font-weight:700;color:#10243e;cursor:pointer;text-decoration:none;}
.tt-chip:hover{border-color:#004A99;}
.tt-chip .tt-chip-dot{width:12px;height:12px;border-radius:50%;flex:none;}
.tt-tabs{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 4px;}
.tt-dir-tabs{margin-top:8px;}
.tt-tab{background:#eef2f7;border:2px solid #c9d4e2;border-radius:999px;padding:7px 20px;font-size:14.5px;font-weight:700;color:#10243e;cursor:pointer;}
.tt-tab.selected{background:#004A99;border-color:#004A99;color:#fff;}
.board{margin-top:20px;background:#fff;border:2.5px solid #10243e;border-radius:10px;overflow:hidden;box-shadow:0 8px 26px rgba(0,30,70,.10);}
.board-head{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center;justify-content:space-between;color:#fff;padding:10px 16px;}
.board-head .bh-line{font-size:17px;font-weight:800;letter-spacing:.04em;}
.board-head .bh-dir{font-size:15px;font-weight:700;}
.board-head .bh-tt{font-size:12px;font-weight:700;border:1.5px solid rgba(255,255,255,.85);border-radius:5px;padding:1px 8px;letter-spacing:.14em;}
.board-station{display:flex;align-items:baseline;gap:12px;padding:12px 16px 8px;border-bottom:1px solid #d8dee6;}
.board-station .bs-name{font-size:31px;font-weight:900;color:#10243e;letter-spacing:.06em;}
.board-station .bs-sub{font-size:13px;color:#567;}
.b-hour{display:flex;border-bottom:1px solid #d8dee6;}
.b-hour:last-of-type{border-bottom:none;}
.b-hour-num{flex:none;width:54px;background:#eef2f7;border-right:1px solid #d8dee6;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:7px 0;}
.b-hour-num b{font-size:21px;font-weight:900;color:#10243e;font-variant-numeric:tabular-nums;line-height:1;}
.b-hour-num small{font-size:10.5px;color:#678;font-weight:700;}
.b-mins{flex:1;display:flex;flex-wrap:wrap;align-content:flex-start;padding:7px 8px 9px;gap:3px 1px;}
.b-min{position:relative;display:inline-block;width:43px;text-decoration:none;box-sizing:border-box;text-align:center;font-size:17.5px;font-weight:700;color:#10243e;font-variant-numeric:tabular-nums;padding:13px 0 3px;line-height:1.1;background:none;border:none;cursor:pointer;font-family:inherit;border-radius:6px;}
.b-min:hover,.b-min:focus-visible{background:#eef4fc;outline:none;}
.b-min.ltd{box-shadow:inset 0 -3px 0 var(--tc,#d9001b);}
.b-min.next{background:#004A99;color:#fff !important;box-shadow:0 0 0 2px #004A99;}
.b-min.next .b-mark{color:#cfe2f7;}
.b-min.past{opacity:.38;}
.b-mark{position:absolute;top:1px;left:50%;transform:translateX(-50%);font-size:9.5px;letter-spacing:-.02em;font-weight:700;white-space:nowrap;}
.b-origin-mark{color:#10243e;}
.b-min.next .b-origin-mark{color:#fff;}
.b-type-mark{color:inherit;}
.b-dest-mark{color:#667;}
.b-min.next .b-dest-mark{color:#cfe2f7;}
/* 列車情報ページ（時刻タップで遷移、Yahoo乗り換え案内風） */
.tr-page{max-width:640px;}
.tr-back{display:inline-block;margin:0 0 14px;font-size:14px;font-weight:700;color:#004A99;}
.tr-title{font-size:22px;font-weight:800;color:#004A99;margin:0 0 2px;}
.tr-sub{font-size:13px;color:#567;margin:0 0 8px;}
.tr-list{margin-top:10px;}
.tr-stop{display:flex;align-items:center;gap:14px;padding:0 8px;border-radius:6px;}
.tr-times{width:76px;flex:none;text-align:right;font-variant-numeric:tabular-nums;font-size:15px;color:#10243e;line-height:1.4;padding:7px 0;}
.tr-times small{font-size:11px;color:#678;margin-left:2px;}
.tr-rail{position:relative;width:24px;flex:none;align-self:stretch;display:flex;align-items:center;justify-content:center;}
.tr-rail::before{content:"";position:absolute;top:0;bottom:0;width:4px;background:var(--line-color,#004A99);}
.tr-stop:first-child .tr-rail::before{top:50%;}
.tr-stop:last-child .tr-rail::before{bottom:50%;}
.tr-dot{position:relative;z-index:1;width:16px;height:16px;border:3.5px solid var(--line-color,#004A99);border-radius:50%;background:#fff;box-sizing:border-box;flex:none;}
.tr-term{position:relative;z-index:1;background:#888;color:#fff;font-size:12px;font-weight:700;border-radius:3px;padding:1px 5px;height:fit-content;flex:none;}
.tr-name{font-size:16.5px;font-weight:700;color:#0a6ebd;padding:7px 0;}
.tr-name a{color:inherit;text-decoration:none;}
.tr-name a:hover{text-decoration:underline;}
.tr-stop.past{opacity:.45;}
.tr-stop.past .tr-rail::before{background:#b9c4d0;}
.tr-stop.past .tr-dot{border-color:#b9c4d0;background:#b9c4d0;width:12px;height:12px;}
.tr-stop.current{background:#c9f2c9;}
.board-legend{border-top:1px solid #d8dee6;background:#f7f9fc;padding:10px 16px;font-size:12.5px;color:#345;line-height:1.9;}
.board-legend .bl-row{display:flex;flex-wrap:wrap;gap:2px 16px;}
.board-legend b{color:#10243e;}
.board-legend .bl-type{display:inline-flex;align-items:center;gap:5px;}
.board-legend .bl-type i{width:10px;height:10px;border-radius:3px;display:inline-block;}
.tt-empty{padding:30px 16px;text-align:center;color:#567;font-size:14.5px;background:#fff;border:1px solid #dde3ea;border-radius:12px;margin-top:18px;}
.tt-note{font-size:12px;color:#789;margin-top:14px;}
@media (max-width:640px){
  .tt-page{padding:18px 12px 40px;}
  .tt-title{font-size:22px;}
  .board-station .bs-name{font-size:25px;}
  .b-hour-num{width:42px;}
  .b-min{width:37px;font-size:16.5px;}
}
"""

TT_JS = """// 駅時刻表（事前生成ページ用）：平日／休日タブ・上り下り切替・次の発車ハイライト
// 時刻タップは列車情報ページ（../train.html）への通常リンク遷移
"use strict";
(function () {
  var tabs = document.querySelectorAll(".tt-tab:not(.tt-dir-tab)");
  var days = document.querySelectorAll(".tt-day");
  function isHoliday(d) {
    var dow = d.getDay();
    if (dow === 0 || dow === 6) return true;
    var y = d.getFullYear(), m = d.getMonth() + 1, day = d.getDate();
    var nthMon = function (mm, n) {
      var w = new Date(y, mm - 1, 1).getDay();
      return 1 + ((8 - w) % 7) + (n - 1) * 7;
    };
    var fixed = ["1/1", "2/11", "2/23", "4/29", "5/3", "5/4", "5/5", "8/11", "11/3", "11/23"];
    if (fixed.indexOf(m + "/" + day) >= 0) return true;
    if ((m === 1 && day === nthMon(1, 2)) || (m === 7 && day === nthMon(7, 3)) ||
        (m === 9 && day === nthMon(9, 3)) || (m === 10 && day === nthMon(10, 2))) return true;
    if (m === 3 && day === Math.floor(20.8431 + 0.242194 * (y - 1980)) - Math.floor((y - 1980) / 4)) return true;
    if (m === 9 && day === Math.floor(23.2488 + 0.242194 * (y - 1980)) - Math.floor((y - 1980) / 4)) return true;
    return false;
  }
  function selectDay(label) {
    tabs.forEach(function (t) { t.classList.toggle("selected", t.dataset.day === label); });
    days.forEach(function (s) { s.hidden = s.dataset.day !== label; });
    highlight();
  }
  tabs.forEach(function (t) {
    t.addEventListener("click", function () { selectDay(t.dataset.day); });
  });
  if (tabs.length) selectDay(isHoliday(new Date()) ? "休日" : "平日");

  // 上り／下り切替
  var dirTabs = document.querySelectorAll(".tt-dir-tab");
  function selectDir(dir) {
    dirTabs.forEach(function (t) {
      t.classList.toggle("selected", t.dataset.dir === dir);
    });
    document.querySelectorAll(".tt-dir").forEach(function (s) {
      s.hidden = s.dataset.dir !== dir;
    });
    highlight();
  }
  dirTabs.forEach(function (t) {
    t.addEventListener("click", function () { selectDir(t.dataset.dir); });
  });

  function highlight() {
    var now = new Date();
    var nowMin = now.getHours() * 60 + now.getMinutes();
    if (nowMin < 240) nowMin += 1440;
    document.querySelectorAll(".tt-day:not([hidden]) .tt-dir:not([hidden]) .board").forEach(function (board) {
      var mins = board.querySelectorAll(".b-min");
      var nextFound = false;
      mins.forEach(function (el) {
        var m = parseInt(el.dataset.min, 10);
        el.classList.remove("next", "past");
        if (m < nowMin) el.classList.add("past");
        else if (!nextFound) { el.classList.add("next"); nextFound = true; }
      });
    });
  }
  highlight();
})();
"""


# 列車情報ページ（2026-12-18悠征指示: ポップアップではなくページ遷移）。
# 列車ごとに静的生成すると数万ページになるため、共通ページ train.html が
# クエリ（d=データセット番号, t=列車index, s=遷移元駅, m=発車分, c=路線色）を
# 読み、詳細JS（tt-detail/<路線>.js）を<script>で遅延読み込みして描画する。
# fetchを使わないのでfile://（zip展開）でも動く。
TRAIN_JS = """// 列車情報ページ：停車駅と着/発時刻、駅名タップでその駅の時刻表へ
"use strict";
(function () {
  var DATASETS = __DATASETS__;
  var q = new URLSearchParams(location.search);
  var dataset = DATASETS[parseInt(q.get("d"), 10)] || "";
  var trainIdx = q.get("t") || "";
  var pageStation = q.get("s") || "";
  var depMin = parseInt(q.get("m"), 10);
  var color = q.get("c") || "#004A99";
  var body = document.getElementById("trBody");
  var back = document.getElementById("trBack");
  if (back) back.addEventListener("click", function (e) {
    if (history.length > 1) { e.preventDefault(); history.back(); }
  });
  function fmt(m) {
    m = ((m % 1440) + 1440) % 1440;
    return Math.floor(m / 60) + ":" + ("0" + (m % 60)).slice(-2);
  }
  function escHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
               "'": "&#39;" }[c];
    });
  }
  function fail(msg) { body.innerHTML = '<p class="tr-sub">' + msg + "</p>"; }
  if (!dataset) { fail("列車が指定されていません。"); return; }
  var sc = document.createElement("script");
  sc.src = "tt-detail/" + encodeURIComponent(dataset) + ".js";
  sc.onload = function () {
    var data = (window.__ttDetail || {})[dataset];
    var entry = data && data.trains[trainIdx];
    if (!entry) { fail("この列車の情報はありません。"); return; }
    var label = entry[0], stops = entry[1];
    var cur = -1;
    stops.forEach(function (s, i) {
      if (data.stations[s[0]] === pageStation && s[2] >= 0 &&
          !isNaN(depMin) && s[2] % 1440 === depMin % 1440) cur = i;
    });
    if (cur < 0) stops.forEach(function (s, i) {
      if (cur < 0 && data.stations[s[0]] === pageStation) cur = i;
    });
    var dest = data.stations[stops[stops.length - 1][0]];
    document.title = label + " " + dest + "行 列車情報｜今坂急行電鉄";
    var html = '<p class="tr-title">' + escHtml(label) + " " + escHtml(dest) +
      '行</p><p class="tr-sub">' + escHtml(pageStation) + "駅 " +
      (isNaN(depMin) ? "" : fmt(depMin) + "発") +
      '</p><div class="tr-list" style="--line-color:' + escHtml(color) + '">';
    stops.forEach(function (s, i) {
      var cls = "tr-stop" + (i < cur ? " past" : "") +
        (i === cur ? " current" : "");
      var arr = s[1], dep = s[2];
      // 着時刻が無い中間停車駅は発時刻と同じ時刻で表示
      if (arr < 0 && dep >= 0 && i > 0 && i < stops.length - 1) arr = dep;
      var times = "";
      if (s[4]) {
        // 運転停車（旅客扱いなし）。時刻があれば発時刻を併記する
        if (dep >= 0) times += fmt(dep) + "<small>発</small><br>";
        times += "<small>運転停車</small>";
      } else {
        if (arr >= 0) times += fmt(arr) + "<small>着</small>";
        if (dep >= 0) times += (times ? "<br>" : "") + fmt(dep) +
          "<small>発</small>";
      }
      var marker = i === stops.length - 1
        ? '<span class="tr-term">着</span>' : '<span class="tr-dot"></span>';
      var name = escHtml(data.stations[s[0]]);
      var href = (data.links && s[3] >= 0) ? data.links[s[3]] : "";
      if (href) name = '<a href="' + escHtml(href) + '">' + name + "</a>";
      html += '<div class="' + cls + '"><div class="tr-times">' + times +
        '</div><div class="tr-rail">' + marker +
        '</div><div class="tr-name">' + name + "</div></div>";
    });
    body.innerHTML = html + "</div>";
    var curEl = body.querySelector(".tr-stop.current");
    if (curEl) curEl.scrollIntoView({ block: "center" });
  };
  sc.onerror = function () { fail("列車情報を読み込めませんでした。"); };
  document.head.appendChild(sc);
})();
"""


def train_page_html():
    header = HEADER.replace("../../", "../")
    footer = FOOTER.replace("../../", "../")
    datasets = json.dumps([name for name, _ in LINE_FILES],
                          ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="description" content="今坂急行電鉄 列車情報（停車駅と時刻）。">
<title>列車情報｜今坂急行電鉄</title>
<link rel="stylesheet" href="../style.css">
<link rel="stylesheet" href="tt.css">
</head>
<body>
{header}
<main>
<section class="tt-page tr-page">
<p class="tt-crumb"><a href="../timetable.html">時刻表</a> ＞ 列車情報</p>
<a class="tr-back" id="trBack" href="../timetable.html">＜ 時刻表に戻る</a>
<div id="trBody"><p class="tr-sub">読み込み中…</p></div>
<p class="tt-note">※駅名をタップするとその駅の時刻表へ移動します。</p>
</section>
</main>
{footer}
<script>{TRAIN_JS.replace("__DATASETS__", datasets)}</script>
</body>
</html>
"""


def _leg_stops(train):
    """停車駅のみ [(駅名, 着分 or -1, 発分 or -1), ...]（着/発ペアを統合）。"""
    out = []
    for s in train["stops"]:
        mins = parse_time(s["time"])
        if mins is None:
            continue
        if out and out[-1][0] == s["station"]:
            if s.get("kind") == "着":
                out[-1][1] = mins
            else:
                out[-1][2] = mins
        else:
            out.append([s["station"],
                        mins if s.get("kind") == "着" else -1,
                        mins if s.get("kind") != "着" else -1])
    return out


def write_train_details(raw, by_day, orig_map, through, station_labels):
    """列車詳細（停車駅と時刻）をデータセット別JSに事前生成する。

    時刻タップ時に tt.js が該当路線分だけ<script>で遅延読み込みする。
    JSON fetchだとfile://（zip展開して開く）でCORSに弾かれるためJS形式。
    直通列車は対応付けチェーン全体の停車駅を連結する。
    形式: {"stations": [駅名...], "links": [時刻表への相対リンク...],
           "trains": {"元index": [表示名, [[駅index, 着, 発, リンクindex]...]]}}
    運転停車（旅客扱いなし）は5要素目に1を付ける
    （ナイトエクスプレス秋川の新熱川。着・発は-1の場合がある）。
    駅名タップでその駅の時刻表へ飛べるよう、停車駅ごとに
    timetable/<正式区分>/<駅>.html へのリンク（train.htmlからの相対）を付ける。
    """
    nxt, prv = through["平日"]
    filtered_idx = {line: {orig: i for i, orig in enumerate(orig_map["平日"][line])}
                    for line, _ in LINE_FILES}
    detail_dir = os.path.join(OUT_DIR, "tt-detail")
    os.makedirs(detail_dir, exist_ok=True)
    total = 0
    for line, _ in LINE_FILES:
        if line == "横倉空港線・河合本線・横倉スカイアクセス線":
            continue  # 黒崎系統に包含され、ページから参照されない
        stations, station_idx, trains = [], {}, {}
        links, link_idx = [], {}

        def sidx(name):
            if name not in station_idx:
                station_idx[name] = len(stations)
                stations.append(name)
            return station_idx[name]

        def lidx(leg_line, st, next_st, prev_st):
            if leg_line == "黒崎小岩ライン":
                if next_st:
                    cands = [kuro_section(st, next_st)]
                elif prev_st:
                    cands = [kuro_section(prev_st, st)]
                else:
                    cands = formal_labels(leg_line, st)
            else:
                cands = formal_labels(leg_line, st)
            avail = station_labels.get(st, [])
            label = next((c for c in cands if c in avail),
                         avail[0] if avail else None)
            if not label:
                return -1
            href = quote(label) + "/" + quote(st) + ".html"
            if href not in link_idx:
                link_idx[href] = len(links)
                links.append(href)
            return link_idx[href]

        for orig, t in enumerate(raw[line]):
            if is_hidden(t):
                continue
            if len(_leg_stops(t)) < 2:
                continue
            legs = [(line, orig)]
            fi = filtered_idx[line].get(orig)
            if fi is not None:
                cur, seen = (line, fi), set()
                while cur in prv and cur not in seen:
                    seen.add(cur)
                    cur = prv[cur]
                    legs.insert(0, (cur[0], orig_map["平日"][cur[0]][cur[1]]))
                cur, seen = (line, fi), set()
                while cur in nxt and cur not in seen:
                    seen.add(cur)
                    cur = nxt[cur]
                    legs.append((cur[0], orig_map["平日"][cur[0]][cur[1]]))
            stops = []
            for leg_line, leg_orig in legs:
                leg_train = raw[leg_line][leg_orig]
                leg_stops = _leg_stops(leg_train)
                # ナイトエクスプレス秋川: 今宮本線フラグメントは秋川区間と
                # 重複する停車（西秋川）を含むため、旅客停車と運転停車の
                # 新熱川だけを残す。11号の新熱川は時刻なし運転停車を補う。
                operational = set()
                if is_nexa_regular(leg_line, leg_train):
                    if leg_line == "今宮本線" and leg_train.get("id") == "1010M":
                        leg_stops = [x for x in leg_stops
                                     if x[0] == "新熱川"]
                        operational = {"新熱川"}
                    elif leg_line == "今宮本線" \
                            and leg_train.get("id") == "1011M":
                        leg_stops = [x for x in leg_stops
                                     if x[0] == "今宮"] \
                            + [["新熱川", -1, -1]]
                        operational = {"新熱川"}
                    elif leg_line == "秋川本線" \
                            and leg_train.get("id") == "1010M":
                        operational = {"新熱川"}
                for i, (st, arr, dep) in enumerate(leg_stops):
                    next_st = leg_stops[i + 1][0] if i + 1 < len(leg_stops) else ""
                    prev_st = leg_stops[i - 1][0] if i > 0 else ""
                    lk = lidx(leg_line, st, next_st, prev_st)
                    is_operational = st in operational
                    if stops and stops[-1][0] == st:
                        if arr >= 0 and stops[-1][1] < 0:
                            stops[-1][1] = arr
                        if dep >= 0:
                            stops[-1][2] = dep
                        if stops[-1][3] < 0:
                            stops[-1][3] = lk
                        stops[-1][4] = stops[-1][4] or is_operational
                    else:
                        stops.append([st, arr, dep, lk, is_operational])
            # 着時刻が無い中間停車駅は発時刻と同じ時刻で表示する
            # （2026-12-18悠征指示。始発駅は発のみ、終着駅は着のみ。
            # 運転停車は除く）
            for i in range(1, len(stops) - 1):
                if stops[i][1] < 0 and stops[i][2] >= 0 \
                        and not stops[i][4]:
                    stops[i][1] = stops[i][2]
            trains[str(orig)] = [train_label(t, line),
                                 [[sidx(st), arr, dep, lk]
                                  + ([1] if operational else [])
                                  for st, arr, dep, lk, operational
                                  in stops]]
        data = json.dumps({"stations": stations, "links": links,
                           "trains": trains},
                          ensure_ascii=False, separators=(",", ":"))
        js = ("window.__ttDetail=window.__ttDetail||{};"
              "window.__ttDetail[" + json.dumps(line, ensure_ascii=False) +
              "]=" + data + ";")
        with open(os.path.join(detail_dir, line + ".js"), "w",
                  encoding="utf-8") as f:
            f.write(js)
        data = js
        total += len(data.encode("utf-8"))
    return total


def main():
    ops = load_json("operations.json")
    if ops.get("rules") or ops.get("extraTrains"):
        print("警告: operations.json に日付指定の運転情報があります。"
              "静的ページには反映できないため停止します。", file=sys.stderr)
        return 1
    raw = {}
    for line, _ in LINE_FILES:
        raw[line] = load_json(line + ".json")["trains"]
    stations = load_json("stations.json")

    # 平日／休日で列車集合が変わる路線だけ2系統生成する
    by_day, orig_map = {}, {}
    for day in ("平日", "休日"):
        by_day[day], orig_map[day] = {}, {}
        for line, trains in raw.items():
            pairs = [(i, t) for i, t in enumerate(trains)
                     if not t.get("day") or t["day"] == day]
            orig_map[day][line] = [i for i, _ in pairs]
            by_day[day][line] = [t for _, t in pairs]
    through = {day: build_through_maps(by_day[day]) for day in by_day}
    deps_all = {day: {line: departures_all(by_day[day], *through[day], line,
                                           orig_map[day])
                      for line, _ in LINE_FILES} for day in by_day}
    rows = {line: canonical_stations(raw[line]) for line, _ in LINE_FILES}

    if os.path.isdir(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    os.makedirs(OUT_DIR)
    with open(os.path.join(OUT_DIR, "tt.css"), "w", encoding="utf-8") as f:
        f.write(TT_CSS)
    with open(os.path.join(OUT_DIR, "tt.js"), "w", encoding="utf-8") as f:
        f.write(TT_JS)

    # 黒崎系統に含まれる重複データセット（松代線・旧横倉空港線）は、
    # 黒崎側に発車がある駅では生成しない（古い時刻で上書きしないため）
    covered_by = {"松代線": "黒崎小岩ライン",
                  "横倉空港線・河合本線・横倉スカイアクセス線": "黒崎小岩ライン"}

    def render_boards(line, name, boards, terminal, label_override=None):
        same = all(
            [(x["sort_min"], x["dest"]) for x in boards["平日"][dir_]] ==
            [(x["sort_min"], x["dest"]) for x in boards["休日"][dir_]]
            for dir_ in ("下り", "上り"))
        if same:
            return {"毎日": {d: board_html(line, name, d, terminal[d],
                                           boards["平日"][d], "TIMETABLE",
                                           label_override)
                             for d in ("下り", "上り")}}
        return {day: {d: board_html(line, name, d, terminal[d],
                                    boards[day][d], day + "ダイヤ",
                                    label_override)
                      for d in ("下り", "上り")}
                for day in ("平日", "休日")}

    index = {}  # 駅名 -> [データセット名...]
    page_count = 0
    total_bytes = 0
    for entry in stations:
        name = entry["name"]
        usable = [ln for ln in entry["lines"] if ln in LINE_COLOR]
        merged = index.setdefault(name, [])
        for ln in usable:
            if ln not in merged:
                merged.append(ln)
    for name, usable in index.items():
        made = []  # (正式区分名, 色, rendered)
        seen_labels = set()
        for line in usable:
            cover = covered_by.get(line)
            if cover and cover in usable and any(
                    deps_all["平日"][cover][d].get(name)
                    for d in ("下り", "上り")):
                continue
            boards = {day: {d: deps_all[day][line][d].get(name, [])
                            for d in ("下り", "上り")}
                      for day in ("平日", "休日")}
            if not any(boards[d][dir_] for d in boards for dir_ in boards[d]):
                continue
            if line == "黒崎小岩ライン":
                # 正式区分ごとにページを分ける（空港快速は横倉スカイ側へ）
                labels = []
                for day in boards:
                    for d in boards[day]:
                        for dep in boards[day][d]:
                            if dep["section"] not in labels:
                                labels.append(dep["section"])
                for label in labels:
                    if label in seen_labels:
                        continue
                    sub = {day: {d: [x for x in boards[day][d]
                                     if x["section"] == label]
                                 for d in ("下り", "上り")}
                           for day in boards}
                    terminal = representative_terminals(
                        sub, KURO_TERMINALS[label], name)
                    rendered = render_boards(line, name, sub,
                                             terminal, label)
                    has_deps = {d: any(sub[day][d] for day in sub)
                                for d in ("下り", "上り")}
                    made.append((label, LABEL_COLORS.get(label,
                                                         LINE_COLOR[line]),
                                 rendered, terminal, has_deps))
                    seen_labels.add(label)
            else:
                label = page_label(line, name)
                if label in seen_labels:
                    continue
                fallback = {"下り": rows[line][-1] if rows[line] else "",
                            "上り": rows[line][0] if rows[line] else ""}
                terminal = representative_terminals(boards, fallback, name)
                rendered = render_boards(line, name, boards, terminal)
                has_deps = {d: any(boards[day][d] for day in boards)
                            for d in ("下り", "上り")}
                made.append((label,
                             LABEL_COLORS.get(label, LINE_COLOR[line]),
                             rendered, terminal, has_deps))
                seen_labels.add(label)
        for label, color, rendered, terminal, has_deps in made:
            others = [(lb, c) for lb, c, *_ in made if lb != label]
            page = page_html(label, name, rendered, others, color,
                             terminal, has_deps)
            d = os.path.join(OUT_DIR, label)
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, name + ".html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(page)
            page_count += 1
            total_bytes += len(page.encode("utf-8"))
        index[name] = [lb for lb, *_ in made]
    index = {k: v for k, v in index.items() if v}

    # 列車情報ページ（共通1ページ＋クエリ）と列車詳細JS。
    # 駅名リンク先（正式区分）が確定した後に生成する
    with open(os.path.join(OUT_DIR, "train.html"), "w", encoding="utf-8") as f:
        f.write(train_page_html())
    detail_bytes = write_train_details(raw, by_day, orig_map, through, index)

    compact = [[name, lines] for name, lines in sorted(index.items())]
    js = ("// 駅時刻表検索インデックス（tools/gen_timetable_pages.py で生成）\n"
          "window.IMAKYU_TT_INDEX=" + json.dumps(compact, ensure_ascii=False,
                                                 separators=(",", ":")) + ";\n")
    with open(os.path.join(ROOT, "data", "js", "tt-index.js"), "w", encoding="utf-8") as f:
        f.write(js)
    print(f"生成: {page_count}ページ / {len(index)}駅 / 合計{total_bytes/1e6:.1f}MB "
          f"/ 平均{total_bytes/max(page_count,1)/1024:.1f}KB / インデックス{len(js.encode())/1024:.0f}KB "
          f"/ 列車詳細{detail_bytes/1e6:.1f}MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
