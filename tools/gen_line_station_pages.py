#!/usr/bin/env python3
# 路線・駅ページ データ駆動生成 (2026-12-17)
# 既存手書きページのデザイン・構成をテンプレート基準にする。
import json, re, html, os, urllib.parse
from collections import defaultdict, Counter

SITE = os.path.expanduser("~/workspace/goals/imasaka-express-railway-homepage-help/files/site_fixed/今急公式サイト")
JSOND = os.path.join(SITE, "data/json")

def load(name):
    with open(os.path.join(JSOND, name), encoding="utf-8") as f:
        return json.load(f)

km = load("km.json")
stations_master = load("stations.json")
station_lines = {s["name"]: s["lines"] for s in stations_master}
# 西吉田は大川線と水上線・西田線で別駅（乗り換え不可、2026-12-18悠征指摘）。
# stations.jsonに同名2件あり辞書化で水上線側が勝ってしまうため、駅ページは大川線側に固定する。
station_lines["西吉田"] = ["大川線"]

LINE_SLUGS = {
 "黒崎小岩ライン":"kurosakikoiwa","中倉線":"nakakura","松代線":"matsushiro","大野線":"ono",
 "中央高速線":"chuo-kosoku","今宮本線":"imamiya-honsen","今宮高速線":"imamiya-kosoku",
 "北倉線":"kitakura","吉田線":"yoshida","吉野線":"yoshino","吹雪環状線":"fubuki-kanjo",
 "和阪線":"wasaka","多田本線":"tada-honsen","大川線":"okawa","小岩線・小阪線":"koiwa-kosaka",
 "山北線":"yamaboku","扶桑本線":"fuso-honsen","拠点本線":"kyoten-honsen","新拠点線":"shin-kyoten",
 "新沢線":"shinzawa","朝日線・小出線":"asahi-koide","森浜線":"morihama",
 "横倉空港線・河合本線・横倉スカイアクセス線":"yokokura-skyaccess",
 "横倉空港線（横倉）":"yokokura-kuko-yokokura","水上線・西田線":"mizukami-nishida",
 "河津高速線・拠点高速線":"kawazu-kyoten-kosoku","河田線":"kawata","浜田本線":"hamada-honsen",
 "浜見線":"hamami","磯電線・技輪ドーム線・拠点小岩ライン":"isoden-girin-kyotenkoiwa",
 "秋川本線":"akikawa-honsen","臨海線":"rinkai","赤倉本線":"akakura-honsen","赤倉港線":"akakura-ko",
 "赤津線":"akatsu","都心環状線":"toshin-kanjo","青山線":"aoyama",
}
# 既知の路線コードのみ（不明路線は付番しない）
# 2026-12-17付番: コードが決まっている路線は起点から01で付番（下のNUMBERING参照）。
# 合算データセット（水上線・西田線／小岩線・小阪線／河津高速線・拠点高速線）は
# 区間ごとにコードが違うため、ページヘッダーのコード表示は出さない。
LINE_CODES = {"黒崎小岩ライン":("IK","ik"),"中倉線":("NK","ic"),"松代線":("MS","ms"),
 "大野線":("IO","io"),"中央高速線":("CK","ck"),"今宮高速線":("MK","mk"),
 "吉田線":("IY","iy"),"青山線":("AO","ao"),"吉野線":("YN","yn"),
 "秋川本線":("AW","aw"),"北倉線":("KI","ki"),"和阪線":("WS","ws"),
 "浜田本線":("HH","hh"),"扶桑本線":("FS","fs"),"浜見線":("HM","hm"),
 "森浜線":("MH","mh"),"赤倉本線":("AH","ah"),"赤倉港線":("AK","ak"),
 "新拠点線":("SY","sy"),"拠点本線":("KH","kh"),"都心環状線":("TL","tl"),
 "吹雪環状線":("FL","fl"),"赤津線":("KT","kt"),
 # 2026-12-17悠征決定: 今宮線IM・今宮本線MM・笹山線SS・大川線OK・
 # 横倉空港〜第一拠点の横倉空港線区間YK
 "今宮線":("IM","im"),"今宮本線":("MM","mm"),"笹山線":("SS","ss"),
 "大川線":("OK","ok"),"横倉空港線（横倉）":("YK","yk")}
COMBINED_CODE_LINES = {"水上線・西田線","小岩線・小阪線","河津高速線・拠点高速線"}
# 中倉線データセットの分割（2026-12-17悠征決定）:
# 有坂〜吉野＝中央線、吉野〜新熱川＝中倉線。吉野は両方の境界駅。
# コード割り当て: 中央線は旧コードICを復活（IC-01〜IC-67）、
# 中倉線は吉野をNK-01として付番し直す（NK-01〜NK-35、2026-12-17悠征決定）。
# 吉野はIC-67とNK-01の両方を持つ。
_nakakura_names = list(km["中倉線"])
CHUO_STATIONS = _nakakura_names[_nakakura_names.index("有坂"):_nakakura_names.index("吉野")+1]
NAKAKURA_STATIONS = _nakakura_names[_nakakura_names.index("吉野"):_nakakura_names.index("新熱川")+1]
def chuo_nakakura_labels(name):
    """中倉線データセットの駅が属する正式名（中央線／中倉線、吉野は両方）"""
    labels = []
    if name in CHUO_STATIONS:
        labels.append("中央線")
    if name in NAKAKURA_STATIONS:
        labels.append("中倉線")
    return labels
AIRPORT_BRANCH = ["松川橋","新田","五ヶ岡","酒川","千住水戸","南水戸","桜台","新桜台","築佐","横坂",
 "国分新田","梅の木台","南小林","檜持","薬膳","臨空ウィングパーク","横倉空港"]

# 黒崎系統の正式区分（2026-12-17悠征訂正）:
# 新赤倉〜有坂＝横倉電鉄赤倉都市線、有坂〜東秋津＝黒崎小岩ライン、東秋津〜今宮＝今宮線、
# 松川橋〜横倉空港＝横倉スカイアクセス線（IS）、新松原〜平城山＝松代線、平城山〜笹沢＝笹山線。
# 横倉空港〜第一拠点は横倉空港線（YK、2026-12-17悠征決定）。
SEGMENT_SLUGS = {"赤倉都市線":"akakura-toshisen", "今宮線":"imamiya-sen", "笹山線":"sasayama",
 "横倉スカイアクセス線":"yokokurakuko"}  # 公式サイトは横倉電鉄（赤倉都市線）も対応（2026-12-17悠征訂正）
# 黒崎系統データセット（km.json、125駅）の駅順から正式区分ごとの駅集合を作る。
# 駅順: 新赤倉〜有坂(赤倉都市線)〜松川橋〜本小岩〜新松原〜東秋津〜今宮(今宮線)、
# その後に空港支線(新田〜横倉空港)、松代線(柴崎学園前〜平城山)・笹山線(平城山〜笹沢)
_kurosaki_names = list(km["黒崎小岩ライン"])
def _range(first, last):
    return set(_kurosaki_names[_kurosaki_names.index(first):_kurosaki_names.index(last)+1])
SEGMENTS = {
 "赤倉都市線": _range("新赤倉","有坂"),
 "今宮線": _range("東秋津","今宮"),
 "横倉スカイアクセス線": _range("新田","横倉空港") | {"松川橋"},
 "松代線": _range("柴崎学園前","平城山") | {"新松原"},
 "笹山線": _range("平城山","笹沢"),
}
SEGMENTS["黒崎小岩ライン"] = (set(_kurosaki_names)
    - SEGMENTS["赤倉都市線"] - SEGMENTS["今宮線"]
    - (SEGMENTS["横倉スカイアクセス線"] - {"松川橋"})
    - (SEGMENTS["松代線"] - {"新松原"}) - SEGMENTS["笹山線"]
    | {"有坂","東秋津"})
AKAKURA_TOSHISEN_STATIONS = SEGMENTS["赤倉都市線"]
SEGMENT_ORDER = ["黒崎小岩ライン","赤倉都市線","今宮線","横倉スカイアクセス線","松代線","笹山線"]
def segment_names_for(name):
    """その駅が属する正式区分（境界駅は複数）。乗換表示・駅ページの路線名に使う"""
    return [s for s in SEGMENT_ORDER if name in SEGMENTS[s]] or ["黒崎小岩ライン"]
def segment_link(label):
    if label == "黒崎小岩ライン":
        return '<a href="../line/kurosakikoiwa.html" class="station-line-name line-ik">黒崎小岩ライン</a>'
    if label == "赤倉都市線":
        return '<a href="../line/akakura-toshisen.html" class="station-line-name line-default">赤倉都市線</a>'
    if label == "横倉スカイアクセス線":
        return '<a href="../line/yokokurakuko.html" class="station-line-name line-is">横倉スカイアクセス線</a>'
    if label == "今宮線":
        return '<a href="../line/imamiya-sen.html" class="station-line-name line-im">今宮線</a>'
    if label == "笹山線":
        return '<a href="../line/sasayama.html" class="station-line-name line-ss">笹山線</a>'
    if label == "松代線":
        return '<a href="../line/matsushiro.html" class="station-line-name line-ms">松代線</a>'
    return f'<a href="../line/{SEGMENT_SLUGS[label]}.html" class="station-line-name line-default">{esc(label)}</a>'

# データセット名そのままでは長い路線の表示名（正式路線名に整形、2026-12-17）
DISPLAY_NAMES = {
 "横倉空港線・河合本線・横倉スカイアクセス線":"横倉スカイアクセス線",
 "横倉空港線（横倉）":"横倉空港線",
 "磯電線・技輪ドーム線・拠点小岩ライン":"拠点小岩ライン",
}
def display_name(line):
    return DISPLAY_NAMES.get(line, line)

# 拠点小岩ラインKY（2026-12-17悠征決定で正式化）:
# 既存下書きの番号（有坂KY-07・松川橋KY-09・本小岩KY-12）を保つと、
# 河合KY-01〜本小岩KY-12の12駅（第一拠点から葉山・月奈・河合へ直行する区間）に一致する。
# 所川〜鎌中区間は磯電線・技輪ドーム線側としてKY付番しない。
KY_STATIONS = ["河合","月奈","葉山","第一拠点","適が丘","砂界","有坂","山中",
               "松川橋","新白根","朝日ヶ丘","本小岩"]

STATION_SLUGS = {  # 既存13 + 主要9 + 空港新駅6
 "有坂":"arisaka","築佐":"chikusa","東小林":"higashikobayashi","五ヶ岡":"itsugaoka",
 "松川橋":"matsukawabashi","南水戸":"minamimizube","新田":"nitta","酒川":"sakawa",
 "桜台":"sakuradai","千住水戸":"senjyumizube","新桜台":"shinsakuradai","横倉空港":"yokokurakuko",
 "横坂":"yokosaka","新赤倉":"shinakakura","本小岩":"honkoiwa","東秋津":"higashiakitsu",
 "今宮":"imamiya","吉野":"yoshino","田原市":"taharashi","水谷":"mizutani","新熱川":"shinatagawa",
 "第一拠点":"daiichikyoten","国分新田":"kunibunshinden","梅の木台":"umenokidai",
 "南小林":"minamikobayashi","檜持":"hiwamochi","薬膳":"yakuzen","臨空ウィングパーク":"rinku-wingpark",
}

# 駅ページ一括追加（2026-12-18悠征指示「楽なとこから」）:
# platforms.jsonに番線データがある駅（黒崎系統・吉田線・中倉線・大川線）のうち
# 既存28駅を除く199駅。スラッグ・読みは機械推測（仮置き）で、確定したらここを直す。
AUTO_STATION_SLUGS = {
 "赤倉パーク": "akakurapaku",
 "赤井山": "akaiyama",
 "畑が丘": "hatakegaoka",
 "西赤倉": "nishiakakura",
 "赤倉市": "akakurashi",
 "大赤村西": "oakamuranishi",
 "大赤村": "oakamura",
 "砂漠山": "sabakuyama",
 "砂漠中央": "sabakuchuo",
 "公園前": "koenmae",
 "観光都市": "kankotoshi",
 "寺": "tera",
 "城下町": "jokamachi",
 "商店街": "shotengai",
 "適が丘": "tekigaoka",
 "平原境": "heigensakai",
 "砂漠平": "sabakutaira",
 "砂界": "sunakai",
 "新小林": "shinkobayashi",
 "国分": "kokubu",
 "山中": "yamanaka",
 "大畑公園": "okobakoen",
 "蓮ヶ池": "hasugaike",
 "美咲ヶ丘": "misakigaoka",
 "新沼川": "shinnumakawa",
 "梅ヶ谷": "umegaya",
 "沼川": "numakawa",
 "中澤": "nakazawa",
 "今急平田": "imakyuhirata",
 "西木戸": "nishikido",
 "中央学園前": "chuogakuenmae",
 "大西": "onishi",
 "北島町": "kitajimacho",
 "白根": "shirane",
 "新白根": "shinshirane",
 "上山田": "kamiyamada",
 "下山田": "shimoyamada",
 "朝日ヶ丘": "asahigaoka",
 "本田ヶ谷": "hondagaya",
 "上崎": "kamizaki",
 "細見": "hosomi",
 "東小岩": "higashikoiwa",
 "西小岩": "nishikoiwa",
 "市ヶ原": "ichigahara",
 "砂川資料館前": "sunagawashiryokanmae",
 "砂原": "sunabara",
 "今急山口": "imakyuyamaguchi",
 "東大和": "higashiyamato",
 "白糸": "shiraito",
 "新小室": "shinkomuro",
 "黒本": "kuromoto",
 "あゆみ野": "ayumino",
 "鶴原": "tsuruhara",
 "黒平": "kurotai",
 "村和": "murawa",
 "柴崎中央": "shibasakichuo",
 "東柴崎": "higashishibasaki",
 "新松原": "shinmatsubara",
 "南台": "minamidai",
 "ゆめが丘": "yumegaoka",
 "村神": "murakami",
 "平方": "heiho",
 "今急八柱": "imakyuyahashira",
 "今急五香": "imakyugoko",
 "今急元山": "imakyumotoyama",
 "赤井大学前": "akaidaigakumae",
 "白山": "hakusan",
 "新竹橋": "shinchikuhashi",
 "上田": "ueda",
 "小台": "odai",
 "栄町": "sakaemachi",
 "大杉": "osugi",
 "伊豆美": "izumi",
 "清瀬": "kiyose",
 "東清瀬": "toshinse",
 "今急中島": "imakyunakajima",
 "新正丸": "shinshomaru",
 "山川": "yamakawa",
 "船町": "funamachi",
 "今急北川": "imakyukitagawa",
 "池山": "ikeyama",
 "和泉": "waizumi",
 "柴崎学園前": "shibasakigakuenmae",
 "松代": "matsushiro",
 "有田": "arita",
 "高田": "takada",
 "梅本": "umemoto",
 "松草": "matsukusa",
 "両石": "ryoishi",
 "八田": "hatta",
 "平城山": "narayama",
 "高白野": "takashirono",
 "北小岩": "kitakoiwa",
 "筒枝": "tsutsueda",
 "藪境": "yabusakai",
 "笹谷ダム": "sasayadamu",
 "奥陽湖": "okuyomizumi",
 "坂倉台瑞穂峠": "sakakuradaimizuhotoge",
 "南北倉": "nanbokukura",
 "瑞矢通": "zuiyatori",
 "笹沢": "sasazawa",
 "北吉野": "kitayoshino",
 "西平田": "nishihirata",
 "黒浜台": "kurohamadai",
 "石川": "ishikawa",
 "新田辺": "shintanabe",
 "牧田": "makita",
 "西吉下": "seikichishita",
 "永野": "nagano",
 "東田原": "higashidahara",
 "平田": "hirata",
 "外山市": "toyamashi",
 "志摩村": "shimamura",
 "水無川": "minagawa",
 "篠白": "shinoshiro",
 "個佐塚": "kosazuka",
 "岐蔵寺": "shikuratera",
 "大崎": "osaki",
 "鈴賀": "suzuga",
 "城村": "shiromura",
 "西田町": "nishidamachi",
 "原川": "harakawa",
 "西中田": "nishinakata",
 "中田市": "nakadashi",
 "中谷": "nakatani",
 "富士街": "fujimachi",
 "松根": "shokon",
 "吉川くつろぎの郷": "yoshikawakutsuroginosato",
 "今急坂戸": "imakyusakako",
 "畔川": "azekawa",
 "道見台": "michimidai",
 "西大泉": "nishioizumi",
 "山谷": "yamatani",
 "和内": "wanai",
 "南池谷": "minamiketani",
 "大袋": "obukuro",
 "小橋": "kobashi",
 "三輪山": "miwayama",
 "真橋": "makotohashi",
 "白州": "shirasu",
 "白宮市": "shiromiyashi",
 "丸川": "marukawa",
 "湊屋": "minatoya",
 "大口公園": "oguchikoen",
 "東一宮": "toichimiya",
 "今急黒磯": "imakyukuroiso",
 "水森": "mizumori",
 "土川": "tsuchikawa",
 "今急小杉": "imakyukosugi",
 "布林": "nunohayashi",
 "石崎": "ishizaki",
 "上岡": "kamioka",
 "杵築": "kitsuki",
 "山岳寺": "sangakutera",
 "谷津ヶ丘": "yatsukeoka",
 "今急吉田": "imakyuyoshida",
 "西吉田": "seikichita",
 "西岡境": "nishiokasakai",
 "中山滝": "nakayamataki",
 "霧谷": "kiritani",
 "南霧谷": "minamikiritani",
 "古谷": "furuya",
 "新古谷": "shinkotani",
 "十六夜": "izayoi",
 "博雨": "hiroshiame",
 "須賀橋": "sugahashi",
 "南須賀": "minamisuga",
 "北飛鳥": "kitasuka",
 "明日香高校前": "asukakokomae",
 "郡原": "gunhara",
 "新郡原": "shingunhara",
 "井川仙石": "ikawasengoku",
 "井川公園前": "ikawakoenmae",
 "木籠": "kikago",
 "雫石": "shizukuishi",
 "井川富崎": "ikawatomisaki",
 "畑川": "hatakekawa",
 "井川瀬川": "ikawasegawa",
 "井川倉山": "ikawakurayama",
 "新鶴巻": "nitsurukan",
 "井川鶴巻": "ikawatsurumaki",
 "瀬潮谷": "seshiotani",
 "花園": "hanazono",
 "大川": "okawa",
 "龍ケ崎": "ryukesaki",
 "北赤羽": "kitakabane",
 "赤羽根": "akabane",
 "飯山赤羽根": "iyamakabane",
 "北新城": "kitashinshiro",
 "飯山新城": "iyamashinjo",
 "飯山有原": "iyamarihara",
 "土気台": "tsuchikedai",
 "南橋": "nankyo",
 "門星": "monhoshi",
 "赤川": "akagawa",
 "今急新田": "imakyunitta",
 "南赤堀": "minamiakahori",
 "新町": "shinmachi",
 "北上田": "kitakamita",
}
AUTO_READINGS = {
 "赤倉パーク": "あかくらぱーく / Akakurapaku",
 "赤井山": "あかいやま / Akaiyama",
 "畑が丘": "はたけがおか / Hatakegaoka",
 "西赤倉": "にしあかくら / Nishiakakura",
 "赤倉市": "あかくらし / Akakurashi",
 "大赤村西": "おおあかむらにし / Oakamuranishi",
 "大赤村": "おおあかむら / Oakamura",
 "砂漠山": "さばくやま / Sabakuyama",
 "砂漠中央": "さばくちゅうおう / Sabakuchuo",
 "公園前": "こうえんまえ / Koenmae",
 "観光都市": "かんこうとし / Kankotoshi",
 "寺": "てら / Tera",
 "城下町": "じょうかまち / Jokamachi",
 "商店街": "しょうてんがい / Shotengai",
 "適が丘": "てきがおか / Tekigaoka",
 "平原境": "へいげんさかい / Heigensakai",
 "砂漠平": "さばくたいら / Sabakutaira",
 "砂界": "すなかい / Sunakai",
 "新小林": "しんこばやし / Shinkobayashi",
 "国分": "こくぶ / Kokubu",
 "山中": "やまなか / Yamanaka",
 "大畑公園": "おこばこうえん / Okobakoen",
 "蓮ヶ池": "はすがいけ / Hasugaike",
 "美咲ヶ丘": "みさきがおか / Misakigaoka",
 "新沼川": "しんぬまかわ / Shinnumakawa",
 "梅ヶ谷": "うめがや / Umegaya",
 "沼川": "ぬまかわ / Numakawa",
 "中澤": "なかざわ / Nakazawa",
 "今急平田": "いまきゅうひらた / Imakyuhirata",
 "西木戸": "にしきど / Nishikido",
 "中央学園前": "ちゅうおうがくえんまえ / Chuogakuenmae",
 "大西": "おおにし / Onishi",
 "北島町": "きたじまちょう / Kitajimacho",
 "白根": "しらね / Shirane",
 "新白根": "しんしらね / Shinshirane",
 "上山田": "かみやまだ / Kamiyamada",
 "下山田": "しもやまだ / Shimoyamada",
 "朝日ヶ丘": "あさひがおか / Asahigaoka",
 "本田ヶ谷": "ほんだがや / Hondagaya",
 "上崎": "かみざき / Kamizaki",
 "細見": "ほそみ / Hosomi",
 "東小岩": "ひがしこいわ / Higashikoiwa",
 "西小岩": "にしこいわ / Nishikoiwa",
 "市ヶ原": "いちがはら / Ichigahara",
 "砂川資料館前": "すながわしりょうかんまえ / Sunagawashiryokanmae",
 "砂原": "すなばら / Sunabara",
 "今急山口": "いまきゅうやまぐち / Imakyuyamaguchi",
 "東大和": "ひがしやまと / Higashiyamato",
 "白糸": "しらいと / Shiraito",
 "新小室": "しんこむろ / Shinkomuro",
 "黒本": "くろもと / Kuromoto",
 "あゆみ野": "あゆみの / Ayumino",
 "鶴原": "つるはら / Tsuruhara",
 "黒平": "くろたい / Kurotai",
 "村和": "むらわ / Murawa",
 "柴崎中央": "しばさきちゅうおう / Shibasakichuo",
 "東柴崎": "ひがししばさき / Higashishibasaki",
 "新松原": "しんまつばら / Shinmatsubara",
 "南台": "みなみだい / Minamidai",
 "ゆめが丘": "ゆめがおか / Yumegaoka",
 "村神": "むらかみ / Murakami",
 "平方": "へいほう / Heiho",
 "今急八柱": "いまきゅうやはしら / Imakyuyahashira",
 "今急五香": "いまきゅうごこう / Imakyugoko",
 "今急元山": "いまきゅうもとやま / Imakyumotoyama",
 "赤井大学前": "あかいだいがくまえ / Akaidaigakumae",
 "白山": "はくさん / Hakusan",
 "新竹橋": "しんちくはし / Shinchikuhashi",
 "上田": "うえだ / Ueda",
 "小台": "おだい / Odai",
 "栄町": "さかえまち / Sakaemachi",
 "大杉": "おおすぎ / Osugi",
 "伊豆美": "いずみ / Izumi",
 "清瀬": "きよせ / Kiyose",
 "東清瀬": "とうしんせ / Toshinse",
 "今急中島": "いまきゅうなかじま / Imakyunakajima",
 "新正丸": "しんしょうまる / Shinshomaru",
 "山川": "やまかわ / Yamakawa",
 "船町": "ふなまち / Funamachi",
 "今急北川": "いまきゅうきたがわ / Imakyukitagawa",
 "池山": "いけやま / Ikeyama",
 "和泉": "いずみ / Izumi2",
 "柴崎学園前": "しばさきがくえんまえ / Shibasakigakuenmae",
 "松代": "まつしろ / Matsushiro",
 "有田": "ありた / Arita",
 "高田": "たかだ / Takada",
 "梅本": "うめもと / Umemoto",
 "松草": "まつくさ / Matsukusa",
 "両石": "りょういし / Ryoishi",
 "八田": "はった / Hatta",
 "平城山": "ならやま / Narayama",
 "高白野": "たかしろの / Takashirono",
 "北小岩": "きたこいわ / Kitakoiwa",
 "筒枝": "つつえだ / Tsutsueda",
 "藪境": "やぶさかい / Yabusakai",
 "笹谷ダム": "ささやだむ / Sasayadamu",
 "奥陽湖": "おくようみずうみ / Okuyomizumi",
 "坂倉台瑞穂峠": "さかくらだいみずほとうげ / Sakakuradaimizuhotoge",
 "南北倉": "なんぼくくら / Nanbokukura",
 "瑞矢通": "ずいやとおり / Zuiyatori",
 "笹沢": "ささざわ / Sasazawa",
 "北吉野": "きたよしの / Kitayoshino",
 "西平田": "にしひらた / Nishihirata",
 "黒浜台": "くろはまだい / Kurohamadai",
 "石川": "いしかわ / Ishikawa",
 "新田辺": "しんたなべ / Shintanabe",
 "牧田": "まきた / Makita",
 "西吉下": "せいきちした / Seikichishita",
 "永野": "ながの / Nagano",
 "東田原": "ひがしだはら / Higashidahara",
 "平田": "ひらた / Hirata",
 "外山市": "とやまし / Toyamashi",
 "志摩村": "しまむら / Shimamura",
 "水無川": "みながわ / Minagawa",
 "篠白": "しのしろ / Shinoshiro",
 "個佐塚": "こさづか / Kosazuka",
 "岐蔵寺": "しくらてら / Shikuratera",
 "大崎": "おおさき / Osaki",
 "鈴賀": "すずが / Suzuga",
 "城村": "しろむら / Shiromura",
 "西田町": "にしだまち / Nishidamachi",
 "原川": "はらかわ / Harakawa",
 "西中田": "にしなかた / Nishinakata",
 "中田市": "なかだし / Nakadashi",
 "中谷": "なかたに / Nakatani",
 "富士街": "ふじまち / Fujimachi",
 "松根": "しょうこん / Shokon",
 "吉川くつろぎの郷": "よしかわくつろぎのさと / Yoshikawakutsuroginosato",
 "今急坂戸": "いまきゅうさかこ / Imakyusakako",
 "畔川": "あぜかわ / Azekawa",
 "道見台": "みちみだい / Michimidai",
 "西大泉": "にしおおいずみ / Nishioizumi",
 "山谷": "やまたに / Yamatani",
 "和内": "わない / Wanai",
 "南池谷": "みなみいけたに / Minamiketani",
 "大袋": "おおぶくろ / Obukuro",
 "小橋": "こばし / Kobashi",
 "三輪山": "みわやま / Miwayama",
 "真橋": "まことはし / Makotohashi",
 "白州": "しらす / Shirasu",
 "白宮市": "しろみやし / Shiromiyashi",
 "丸川": "まるかわ / Marukawa",
 "湊屋": "みなとや / Minatoya",
 "大口公園": "おおぐちこうえん / Oguchikoen",
 "東一宮": "とういちみや / Toichimiya",
 "今急黒磯": "いまきゅうくろいそ / Imakyukuroiso",
 "水森": "みずもり / Mizumori",
 "土川": "つちかわ / Tsuchikawa",
 "今急小杉": "いまきゅうこすぎ / Imakyukosugi",
 "布林": "ぬのはやし / Nunohayashi",
 "石崎": "いしざき / Ishizaki",
 "上岡": "かみおか / Kamioka",
 "杵築": "きつき / Kitsuki",
 "山岳寺": "さんがくてら / Sangakutera",
 "谷津ヶ丘": "やつけおか / Yatsukeoka",
 "今急吉田": "いまきゅうよしだ / Imakyuyoshida",
 "西吉田": "せいきちた / Seikichita",
 "西岡境": "にしおかさかい / Nishiokasakai",
 "中山滝": "なかやまたき / Nakayamataki",
 "霧谷": "きりたに / Kiritani",
 "南霧谷": "みなみきりたに / Minamikiritani",
 "古谷": "ふるや / Furuya",
 "新古谷": "しんこたに / Shinkotani",
 "十六夜": "いざよい / Izayoi",
 "博雨": "ひろしあめ / Hiroshiame",
 "須賀橋": "すがはし / Sugahashi",
 "南須賀": "みなみすが / Minamisuga",
 "北飛鳥": "きたあすか / Kitasuka",
 "明日香高校前": "あすかこうこうまえ / Asukakokomae",
 "郡原": "ぐんはら / Gunhara",
 "新郡原": "しんぐんはら / Shingunhara",
 "井川仙石": "いかわせんごく / Ikawasengoku",
 "井川公園前": "いかわこうえんまえ / Ikawakoenmae",
 "木籠": "きかご / Kikago",
 "雫石": "しずくいし / Shizukuishi",
 "井川富崎": "いかわとみさき / Ikawatomisaki",
 "畑川": "はたけかわ / Hatakekawa",
 "井川瀬川": "いかわせがわ / Ikawasegawa",
 "井川倉山": "いかわくらやま / Ikawakurayama",
 "新鶴巻": "にいつるかん / Nitsurukan",
 "井川鶴巻": "いかわつるまき / Ikawatsurumaki",
 "瀬潮谷": "せしおたに / Seshiotani",
 "花園": "はなぞの / Hanazono",
 "大川": "おおかわ / Okawa",
 "龍ケ崎": "りゅうけさき / Ryukesaki",
 "北赤羽": "きたあかばね / Kitakabane",
 "赤羽根": "あかばね / Akabane",
 "飯山赤羽根": "いいやまあかばね / Iyamakabane",
 "北新城": "きたしんしろ / Kitashinshiro",
 "飯山新城": "いいやましんじょう / Iyamashinjo",
 "飯山有原": "いいやまありはら / Iyamarihara",
 "土気台": "つちけだい / Tsuchikedai",
 "南橋": "なんきょう / Nankyo",
 "門星": "もんほし / Monhoshi",
 "赤川": "あかがわ / Akagawa",
 "今急新田": "いまきゅうにった / Imakyunitta",
 "南赤堀": "みなみあかほり / Minamiakahori",
 "新町": "しんまち / Shinmachi",
 "北上田": "きたかみた / Kitakamita",
}
# 読み確定分（2026-12-18悠征提示）。機械推測のAUTO_READINGSを上書きする。
# 瑞谷通はデータ上の駅名「瑞矢通」に適用（駅名自体の変更は未確認）。
CONFIRMED_READINGS = {
 "今急坂戸": "いまきゅうさかど / Imakyu-sakado",
 "真橋": "しんばし / Shinbashi",
 "道見台": "どうけんだい / Dokendai",
 "中田市": "なかたいち / Nakataichi",
 "西田町": "にしだちょう / Nishi-dacho",
 "松根": "まつね / Matsune",
 "東一宮": "ひがしいちみや / Higashi-ichinomiya",
 "和内": "わうち / Wauchi",
 "東清瀬": "ひがしきよせ / Higashi-kiyose",
 "和泉": "かずみ / Kazumi",
 "東田原": "ひがしたはら / Higashi-tahara",
 "西吉下": "にしよしした / Nishi-yoshishita",
 "岐蔵寺": "きぞうじ / Kizoji",
 "畑川": "はたかわ / Hatakawa",
 "博雨": "はくさめ / Hakusame",
 "北上田": "きたうえだ / Kita-ueda",
 "北新城": "きたしんじょう / Kita-shinjo",
 "門星": "もんぼし / Monboshi",
 "南橋": "みなみばし / Minami-bashi",
 "新鶴巻": "しんつるまき / Shin-tsurumaki",
 "龍ケ崎": "りゅうがさき / Ryugasaki",
 "山岳寺": "さんがくじ / Sangakuji",
 "新古谷": "しんふるや / Shin-furuya",
 "土気台": "とけだい / Tokedai",
 "谷津ヶ丘": "やつがおか / Yatsugaoka",
 "砂界": "さかい / Sakai",
 "西吉田": "にしきった / Nishi-kitta",
 "南北倉": "みなみきたくら / Minami-kitakura",
 "奥陽湖": "おくようこ / Okuyoko",
 "笹谷ダム": "ささたにだむ / Sasatanidamu",
 "高白野": "たかしらの / Takashirano",
 "瑞矢通": "みずやどおり / Mizuyadori",
 "平方": "ひらかた / Hirakata",
 "今急八柱": "いまきゅうやばしら / Imakyu-yabashira",
 "新竹橋": "しんたけはし / Shin-takehashi",
}
AUTO_READINGS.update(CONFIRMED_READINGS)
# ハイフン化で誤分割になるローマ字の補正（読みの母音が落ちていた分）
AUTO_READINGS.update({
 "北飛鳥": "きたあすか / Kita-asuka",
 "北赤羽": "きたあかばね / Kita-akabane",
 "南池谷": "みなみいけたに / Minami-iketani",
})

# ローマ字ハイフンルール（2026-12-18悠征指示）:
# 今急〇〇は Imakyu-〇〇、南〇〇・北〇〇など2つに分かれる駅名は間にハイフン。
# 既存手書きページの表記（Minami-mizube等）に合わせ、ハイフン後は小文字。
ROMAJI_PREFIXES = [("今急", "Imakyu"), ("南", "Minami"), ("北", "Kita"),
                   ("東", "Higashi"), ("西", "Nishi"), ("新", "Shin")]
def hyphenate_reading(name, reading):
    if " / " not in reading:
        return reading
    kana_part, romaji = reading.split(" / ", 1)
    if "-" not in romaji:
        for kanji, prefix in ROMAJI_PREFIXES:
            if name.startswith(kanji) and len(name) > len(kanji) \
                    and romaji.startswith(prefix) and len(romaji) > len(prefix):
                romaji = prefix + "-" + romaji[len(prefix):].lower()
                break
    return kana_part + " / " + romaji

for _name in list(AUTO_READINGS):
    AUTO_READINGS[_name] = hyphenate_reading(_name, AUTO_READINGS[_name])

STATION_SLUGS.update(AUTO_STATION_SLUGS)

# のりば案内をplatforms.jsonから生成する駅（新規15駅）。既存13駅は手書き保持
GENERATED_PLATFORM_STATIONS = {"本小岩","東秋津","今宮","新赤倉","第一拠点","吉野","田原市",
    "水谷","新熱川","国分新田","梅の木台","南小林","檜持","薬膳","臨空ウィングパーク"}

TYPE_LABEL = {"各停":"各停","普通":"普通","準急":"準急","急行":"急行","快急":"快速急行",
 "空快":"空港快速","通快":"通勤快速","特快":"特別快速","快速":"快速","特急":"特急",
 "寝特":"寝台特急","ライ":"ライナー","ライナー":"ライナー","臨特急":"臨時特急",
 "臨寝特":"臨時寝台特急","臨時":"臨時","ホ快速":"ホーム快速","ホリ快":"ホリデー快速",
 "休快速":"休日快速","フェリー":"フェリー"}
TYPE_CLASS = {"各停":"local","普通":"local","準急":"semi-express","急行":"express",
 "快急":"airport-rapid","空快":"airport-rapid","通快":"commuter-rapid","特快":"special-rapid",
 "快速":"rapid","特急":"limited-express","寝特":"sleeper","ライ":"liner","ライナー":"liner",
 "臨特急":"limited-express","臨寝特":"sleeper","臨時":"local","ホ快速":"rapid",
 "ホリ快":"rapid","休快速":"rapid","フェリー":"local"}
TYPE_ORDER = ["各停","普通","準急","急行","快速","快急","空快","通快","特快","ホ快速","ホリ快",
 "休快速","特急","臨特急","ライ","ライナー","寝特","臨寝特","臨時","フェリー"]
EXCLUDE_TYPES = {"回送","試運転","試","貨物"}

def type_label(t): return TYPE_LABEL.get(t, t)
def type_class(t): return TYPE_CLASS.get(t, "limited-express")
def esc(s): return html.escape(str(s), quote=True)

# ---- 既存ページから駅番号・かな・説明・固有ブロックを抽出 ----
numbers = {}   # (line, station) -> "IK-21"
kana = {}
descriptions = {}
EXISTING_LINE_FILE = {"黒崎小岩ライン":"kurosakikoiwa","中倉線":"nakakura","松代線":"matsushiro",
                      "大野線":"ono","横倉スカイアクセス線":"yokokurakuko","拠点小岩ライン":"kyotenkoiwa"}
for line, slug in EXISTING_LINE_FILE.items():
    h = open(os.path.join(SITE,"line",slug+".html"),encoding="utf-8").read()
    m = re.search(r'line-header[^>]*>.*?<p>(.*?)</p>', h, re.S)
    if m: descriptions[line] = re.sub(r'<[^>]+>','',m.group(1)).strip()
    for num, name, kn in re.findall(
        r'station-number number-[a-z]+">([A-Z]+-\d+)</span>.*?station-kanji">([^<]+)</span>(?:\s*<span class="station-kana">([^<]*)</span>)?',
        h, re.S):
        numbers[(line,name)] = num
        if kn: kana.setdefault(name, kn)
    for name, kn in re.findall(r'station-kanji">([^<]+)</span>\s*<span class="station-kana">([^<]*)</span>', h):
        kana.setdefault(name, kn)
# 確定読みは既存ページ抽出分より優先（路線ページ・隣駅ナビのかなに反映）
for _name, _reading in CONFIRMED_READINGS.items():
    kana[_name] = _reading.split(" / ")[0]

station_blocks = {}   # station -> [info-block html]
station_reading = {}
for name, slug in STATION_SLUGS.items():
    p = os.path.join(SITE,"station",slug+"-sta.html")
    if not os.path.exists(p): continue
    h = open(p,encoding="utf-8").read()
    m = re.search(r'station-reading">([^<]+)</p>', h)
    if m: station_reading[name] = m.group(1).strip()
    blocks = re.findall(r'<section class="station-info-block">.*?</section>', h, re.S)
    # 発車標は2026-12-17に廃止（重さ・用途のため）。既存ページに残っていても引き継がない
    # 隣の駅ナビ・パンくずは毎回生成するので引き継がない（重複防止）
    blocks = [b for b in blocks if "dep-board" not in b and "発車標" not in b
              and "station-neighbor-nav" not in b and "breadcrumb" not in b
              and "generated-block" not in b]  # 生成分（設備・周辺）は辞書から毎回再生成
    # 新規15駅ののりば案内は生成分なので引き継がない（platforms.jsonから毎回生成。
    # 既存13駅の手書き案内はそのまま保持する）
    if name in GENERATED_PLATFORM_STATIONS or name in AUTO_STATION_SLUGS:
        blocks = [b for b in blocks if "のりば案内" not in b]
    # 設備表のクラス食い違い・括弧の全角/半角混在を正規化（2026-12-17）
    blocks = [b.replace('（仮）', '').replace('（上下線とも）', '')
                .replace('class="available">×', 'class="unavailable">×')
                .replace('class="unavailable">改札内', 'class="available">改札内')
                .replace('(緩行線)', '（緩行線）').replace('(急行線)', '（急行線）')
              for b in blocks]
    station_blocks[name] = blocks
    # hero の駅番号 (line不明のため駅名のみ記録、表示は numbers 優先)
    for code, num in re.findall(r'station-code-line">([A-Z]+)</span>\s*<span class="station-code-number">(\d+)</span>', h):
        station_blocks.setdefault(name+"_codes", []).append(f"{code}-{num}")

# ---- 駅ナンバリング付番（2026-12-17悠征指示） ----
# コードが決まっている路線は起点（km.jsonの駅順の先頭）から01で付番する。
# 既存付番（IK-21〜65／NK／MS／IS／IO／KY）は変更しない。
# 未確認コード（朝日線小出線・新沢線・多田本線・山北線・臨海線・河田線・
# 磯電線技輪ドーム線の区間分け等）は勝手に決めず空欄のまま。
# 2026-12-17悠征決定で今宮線IM・今宮本線MM・笹山線SS・大川線OK・
# 横倉空港線（横倉空港〜第一拠点）YK・拠点小岩ラインKYが確定。
def _assign(key, code, stations, start=1):
    for i, st in enumerate(stations):
        numbers[(key, st)] = f"{code}-{start+i:02d}"

# 単一コードのデータセット路線（起点から01）
for _line in ["中央高速線","今宮高速線","吉田線","吉野線","青山線","秋川本線",
              "北倉線","和阪線","扶桑本線","浜見線","森浜線","赤倉本線","赤倉港線",
              "新拠点線","拠点本線","都心環状線","吹雪環状線","赤津線",
              "今宮本線","大川線"]:
    _assign(_line, LINE_CODES[_line][0], list(km[_line]))
# 浜田本線は鎌中〜亀坂が正式区間。和阪・赤倉・新赤倉は和阪線の番号を表示する
_hamada = list(km["浜田本線"])
_assign("浜田本線", "HH", _hamada[:_hamada.index("鎌中")+1])
for _st in _hamada[_hamada.index("鎌中")+1:]:
    numbers[("浜田本線", _st)] = numbers[("和阪線", _st)]
# 水上線・西田線: 新金川〜東出＝水上線MZ、東出〜新川山＝西田線IN（東出はMZ表示、IN-01は境界駅の番号として保持）
_mizukami = list(km["水上線・西田線"])
_assign("水上線・西田線", "MZ", _mizukami[:_mizukami.index("東出")+1])
_assign("水上線・西田線", "IN", _mizukami[_mizukami.index("東出")+1:], start=2)
numbers[("西田線", "東出")] = "IN-01"
# 小岩線・小阪線: 小岩線KW＝第一拠点〜鎌中、小阪線KS＝横電小岩〜和阪の枝
# （横電小岩はKW表示、KS-01は境界駅の番号として保持）
_koiwa = list(km["小岩線・小阪線"])
_assign("小岩線・小阪線", "KW", _koiwa[:_koiwa.index("鎌中")+1])
_assign("小岩線・小阪線", "KS",
        ["小岩競馬場前","浅川","見上","横倉動物園前","階上","焼津川",
         "拠点遊園地","横倉電鉄博物館","和阪"], start=2)
numbers[("小阪線", "横電小岩")] = "KS-01"
# 河津高速線・拠点高速線: 拠点高速線KK＝東京〜第一拠点〜鎌中、
# 河津高速線WK＝河合〜横倉空港〜東秋津（2026-11-19正式区間）
_assign("河津高速線・拠点高速線", "KK",
        ["東京","品川","羽田空港","新赤倉","赤倉市","第一拠点","三澤","鎌中"])
_assign("河津高速線・拠点高速線", "WK",
        ["河合","横倉","横倉空港","山下","大井山","秋津","東秋津"])
# 赤倉都市線AT: 新赤倉から01
_assign("赤倉都市線", "AT",
        _kurosaki_names[_kurosaki_names.index("新赤倉"):_kurosaki_names.index("有坂")+1])
# 黒崎小岩ラインIK: 新松原IK-65の続き（南台IK-66〜東秋津IK-79）。
# IK-53の欠番は既存のまま触らない（新小林IK-23は2026-12-18に復旧）
_assign("黒崎小岩ライン", "IK",
        _kurosaki_names[_kurosaki_names.index("南台"):_kurosaki_names.index("東秋津")+1],
        start=66)
# 東小林IK-22・新小林IK-23（2026-12-18悠征指摘「東小林のナンバリングが消えてる」。
# 実際は隣の新小林がIK-23欠番だったので両方明示して復旧）
numbers[("黒崎小岩ライン", "東小林")] = "IK-22"
numbers[("黒崎小岩ライン", "新小林")] = "IK-23"
# 横倉スカイアクセス線IS（松川橋〜横倉空港）: 延伸新駅6駅をIS-11〜IS-16、
# 横倉空港はIS-17。松川橋はIS-01（2026-12-18悠征指摘でIK表示から修正。
# 駅ページでは黒崎小岩ラインIK-35と併記）
_assign("横倉スカイアクセス線", "IS",
        ["国分新田","梅の木台","南小林","檜持","薬膳","臨空ウィングパーク"], start=11)
numbers[("横倉スカイアクセス線", "横倉空港")] = "IS-17"
numbers[("横倉スカイアクセス線", "松川橋")] = "IS-01"
# 横倉空港線YK（横倉空港〜第一拠点、横倉空港を起点に付番。2026-12-17悠征決定）
_yk_names = list(km["横倉空港線（横倉）"])
_assign("横倉空港線（横倉）", "YK",
        list(reversed(_yk_names[_yk_names.index("第一拠点"):_yk_names.index("横倉空港")+1])))
# 今宮線IM（東秋津〜今宮）／笹山線SS（平城山〜笹沢）、起点から付番
_assign("今宮線", "IM",
        _kurosaki_names[_kurosaki_names.index("東秋津"):_kurosaki_names.index("今宮")+1])
_assign("笹山線", "SS",
        _kurosaki_names[_kurosaki_names.index("平城山"):_kurosaki_names.index("笹沢")+1])
# 拠点小岩ラインKY（河合KY-01〜本小岩KY-12、既存下書き番号を維持して正式化）
_assign("拠点小岩ライン", "KY", KY_STATIONS)
_assign("磯電線・技輪ドーム線・拠点小岩ライン", "KY", KY_STATIONS)
# 中央線IC（有坂〜吉野、旧コード復活）／中倉線NK（吉野NK-01〜新熱川NK-35に振り直し）
_assign("中央線", "IC", CHUO_STATIONS)
_assign("中倉線", "NK", NAKAKURA_STATIONS)
for _st in CHUO_STATIONS:
    if _st != "吉野":
        numbers.pop(("中倉線", _st), None)

# ---- 列車データ ----
datasets = {}
for line in LINE_SLUGS:
    datasets[line] = load(line+".json")["trains"]

def real_time(s):
    return s if re.fullmatch(r'\d{1,2}:\d{2}', s or '') else None
def to_min(s):
    h,m = s.split(':'); return int(h)*60+int(m)

# 停車種別: (line, station) -> set(type)
stop_types = defaultdict(set)
for line, trains in datasets.items():
    for t in trains:
        if t["type"] in EXCLUDE_TYPES: continue
        for s in t["stops"]:
            if real_time(s["time"]):
                stop_types[(line, s["station"])].add(t["type"])

# 愛称列車は種別バッジでは特急に統合する（2026-12-17）
NAMED_EXPRESS = {"秋津","すいせい","横倉","うみ","きぼ","空港","しまなみ","てんりゅう","うみかぜ","臨横倉"}
def badges(types, station=None):
    norm=set()
    for ty in types:
        if ty in NAMED_EXPRESS:
            ty = "特急"
        elif ty == "ライ":
            ty = "ライナー"
        if ty == "臨時":
            continue  # 臨時列車が停まることは種別情報にならない
        if station == "横倉空港" and ty == "ライナー":
            continue  # ライナーは松川橋止まり（空港線には入らない）
        norm.add(ty)
    out=[]; seen=set()
    for ty in sorted(norm, key=lambda x: (TYPE_ORDER.index(x) if x in TYPE_ORDER else 99, x)):
        label = type_label(ty) + ("✈" if ty=="空快" else "")
        if label in seen:
            continue
        seen.add(label)
        out.append(f'<span class="train-type {type_class(ty)}">{esc(label)}</span>')
    return "".join(out)

HEADER = """<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
        <link rel="stylesheet" href="../style.css">
</head>
<body>

<header>

<div class="logo">
  <h1>
    <img src="../images/imakyulogo.png" alt="今急電鉄 ロゴ" class="logo-img">
  </h1>
</div>

<nav>

<a href="../index.html">ホーム</a>
<a href="../route.html">路線・駅</a>
<a href="../timetable.html">時刻表</a>
<a href="../search/index.html">乗換案内</a>
<a href="https://raff-1073.github.io/Imakyu-ticket/">I-net</a>
<a href="../celeste.html" class="nav-celeste">
    <img src="../images/celeste-logo.png" alt="セレストクラス" class="nav-celeste-logo">
</a>

</nav>

</header>
"""
FOOTER = """
<footer class="site-footer">

    <div class="footer-inner">

        <div class="footer-brand">
            <h2>今急電鉄</h2>
            <p>IMAKYU RAILWAY</p>
        </div>

        <div class="footer-links">
            <div>
                <h3>ご利用案内</h3>
                <a href="../timetable.html">時刻表</a>
                <a href="../route.html">駅情報</a>
            </div>

            <div>
                <h3>サイトについて</h3>
                <a href="../contact.html">お問い合わせ</a>
            </div>
        </div>

    </div>

    <div class="footer-bottom">
        <p>© 2026 Imakyu Railway. All Rights Reserved.</p>
    </div>

</footer>

<script>
window.addEventListener("scroll", function () {
    const header = document.querySelector("header");
    if (window.scrollY > 100) {
        header.classList.add("shrink");
    } else {
        header.classList.remove("shrink");
    }
});
</script>
</body>
</html>
"""

def station_link(name, line=None):
    # 西吉田は大川線と水上線・西田線で別駅のため、水上線側からはリンクしない
    if name == "西吉田" and line not in (None, "大川線"):
        return f'<span class="station-name"><span class="station-kanji">{esc(name)}</span></span>'
    if name in STATION_SLUGS:
        return f'<a href="../station/{STATION_SLUGS[name]}-sta.html" class="station-name"><span class="station-kanji">{esc(name)}</span>' + \
               (f'<span class="station-kana">{esc(kana[name])}</span>' if name in kana else '') + '</a>'
    return f'<span class="station-name"><span class="station-kanji">{esc(name)}</span>' + \
           (f'<span class="station-kana">{esc(kana[name])}</span>' if name in kana else '') + '</span>'

def transfer_text(line, station, self_label=None):
    """乗換欄。黒崎系統は正式区分で表示し、自路線（self_label）は出さない"""
    self_label = self_label or line
    if station == "西吉田":  # 大川線と水上線・西田線で別駅、乗り換えなし
        return ""
    # 黒崎系統の正式区分ページでは、データセット自体が黒崎小岩ラインでも
    # 境界駅で他区分への乗換を表示する
    others = [l for l in station_lines.get(station, [])
              if l != line or (l == "黒崎小岩ライン" and self_label != "黒崎小岩ライン")]
    parts=[]; added=set()
    def add(label, slug=None):
        if label == self_label or label in added:
            return
        added.add(label)
        slug = slug or LINE_SLUGS.get(label) or SEGMENT_SLUGS.get(label)
        parts.append(f'<a href="{slug}.html">{esc(label)}</a>' if slug else esc(label))
    for l in others:
        if l == "黒崎小岩ライン":
            for seg in segment_names_for(station):
                add(seg)
        elif l == "中倉線":
            # 有坂〜吉野＝中央線、吉野〜新熱川＝中倉線（吉野は両方）
            for label in chuo_nakakura_labels(station):
                add(label, "chuo" if label == "中央線" else "nakakura")
        elif l == "磯電線・技輪ドーム線・拠点小岩ライン" and station in KY_STATIONS:
            add("拠点小岩ライン", "kyotenkoiwa")
        else:
            add(display_name(l), LINE_SLUGS.get(l))
    # 境界駅の吉野では、中央線ページから中倉線へ／中倉線ページから中央線へ乗り換え表示
    if station == "吉野" and self_label == "中央線":
        add("中倉線", "nakakura")
    elif station == "吉野" and self_label == "中倉線":
        add("中央線", "chuo")
    return "・".join(parts)

# ---- パンくず・隣の駅ナビ（2026-12-17追加） ----
def breadcrumb_html(items):
    """items: [(label, href or None)]。最後の項目は現在地としてリンクなし"""
    parts = []
    for i, (label, href) in enumerate(items):
        if i:
            parts.append('<span class="breadcrumb-sep" aria-hidden="true">＞</span>')
        if href:
            parts.append(f'<a href="{href}">{esc(label)}</a>')
        else:
            parts.append(f'<span aria-current="page">{esc(label)}</span>')
    return ('    <nav class="breadcrumb" aria-label="パンくずリスト">\n        '
            + "".join(parts) + '\n    </nav>\n')

# 黒崎系統の正式区分ごとの駅順（隣の駅ナビ用）
def _slice(first, last):
    return _kurosaki_names[_kurosaki_names.index(first):_kurosaki_names.index(last)+1]
SEGMENT_ORDERED = {
    "赤倉都市線": _slice("新赤倉", "有坂"),
    "黒崎小岩ライン": _slice("有坂", "東秋津"),
    "今宮線": _slice("東秋津", "今宮"),
    "横倉スカイアクセス線": list(AIRPORT_BRANCH),
    "松代線": ["新松原"] + _slice("柴崎学園前", "平城山"),
    "笹山線": _slice("平城山", "笹沢"),
}
SEGMENT_PAGE_SLUGS = {"赤倉都市線": "akakura-toshisen", "黒崎小岩ライン": "kurosakikoiwa",
                      "今宮線": "imamiya-sen", "横倉スカイアクセス線": "yokokurakuko",
                      "松代線": "matsushiro", "笹山線": "sasayama"}
# 横倉空港線・河合本線・横倉スカイアクセス線データセットの駅は全て空港支線（横倉スカイアクセス線区分）に
# 含まれるため、隣の駅ナビでは区分側だけ表示する
NEIGHBOR_SKIP_DATASETS = {"横倉空港線・河合本線・横倉スカイアクセス線"}

def _neighbors_in(order, name):
    i = order.index(name)
    prev_st = order[i-1] if i > 0 else None
    next_st = order[i+1] if i + 1 < len(order) else None
    return prev_st, next_st

def _dataset_neighbors(line, name):
    """km.jsonの駅順から前後駅。営業キロが巻き戻る箇所は支線・分岐区間の境目として跨がない"""
    items = list(km.get(line, {}).items())
    names = [n for n, _ in items]
    if name not in names:
        return None
    i = names.index(name)
    prev_st = names[i-1] if i > 0 and items[i][1] >= items[i-1][1] - 0.01 else None
    next_st = names[i+1] if i + 1 < len(names) and items[i+1][1] >= items[i][1] - 0.01 else None
    return prev_st, next_st

def _neighbor_cell(st, arrow):
    if st is None:
        return '<span class="neighbor-none" aria-label="終点">—</span>'
    kana_html = f'<span class="neighbor-kana">{esc(kana[st])}</span>' if st in kana else ''
    if st in STATION_SLUGS:
        inner = f'<a href="../station/{STATION_SLUGS[st]}-sta.html">{esc(st)}</a>{kana_html}'
    else:
        inner = f'<span>{esc(st)}</span>{kana_html}'
    return f'<span class="neighbor-arrow" aria-hidden="true">{arrow}</span>{inner}' if arrow == "←" \
        else f'{inner}<span class="neighbor-arrow" aria-hidden="true">{arrow}</span>'

def neighbor_nav_html(name):
    """路線別に前駅・当駅・次駅を表示（駅名標の両隣表示風）"""
    rows = []
    seen_labels = set()
    def add_row(label, slug, prev_st, next_st):
        if label in seen_labels:
            return
        seen_labels.add(label)
        rows.append(f"""        <div class="neighbor-row">
            <a class="neighbor-line" href="../line/{slug}.html">{esc(label)}</a>
            <div class="neighbor-stations">
                <span class="neighbor-prev">{_neighbor_cell(prev_st, "←")}</span>
                <span class="neighbor-current">{esc(name)}</span>
                <span class="neighbor-next">{_neighbor_cell(next_st, "→")}</span>
            </div>
        </div>""")
    for line in station_lines.get(name, []):
        if line == "黒崎小岩ライン":
            for label in segment_names_for(name):
                prev_st, next_st = _neighbors_in(SEGMENT_ORDERED[label], name)
                add_row(label, SEGMENT_PAGE_SLUGS[label], prev_st, next_st)
        elif line == "中倉線":
            # 有坂〜吉野＝中央線、吉野〜新熱川＝中倉線（吉野は両方の行を出す）
            for label, order, slug in (("中央線", CHUO_STATIONS, "chuo"),
                                       ("中倉線", NAKAKURA_STATIONS, "nakakura")):
                if name in order:
                    prev_st, next_st = _neighbors_in(order, name)
                    add_row(label, slug, prev_st, next_st)
        elif line in NEIGHBOR_SKIP_DATASETS or line not in LINE_SLUGS:
            continue
        elif line == "磯電線・技輪ドーム線・拠点小岩ライン" and name in KY_STATIONS:
            # 拠点小岩ライン正式区間（河合〜本小岩）の隣駅を表示。
            # データセット側（磯電線・技輪ドーム線方面）も別行で出す
            prev_st, next_st = _neighbors_in(KY_STATIONS, name)
            add_row("拠点小岩ライン", "kyotenkoiwa", prev_st, next_st)
            result = _dataset_neighbors(line, name)
            if result is not None:
                add_row(line, LINE_SLUGS[line], result[0], result[1])
        else:
            result = _dataset_neighbors(line, name)
            if result is None:
                continue
            add_row(display_name(line), LINE_SLUGS[line], result[0], result[1])
    if not rows:
        return ""
    # 路線数が多い駅（有坂・第一拠点など5路線以上）はナビが大きくなるため
    # コンパクト表示にする（2026-12-17悠征指示）
    compact = " station-neighbor-nav--compact" if len(rows) >= 5 else ""
    return (f'    <section class="station-neighbor-nav{compact}">\n'
            '        <h3>隣の駅</h3>\n' + "\n".join(rows) + '\n    </section>\n')

def line_page(line, stations_km, title=None, desc=None, code=None, note=None,
              dataset_line=None, self_label=None):
    title = title or line
    code, cls = code or LINE_CODES.get(line, (None, "default"))
    # 駅一覧は駅番号・駅名・乗り換えのみ。停車種別バッジ列と営業キロ列は
    # ごちゃごちゃしてナンバリング・乗換の枠が狭くなるため廃止（2026-12-17悠征指示）。
    # 駅ページ側の種別バッジは維持。kmデータ自体は運賃計算用にそのまま使う。
    rows=[]; prev_km=None
    for st, k in stations_km:
        if prev_km is not None and k < prev_km - 0.01:
            rows.append('<tr class="branch-divider"><td colspan="3">支線・分岐区間</td></tr>')
        prev_km = k
        num = numbers.get((line, st)) or numbers.get((title, st)) or numbers.get((dataset_line, st))
        # 色は駅番号のコードで決める（合算データセットの区間別コード・境界駅の他線番号に対応）
        num_cls = {"NK": "ic"}.get(num.rsplit("-", 1)[0], num.rsplit("-", 1)[0].lower()) if num else cls
        num_html = f'<span class="station-number number-{num_cls}">{esc(num)}</span>' if num else ''
        rows.append(f"""                <tr>
                    <td class="col-station-number">{num_html}</td>
                    <td class="col-station-name">{station_link(st, dataset_line or line)}</td>
                    <td class="col-transfer">{transfer_text(dataset_line or line, st, self_label or title)}</td>
                </tr>""")
    first, last = stations_km[0][0], stations_km[-1][0]
    length = max(k for _,k in stations_km) - min(k for _,k in stations_km)
    desc = desc or descriptions.get(line) or f"{first}〜{last}を結ぶ路線です。"
    note_html = f'\n        <p class="line-note">{esc(note)}</p>' if note else ''
    code_html = f'<span>{esc(code)}</span>' if code else '<span class="line-code-none" aria-hidden="true"><svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="3" width="14" height="13" rx="3"/><path d="M5 11h14M8 20l2-4M16 20l-2-4"/><circle cx="9" cy="13.5" r="0.5" fill="currentColor"/><circle cx="15" cy="13.5" r="0.5" fill="currentColor"/></svg></span>'
    breadcrumb = breadcrumb_html([("ホーム", "../index.html"),
                                  ("路線・駅", "../route.html"), (title, None)])
    return HEADER.format(title=f"{title}｜路線・駅情報｜今急電鉄") + f"""
<section class="line-page">

{breadcrumb}
    <div class="line-header route-{cls}">
        {code_html}
        <div>
            <h2>{esc(title)}</h2>
            <p>{esc(desc)}</p>
        </div>
    </div>

    <div class="line-summary">
        <div>
            <strong>区間</strong>
            <p>{esc(first)} - {esc(last)}</p>
        </div>

        <div>
            <strong>駅数</strong>
            <p>{len(stations_km)}</p>
        </div>

        <div>
            <strong>路線延長</strong>
            <p>{length:.1f}km</p>
        </div>
    </div>

    <div class="line-station-list">
        <h3>駅一覧</h3>{note_html}
        <div class="table-scroll">
        <table>
            <thead>
                <tr>
                    <th class="col-station-number">駅番号</th>
                    <th class="col-station-name">駅名</th>
                    <th class="col-transfer">乗り換え</th>
                </tr>
            </thead>

            <tbody>
{chr(10).join(rows)}
            </tbody>
        </table>
        </div>
    </div>

</section>
""" + FOOTER

# 路線ページ生成
for line, slug in LINE_SLUGS.items():
    if line == "黒崎小岩ライン":
        continue  # 下の正式区分ページで生成
    if line == "中倉線":
        continue  # 下の中央線／中倉線分割ページで生成
    stations_km = list(km[line].items())
    note = None
    kwargs = {}
    if line == "河田線":
        note = "ダイヤデータ上の掲載です。"
    if line == "松代線":
        # 新松原〜平城山。平城山〜笹沢は笹山線
        note = "平城山から笹沢方面は笹山線です。"
    if line == "横倉空港線・河合本線・横倉スカイアクセス線":
        kwargs = dict(self_label="横倉スカイアクセス線")
    if line == "横倉空港線（横倉）":
        # 駅番号YKは横倉空港〜第一拠点区間（横倉空港線）のみ
        note = "駅番号は横倉空港〜第一拠点区間（横倉空港線）に付番しています。"
    if line in COMBINED_CODE_LINES:
        # 区間ごとにコードが違うためヘッダーのコード表示は出さない
        kwargs = dict(code=(None, "default"))
    with open(os.path.join(SITE,"line",slug+".html"),"w",encoding="utf-8") as f:
        f.write(line_page(line, stations_km, note=note, **kwargs))

# 中央線（有坂〜吉野）／中倉線（吉野〜新熱川）分割ページ（2026-12-17悠征決定）
# 中倉線データセット後半の黒崎区間混入駅は掲載しない
_chuo_km = [(st, km["中倉線"][st]) for st in CHUO_STATIONS]
with open(os.path.join(SITE,"line","chuo.html"),"w",encoding="utf-8") as f:
    f.write(line_page("中央線", _chuo_km, code=("IC","ic"),
                      desc="有坂〜吉野を結ぶ路線です。吉野から新熱川方面は中倉線です。",
                      note="吉野から新熱川方面は中倉線です。",
                      dataset_line="中倉線"))
_nakakura_km = [(st, km["中倉線"][st]) for st in NAKAKURA_STATIONS]
with open(os.path.join(SITE,"line","nakakura.html"),"w",encoding="utf-8") as f:
    f.write(line_page("中倉線", _nakakura_km, code=("NK","ic"),
                      desc="吉野〜新熱川を結ぶ路線です。有坂から吉野方面は中央線です。",
                      note="有坂から吉野方面は中央線です。"))

# 黒崎系統の正式区分ページ（データは黒崎小岩ライン.json / kmを区間で切り分け）
def segment_km(first, last):
    items = list(km["黒崎小岩ライン"].items())
    names = [n for n, _ in items]
    seg = items[names.index(first):names.index(last)+1]
    base = seg[0][1]
    return [(st, round(k-base, 1)) for st, k in seg]

SEGMENT_PAGES = [
    # (正式名, slug, 区間, code, 説明, 注記)
    ("赤倉都市線", "akakura-toshisen", ("新赤倉","有坂"), ("AT","at"),
     "横倉電鉄赤倉都市線。新赤倉〜有坂を結ぶ路線で、黒崎小岩ライン方面と直通運転を行っています。",
     None),
    ("黒崎小岩ライン", "kurosakikoiwa", ("有坂","東秋津"), None,
     None,
     "新赤倉〜有坂は横倉電鉄赤倉都市線、東秋津〜今宮は今宮線です。"),
    ("今宮線", "imamiya-sen", ("東秋津","今宮"), ("IM","im"),
     "東秋津〜今宮を結ぶ路線で、黒崎小岩ライン方面と直通運転を行っています。",
     None),
    ("笹山線", "sasayama", ("平城山","笹沢"), ("SS","ss"),
     "平城山〜笹沢を結ぶ路線です。新松原〜平城山は松代線です。",
     None),
]
for title, slug, (first, last), code, desc, note in SEGMENT_PAGES:
    with open(os.path.join(SITE,"line",slug+".html"),"w",encoding="utf-8") as f:
        f.write(line_page(title, segment_km(first, last), desc=desc, code=code, note=note,
                          dataset_line="黒崎小岩ライン"))

# 横倉スカイアクセス線ページ（松川橋〜横倉空港。延伸新駅6駅はIS-11〜IS-16、
# 横倉空港はIS-17。横倉空港〜第一拠点は横倉空港線YK）
airport_km = [(st, km["黒崎小岩ライン"][st]) for st in AIRPORT_BRANCH]
base = airport_km[0][1]
airport_km = [(st, round(k-base,1)) for st,k in airport_km]
with open(os.path.join(SITE,"line","yokokurakuko.html"),"w",encoding="utf-8") as f:
    f.write(line_page("横倉スカイアクセス線", airport_km, title="横倉スカイアクセス線",
                      desc="松川橋〜横倉空港を結ぶ路線です。横倉空港から第一拠点方面は横倉空港線です。",
                      code=("IS","is"),
                      dataset_line="黒崎小岩ライン",
                      self_label="横倉スカイアクセス線"))
# 拠点小岩ライン正式ページ（河合KY-01〜本小岩KY-12。既存下書きを正式化）
_ky_km = [(st, round(km["磯電線・技輪ドーム線・拠点小岩ライン"]["河合"]
                      - km["磯電線・技輪ドーム線・拠点小岩ライン"][st], 1))
          for st in KY_STATIONS]
with open(os.path.join(SITE,"line","kyotenkoiwa.html"),"w",encoding="utf-8") as f:
    f.write(line_page("拠点小岩ライン", _ky_km, code=("KY","ky"),
                      desc="河合〜第一拠点〜有坂〜本小岩を結ぶ路線です。",
                      dataset_line="磯電線・技輪ドーム線・拠点小岩ライン",
                      self_label="拠点小岩ライン"))
print("line pages done")


# 新規15駅の読み（ひらがな / ローマ字）。田原市・水谷・檜持は2026-12-17悠征確認済み
READINGS = {
 "本小岩":"ほんこいわ / Honkoiwa", "東秋津":"ひがしあきつ / Higashiakitsu",
 "今宮":"いまみや / Imamiya", "新赤倉":"しんあかくら / Shinakakura",
 "第一拠点":"だいいちきょてん / Daiichikyoten", "吉野":"よしの / Yoshino",
 "田原市":"たはらし / Taharashi", "水谷":"みずたに / Mizutani",
 "新熱川":"しんあたがわ / Shinatagawa", "国分新田":"こくぶしんでん / Kokubushinden",
 "梅の木台":"うめのきだい / Umenokidai", "南小林":"みなみこばやし / Minamikobayashi",
 "檜持":"ひわもち / Hiwamochi", "薬膳":"やくぜん / Yakuzen",
 "臨空ウィングパーク":"りんくうウィングパーク / Rinku Wing Park",
}
for _name, _reading in AUTO_READINGS.items():
    READINGS.setdefault(_name, _reading)
for _name in list(READINGS):
    READINGS[_name] = hyphenate_reading(_name, READINGS[_name])
for _name, _reading in READINGS.items():
    kana.setdefault(_name, _reading.split(" / ")[0])

# 新規15駅ののりば案内（2026-12-17悠征指示「OuDiaがある路線から番線表示を作って」）。
# 番線は data/json/platforms.json（tools/build_platform_data.py がOuDiaファイルから
# 集計した番線×方向×種別×行先の実績）から生成する。駅ページが無い駅の分も
# platforms.jsonに245駅分入っているので、駅ページを増やすときは
# PLATFORM_GUIDE_STATIONS に足すだけでよい。
# 既存13駅の手書きのりば案内（有坂・松川橋の階層別案内等）は保持し、生成分で上書きしない。
# 中央高速線のOuDia番線は全駅1〜3番線の仮値で他線と衝突するため表示には使わず、
# 番線不明の他路線と同じ「—」行（行先はデータセットから生成）にする。
PLATFORM_GUIDE_STATIONS = GENERATED_PLATFORM_STATIONS | set(AUTO_STATION_SLUGS)
PLATFORM_DATA = load("platforms.json")["stations"] \
    if os.path.exists(os.path.join(JSOND, "platforms.json")) else {}
# 表示に使うOuDiaソースと、対応するサイトのデータセット名
PLATFORM_SOURCES = [("kurosaki", "黒崎小岩ライン"), ("yoshida", "吉田線"),
                    ("nakakura", "中倉線"), ("okawa", "大川線")]
PLATFORM_SOURCE_LABELS = {"yoshida": "吉田線", "nakakura": "中倉線", "okawa": "大川線"}

# 大川線の1面1線駅（2026-12-18悠征指摘）: 大崎〜南霧谷と北新城〜上田の区間、
# および中間区間（南霧谷〜北新城）の交換駅以外は1面1線で、OuDiaファイル上の
# 1・2番線は実在しない。platforms.jsonはOuDia集計としてそのまま残し、
# 表示側で1番線に統合する。
# 交換駅はOuDia（okawa_line_numbered_v1.oud2）で上下列車が同駅に同時刻に
# 居る（停車区間が重なる／通過推定時刻が停車区間に重なる）駅を機械判定した。
OKAWA_STATION_ORDER = [
    "大崎", "上岡", "杵築", "山岳寺", "谷津ヶ丘", "今急吉田", "西吉田",
    "西岡境", "中山滝", "霧谷", "南霧谷", "古谷", "新古谷", "十六夜",
    "博雨", "須賀橋", "南須賀", "北飛鳥", "明日香高校前", "郡原",
    "新郡原", "井川仙石", "井川公園前", "木籠", "雫石", "井川富崎",
    "畑川", "井川瀬川", "井川倉山", "新鶴巻", "井川鶴巻", "瀬潮谷",
    "花園", "大川", "龍ケ崎", "北赤羽", "赤羽根", "飯山赤羽根",
    "北新城", "飯山新城", "飯山有原", "土気台", "南橋", "門星",
    "赤川", "今急新田", "南赤堀", "新町", "北上田", "上田",
]
OKAWA_EXCHANGE_STATIONS = {
    "古谷", "十六夜", "須賀橋", "南須賀", "北飛鳥", "明日香高校前",
    "新郡原", "井川仙石", "雫石", "畑川", "井川鶴巻", "大川",
}
_okawa_mid = OKAWA_STATION_ORDER[
    OKAWA_STATION_ORDER.index("南霧谷") + 1:
    OKAWA_STATION_ORDER.index("北新城")]
OKAWA_SINGLE_PLATFORM_STATIONS = {
    s for s in _okawa_mid if s not in OKAWA_EXCHANGE_STATIONS}

def _platform_dest_summary(track_data):
    """行先実績から「◯◯・◯◯方面」を作る。到着のみ・発車が僅少なら到着列車用"""
    dests = [d["name"] for d in track_data["destinations"] if d["count"] >= 5][:3]
    if not dests and track_data["destinations"] and \
            (track_data["departures"] > 3 or track_data["arrivals_only"] == 0):
        dests = [track_data["destinations"][0]["name"]]
    if not dests:
        return "到着列車用"
    return "・".join(dests) + "方面"

def platform_guide_rows(name):
    rows = []   # (sortkey, 番線表示, 案内文)
    covered = set()
    src_data = PLATFORM_DATA.get(name, {})
    for order, (key, dataset) in enumerate(PLATFORM_SOURCES):
        if key not in src_data:
            continue
        covered.add(dataset)
        # 黒崎系統は正式区分（赤倉都市線／黒崎小岩ライン／今宮線／横倉スカイアクセス線等）で表示
        label = segment_names_for(name)[0] if key == "kurosaki" \
            else PLATFORM_SOURCE_LABELS[key]
        if key == "okawa" and name in OKAWA_SINGLE_PLATFORM_STATIONS:
            # 1面1線駅: OuDia上の1・2番線を1番線に統合
            summaries = [_platform_dest_summary(td) for _, td in
                         sorted(src_data[key].items(),
                                key=lambda kv: int(kv[0]))]
            rows.append(((0, 1, order), "1番線",
                         f"{label}\u3000{'／'.join(summaries)}"))
            continue
        for trk, track_data in sorted(src_data[key].items(), key=lambda kv: int(kv[0])):
            rows.append(((0, int(trk), order), f"{trk}番線",
                         f"{label}\u3000{_platform_dest_summary(track_data)}"))
    # OuDiaが無い路線は番線未定の「—」行。行先はデータセットの終着駅実績から生成
    for line in station_lines.get(name, []):
        if line in covered or line not in datasets:
            continue
        counter = Counter()
        for t in datasets[line]:
            if t["type"] in EXCLUDE_TYPES:
                continue
            timed = [s["station"] for s in t["stops"] if real_time(s["time"])]
            if name in timed and timed[-1] != name:
                counter[timed[-1]] += 1
        dests = [d for d, c in counter.most_common() if c >= 3][:2]
        if not dests and counter:
            dests = [counter.most_common(1)[0][0]]
        label = "拠点小岩ライン" if (line == "磯電線・技輪ドーム線・拠点小岩ライン"
                                     and name in KY_STATIONS) else display_name(line)
        text = f"{label}\u3000{'・'.join(dests)}方面" if dests else label
        rows.append(((1, 0, len(rows)), "—", text))
    rows.sort(key=lambda r: r[0])
    return [(track, text) for _, track, text in rows]

def platform_block(name):
    rows = "\n".join(
        f'        <tr><th>{esc(track)}</th><td>{esc(text)}</td></tr>'
        for track, text in platform_guide_rows(name))
    return f"""<section class="station-info-block">
        <h3>のりば案内</h3>
    <table class="platform-table">
{rows}
    </table>
    </section>"""

# 駅設備・周辺情報の生成分（2026-12-18悠征指示「駅ページを完成させたい」）。
# 既存13駅の手書きブロックは保持し、欠けている分だけここから補う。
# 設備は駅規模で段階付け（主要駅=充実／空港線新駅=最小限）。
# 周辺施設は駅名・地名から推測した仮置き（表示上の仮表記は2026-12-18悠征指示で廃止）。
# 悠征が確定したらこの辞書を直す（生成ブロックは class に generated-block が
# 付くため次回生成時に引き継がれず、常にここから再生成される）。
# 値の順: トイレ, バリアフリートイレ, エレベーター, エスカレーター,
#         コインロッカー, 定期券うりば, コンビニ, 窓口, 待合室, ATM
_FAC_MAJOR = ("改札内・改札外","改札内・改札外","〇","〇","改札内・改札外","〇","改札内・改札外","〇","〇","改札内・改札外")
_FAC_MID   = ("改札内・改札外","改札内","〇","〇","改札内","〇","改札外","〇","〇","改札外")
_FAC_SMALL = ("改札外","改札外","〇","×","×","×","×","×","〇","×")
GENERATED_FACILITIES = {
 # 主要駅（乗換・特急停車）
 "新赤倉": _FAC_MAJOR, "本小岩": _FAC_MAJOR, "東秋津": _FAC_MAJOR,
 "今宮": _FAC_MAJOR, "吉野": _FAC_MAJOR, "第一拠点": _FAC_MAJOR,
 "田原市": _FAC_MID, "水谷": _FAC_MID, "新熱川": _FAC_MID,
 # 横倉スカイアクセス線の新駅（小規模。臨空ウィングパークのみやや充実）
 "国分新田": _FAC_SMALL, "梅の木台": _FAC_SMALL, "南小林": _FAC_SMALL,
 "檜持": _FAC_SMALL, "薬膳": _FAC_SMALL,
 "臨空ウィングパーク": ("改札外","改札外","〇","〇","改札外","×","改札外","×","〇","改札外"),
}
_FAC_LABELS = [("トイレ","バリアフリートイレ"),("エレベーター","エスカレーター"),
               ("コインロッカー","定期券うりば"),("コンビニ","窓口"),("待合室","ATM")]
def facility_block(name):
    vals = GENERATED_FACILITIES[name]
    rows = []
    for i, (a, b) in enumerate(_FAC_LABELS):
        va, vb = vals[2*i], vals[2*i+1]
        ca = "unavailable" if va == "×" else "available"
        cb = "unavailable" if vb == "×" else "available"
        rows.append(f"""    <tr>
        <th>{a}</th>
        <th>{b}</th>
    </tr>
    <tr>
        <td><span class="{ca}">{esc(va)}</span></td>
        <td><span class="{cb}">{esc(vb)}</span></td>
    </tr>""")
    return ('<section class="station-info-block generated-block">\n'
            '        <h3>駅設備</h3>\n\n<table class="facility-check-table">\n'
            + "\n".join(rows) + '\n</table>\n    </section>')

# 周辺情報の生成分
# 命名ルール（2026-12-18悠征提示）: 都市部ビジホ=今急シティホテル〇〇（駅名、大きな駅は2つ。出口名は駅ごとに変える）、
# 観光・温泉地ビジホ=ホテルビュー今急〇〇（地名）、百貨店=今急百貨店〇〇、
# モール=プレジール〇〇（地域名）、〇〇公園/ホール/アリーナの地名は駅名でなくてよい。
# Celeste Loungeはセレステクラス搭載列車（中央高速線・今宮高速線）停車駅全てに設置。
GENERATED_SURROUNDING = {
 "新赤倉": [("赤倉市役所","北口","徒歩8分"),("バスターミナル","北口","徒歩1分"),
            ("新赤倉駅前商店街","南口","徒歩2分"),("今急百貨店新赤倉","北口","駅直結"),
            ("今急シティホテル新赤倉北口","北口","駅直結"),("今急シティホテル新赤倉南口","南口","徒歩2分"),
            ("プレジール赤倉","南口","バス5分"),("赤倉アリーナ","北口","バス10分")],
 "本小岩": [("本小岩駅前商店街","北口","徒歩1分"),("バスターミナル","南口","徒歩1分"),
            ("小岩市役所","北口","徒歩10分"),("本小岩公園","南口","徒歩5分"),
            ("今急シティホテル本小岩北口","北口","駅直結"),
            ("小岩ホール","北口","徒歩7分")],
 "東秋津": [("秋津市役所","東口","徒歩7分"),("バスターミナル","東口","徒歩1分"),
            ("東秋津商店街","西口","徒歩2分"),("今急シティホテル東秋津西口","西口","駅直結"),
            ("秋津アリーナ","東口","バス8分"),("Celeste Lounge","東口","駅構内")],
 "今宮": [("今宮市役所","中央口","徒歩6分"),("今宮駅前商店街","中央口","徒歩1分"),
          ("バスターミナル","中央口","徒歩1分"),
          ("今急シティホテル今宮中央口","中央口","駅直結"),("今急シティホテル今宮南口","南口","徒歩2分"),
          ("プレジール今宮","中央口","徒歩5分"),("今宮ホール","中央口","徒歩6分"),
          ("Celeste Lounge","中央口","駅構内")],
 "吉野": [("吉野駅前商店街","駅前口","徒歩1分"),("バスターミナル","駅前口","徒歩1分"),
          ("吉野公園","駅前口","徒歩6分"),("今急シティホテル吉野","駅前口","駅直結"),
          ("吉野ホール","駅前口","徒歩5分"),("Celeste Lounge","駅前口","駅構内")],
 "田原市": [("田原市役所","北口","徒歩5分"),("田原駅前商店街","北口","徒歩1分"),
            ("バスターミナル","南口","徒歩1分"),("今急シティホテル田原市南口","南口","駅直結"),
            ("田原ホール","北口","徒歩6分"),
            ("Celeste Lounge","北口","駅構内")],
 "水谷": [("水谷駅前商店街","駅前口","徒歩1分"),("水谷公園","駅前口","徒歩4分"),
          ("バス停","駅前口","徒歩1分"),("今急シティホテル水谷","駅前口","駅直結"),
          ("水谷ホール","駅前口","徒歩5分"),("Celeste Lounge","駅前口","駅構内")],
 "新熱川": [("新熱川温泉街","温泉口","徒歩3分"),("観光案内所","温泉口","徒歩1分"),
            ("バスターミナル","温泉口","徒歩1分"),("ホテルビュー今急新熱川","温泉口","徒歩4分"),
            ("熱川ホール","温泉口","徒歩6分"),("新熱川公園","温泉口","徒歩5分")],
 "第一拠点": [("第一拠点オフィス街","中央口","徒歩2分"),("バスターミナル","中央口","徒歩1分"),
              ("今急百貨店第一拠点","中央口","駅直結"),("今急シティホテル第一拠点北口","北口","駅直結"),
              ("今急シティホテル第一拠点南口","南口","徒歩2分"),("プレジール拠点","中央口","徒歩4分"),
              ("拠点アリーナ","中央口","徒歩8分"),("Celeste Lounge","中央口","駅構内")],
 "国分新田": [("国分新田小学校","駅前口","徒歩5分"),("あけぼの公園","駅前口","徒歩3分"),
              ("バス停","駅前口","徒歩1分")],
 "梅の木台": [("梅香公園","駅前口","徒歩2分"),("梅の木台公民館","駅前口","徒歩3分"),
              ("バス停","駅前口","徒歩1分")],
 "南小林": [("南小林小学校","駅前口","徒歩6分"),("小林みどり公園","駅前口","徒歩4分"),
            ("バス停","駅前口","徒歩1分")],
 "檜持": [("檜持神社","駅前口","徒歩7分"),("檜の森公園","駅前口","徒歩3分"),
          ("バス停","駅前口","徒歩1分")],
 "薬膳": [("薬膳料理店街","駅前口","徒歩2分"),("薬膳公園","駅前口","徒歩4分"),
          ("バス停","駅前口","徒歩1分")],
 "臨空ウィングパーク": [("臨空ウィングパーク","パーク口","徒歩2分"),
                        ("物流・産業施設","パーク口","徒歩5分"),
                        ("空港連絡バスのりば","パーク口","徒歩1分"),
                        ],
 # 既存駅のうち周辺情報が無かった6駅
 "築佐": [("築佐公民館","駅前口","徒歩2分"),("築佐小学校","駅前口","徒歩6分"),
          ("バス停","駅前口","徒歩1分")],
 "東小林": [("東小林公園","駅前口","徒歩3分"),("東小林公民館","駅前口","徒歩5分"),
            ("バス停","駅前口","徒歩1分")],
 "五ヶ岡": [("五ヶ岡公園","駅前口","徒歩4分"),("五ヶ岡公民館","駅前口","徒歩2分"),
            ("バス停","駅前口","徒歩1分")],
 "新田": [("新田小学校","駅前口","徒歩5分"),("新田川公園","駅前口","徒歩3分"),
          ("バス停","駅前口","徒歩1分")],
 "酒川": [("酒川公民館","駅前口","徒歩2分"),("酒川公園","駅前口","徒歩5分"),
          ("バス停","駅前口","徒歩1分")],
 "横坂": [("横坂公園","駅前口","徒歩3分"),("横坂公民館","駅前口","徒歩4分"),
          ("バス停","駅前口","徒歩1分")],
}
# 手書き周辺情報がある駅への追加分（命名ルール適用・Celeste Lounge等）。
# 既存行は保持し、不足分だけ周辺情報テーブルの末尾に足す（重複は名前で判定）。
SURROUNDING_ADDITIONS = {
 # Celeste Lounge該当（中央高速線・今宮高速線停車駅のうち手書き分）
 "有坂": [("Celeste Lounge","中央口","駅構内")],
 "松川橋": [("Celeste Lounge","市役所口","駅構内")],
 # 小駅の周辺施設の厚み付け（仮置き）
 "南水戸": [("南水戸公園","南口","徒歩4分"),("バス停","南口","徒歩1分")],
 "桜台": [("バス停","北口","徒歩1分")],
 "千住水戸": [("千住水戸公園","南口","徒歩4分"),
              ("バス停","南口","徒歩1分")],
 "新桜台": [("新桜台公園","東口","徒歩3分"),("バス停","東口","徒歩1分")],
 "横倉空港": [
              ],
}
def surrounding_additions(name, blocks_list):
    adds = SURROUNDING_ADDITIONS.get(name)
    if not adds:
        return blocks_list
    out = []
    for b in blocks_list:
        if "周辺情報" in b and "</tbody>" in b:
            rows = "".join(
                f'        <tr>\n            <td>{esc(fac)}</td>\n'
                f'            <td>{esc(exit_)}</td>\n            <td>{esc(t)}</td>\n        </tr>\n'
                for fac, exit_, t in adds if fac not in b)
            if rows:
                b = b.replace("    </tbody>", rows + "    </tbody>", 1)
        out.append(b)
    return out

def surrounding_block(name):
    rows = "\n".join(f"""        <tr>
            <td>{esc(fac)}</td>
            <td>{esc(exit_)}</td>
            <td>{esc(t)}</td>
        </tr>""" for fac, exit_, t in GENERATED_SURROUNDING[name])
    return ('<section class="station-info-block generated-block">\n'
            '        <h3>周辺情報</h3>\n<table class="nearby-table">\n'
            '    <thead>\n        <tr>\n            <th>施設・方面</th>\n'
            '            <th>出口</th>\n            <th>所要時間目安</th>\n'
            '        </tr>\n    </thead>\n\n    <tbody>\n' + rows +
            '\n    </tbody>\n</table>\n    </section>')


# ---- 一括追加駅の設備・周辺情報（2026-12-18） ----
# 規模感ルール（悠征指示）: 大川線は特急停車駅のみ有人でそれ以外は無人駅、
# 吉田線・中倉線は主要駅以外は小規模駅。周辺施設は現実寄せで少なめ
# （アリーナ・モール・百貨店は追加しない。ホテルは主要駅のみ、出口は駅ごとにばらす）。
_FAC_SMALL_STAFFED = ("改札内・改札外","改札内","〇","×","改札外","×","改札外","〇","〇","改札外")
_FAC_OKAWA_STAFFED = ("改札外","改札外","〇","×","×","×","×","〇","〇","×")
_FAC_UNMANNED = ("×","×","×","×","×","×","×","×","×","×")
_FAC_UNMANNED_TOILET = ("改札外","×","×","×","×","×","×","×","×","×")
_AUTO_TIER_OVERRIDE = {"新松原": "major", "大崎": "mid", "上田": "mid"}
# 笹山線は笹沢・瑞矢通・北小岩・高白野・平城山以外はド田舎（2026-12-19悠征）。
# 筒枝〜南北倉の6駅は無人駅で、周辺もダム・湖・峠など名前どおりのものだけ
SASAYAMA_RURAL_STATIONS = {"筒枝", "藪境", "笹谷ダム", "奥陽湖",
                           "坂倉台瑞穂峠", "南北倉"}
SASAYAMA_RURAL_SURROUNDING = {
    "筒枝": [("バス停", "駅前", "徒歩1分")],
    "藪境": [("バス停", "駅前", "徒歩1分")],
    "笹谷ダム": [("笹谷ダム", "駅前", "徒歩5分"), ("バス停", "駅前", "徒歩1分")],
    "奥陽湖": [("奥陽湖（湖畔）", "駅前", "徒歩3分"), ("バス停", "駅前", "徒歩1分")],
    "坂倉台瑞穂峠": [("瑞穂峠（登山口）", "駅前", "徒歩10分"),
                     ("バス停", "駅前", "徒歩1分")],
    "南北倉": [("バス停", "駅前", "徒歩1分")],
}

def _auto_tier(name):
    if name in SASAYAMA_RURAL_STATIONS:
        return "unmanned"
    if name in _AUTO_TIER_OVERRIDE:
        return _AUTO_TIER_OVERRIDE[name]
    src = PLATFORM_DATA.get(name, {})
    types = {}
    for tracks in src.values():
        for td in tracks.values():
            for ty in td.get("types", []):
                types[ty["name"]] = types.get(ty["name"], 0) + ty["count"]
    if "okawa" in src and not ({"kurosaki","yoshida","nakakura"} & set(src)):
        # 大川線: 特急停車駅は有人、それ以外は無人駅
        return "okawa_staffed" if any("特急" in t for t in types) else "unmanned"
    if "kurosaki" in src:
        express = sum(c for t, c in types.items()
                      if any(k in t for k in ("快速急行","急行","特急","空港快速","通勤快速","準急","ライナー")))
        if len(station_lines.get(name, [])) >= 3 or express >= 250:
            return "mid"
        return "small_staffed" if express else "small"
    # 吉田線・中倉線: 主要駅（特急停車＋市名・温泉等）以外は小規模駅
    if any("特急" in t for t in types) and \
            (name.endswith("市") or "温泉" in name or "くつろぎの郷" in name or name == "黒浜台"):
        return "mid"
    if any("特急" in t for t in types):
        return "small_staffed"
    return "small"

def _auto_facility_values(name):
    tier = _auto_tier(name)
    if tier == "major":
        return _FAC_MAJOR
    if tier == "mid":
        return _FAC_MID
    if tier == "small_staffed":
        return _FAC_SMALL_STAFFED
    if tier == "okawa_staffed":
        return _FAC_OKAWA_STAFFED
    if tier == "unmanned":
        # 無人駅は最小限。トイレがある駅も一部だけ
        return _FAC_UNMANNED_TOILET if sum(name.encode()) % 3 == 0 else _FAC_UNMANNED
    return _FAC_SMALL

def auto_facility_block(name):
    vals = _auto_facility_values(name)
    rows = []
    for i, (a, b) in enumerate(_FAC_LABELS):
        va, vb = vals[2*i], vals[2*i+1]
        ca = "unavailable" if va == "×" else "available"
        cb = "unavailable" if vb == "×" else "available"
        rows.append(f"""    <tr>
        <th>{a}</th>
        <th>{b}</th>
    </tr>
    <tr>
        <td><span class="{ca}">{esc(va)}</span></td>
        <td><span class="{cb}">{esc(vb)}</span></td>
    </tr>""")
    return ('<section class="station-info-block generated-block">\n'
            '        <h3>駅設備</h3>\n\n<table class="facility-check-table">\n'
            + "\n".join(rows) + '\n</table>\n    </section>')

# 畑川〜北新城は特に何も無い山間区間（商店街すらない、2026-12-18悠征指摘）
OKAWA_MOUNTAIN_STATIONS = set(OKAWA_STATION_ORDER[
    OKAWA_STATION_ORDER.index("畑川"):OKAWA_STATION_ORDER.index("北新城") + 1])

def _auto_surrounding(name):
    if name in SASAYAMA_RURAL_SURROUNDING:
        return SASAYAMA_RURAL_SURROUNDING[name]
    if name in OKAWA_MOUNTAIN_STATIONS:
        return [("バス停", "駅前", "徒歩1分")]
    tier = _auto_tier(name)
    h = sum(name.encode())
    exits = ["北口","南口","東口","西口","中央口","駅前口"]
    exit_ = exits[h % len(exits)]
    base = re.sub(r"(駅)?前$", "", name)
    items = []
    if "温泉" in name or "くつろぎの郷" in name:
        place = base.replace("くつろぎの郷", "") or base
        items += [(f"{place}温泉街", exit_, "徒歩3分"),
                  ("観光案内所", exit_, "徒歩1分"),
                  (f"ホテルビュー今急{place}", exit_, "徒歩4分")]
    if "高校" in name:
        items.append((f"{base}", exit_, "徒歩5分"))
    if "公園" in name:
        items.append((f"{base}", exit_, "徒歩2分"))
    if name.endswith("市"):
        items.append((f"{name}役所", exit_, "徒歩7分"))
    if tier in ("major", "mid"):
        items.append(("バスターミナル", exit_, "徒歩1分"))
        items.append((f"{base}駅前商店街", exit_, "徒歩2分"))
        if "温泉" not in name and "くつろぎの郷" not in name:
            hotel_exit = exits[(h // 7) % len(exits)]
            items.append((f"今急シティホテル{name}{hotel_exit}", hotel_exit, "駅直結"))
        items.append((f"{base}公園", exit_, "徒歩6分"))
    elif tier == "small_staffed":
        # 商店街は主要駅中心に減らす（2026-12-18悠征指示）
        items.append((f"{base}公民館", exit_, "徒歩3分"))
        items.append(("バス停", exit_, "徒歩1分"))
        items.append((f"{base}公園", exit_, "徒歩5分"))
    elif tier == "okawa_staffed":
        items.append(("バス停", exit_, "徒歩1分"))
        items.append((f"{base}公民館", exit_, "徒歩4分"))
    elif tier == "unmanned":
        # 無人駅の周辺は少なめ（バス停＋α、無い駅もあってよい）
        items.append(("バス停", "駅前", "徒歩1分"))
        if h % 4:
            kind = ["公園","神社","小学校"][h % 3]
            items.append((f"{base}{kind}", "駅前", f"徒歩{3 + h % 5}分"))
    else:  # small
        pool = [f"{base}公園", f"{base}小学校",
                f"{base}公民館", f"{base}神社"]
        items.append((pool[h % len(pool)], exit_, f"徒歩{2 + h % 4}分"))
        items.append(("バス停", exit_, "徒歩1分"))
        if h % 2:
            items.append((pool[(h // 5) % len(pool)], exit_, f"徒歩{4 + h % 4}分"))
    # Celeste Lounge: セレステクラス搭載列車（中央高速線・今宮高速線）停車駅
    if name in km.get("中央高速線", {}) or name in km.get("今宮高速線", {}):
        items.append(("Celeste Lounge", exit_, "駅構内"))
    # 重複除去（順序保持）
    seen = set(); out = []
    for it in items:
        if it[0] not in seen:
            seen.add(it[0]); out.append(it)
    return out

def auto_surrounding_block(name):
    rows = "\n".join(f"""        <tr>
            <td>{esc(fac)}</td>
            <td>{esc(exit_)}</td>
            <td>{esc(t)}</td>
        </tr>""" for fac, exit_, t in _auto_surrounding(name))
    return ('<section class="station-info-block generated-block">\n'
            '        <h3>周辺情報</h3>\n<table class="nearby-table">\n'
            '    <thead>\n        <tr>\n            <th>施設・方面</th>\n'
            '            <th>出口</th>\n            <th>所要時間目安</th>\n'
            '        </tr>\n    </thead>\n\n    <tbody>\n' + rows +
            '\n    </tbody>\n</table>\n    </section>')

def station_page(name):
    lines = station_lines.get(name, [])
    # 駅番号ボックス（既知のみ）。色は駅番号のコードで決める（IS=黄色など）
    boxes=[]; line_links=[]; types=set(); seen_labels=set(); seen_nums=set()
    seg_labels = segment_names_for(name) if "黒崎小岩ライン" in lines else []
    def add_box(num):
        if not num or num in seen_nums:
            return
        seen_nums.add(num)
        code, n = num.rsplit("-",1)
        box_cls = {"NK":"ic"}.get(code, code.lower())
        boxes.append(f"""        <div class="station-code-box number-{box_cls}">
          <span class="station-code-line">{esc(code)}</span>
          <span class="station-code-number">{esc(n)}</span>
        </div>""")
    for line in lines:
        num = numbers.get((line, name))
        if line=="黒崎小岩ライン" and name in AIRPORT_BRANCH:
            num = numbers.get(("横倉スカイアクセス線", name)) or num
        cls = LINE_CODES.get(line,(None,"default"))[1]
        if line == "中倉線":
            # 有坂〜吉野＝中央線IC、吉野〜新熱川＝中倉線NK（吉野は両方）
            for label in chuo_nakakura_labels(name):
                add_box(numbers.get((label, name)))
                if label not in seen_labels:
                    seen_labels.add(label)
                    slug = "chuo" if label == "中央線" else "nakakura"
                    line_links.append(f'<a href="../line/{slug}.html" class="station-line-name line-ic">{esc(label)}</a>')
        elif line == "黒崎小岩ライン":
            add_box(num)
            # 正式区分の番号（赤倉都市線AT等）も表示
            for label in seg_labels:
                add_box(numbers.get((label, name)))
            # 正式区分（赤倉都市線／黒崎小岩ライン／今宮線／横倉スカイアクセス線）で表示
            for label in seg_labels:
                if label not in seen_labels:
                    seen_labels.add(label)
                    line_links.append(segment_link(label))
        elif line in LINE_SLUGS:
            add_box(num)
            label = display_name(line)
            # 正式区分リンクと重複する表示名は出さない
            if label not in seen_labels and label not in seg_labels:
                seen_labels.add(label)
                slug = "kyotenkoiwa" if (line == "磯電線・技輪ドーム線・拠点小岩ライン"
                                          and name in KY_STATIONS) else LINE_SLUGS[line]
                line_links.append(f'<a href="../line/{slug}.html" class="station-line-name line-{cls}">{esc(label)}</a>')
        types |= stop_types.get((line,name),set())
    reading = hyphenate_reading(name, (READINGS.get(name) or station_reading.get(name) or kana.get(name,""))\
        .replace("（読みは仮置き）", ""))
    reading_html = f'\n            <p class="station-reading">{esc(reading)}</p>' if reading else ''
    blocks_list = list(station_blocks.get(name, []))
    if name in PLATFORM_GUIDE_STATIONS and not any("のりば案内" in b for b in blocks_list):
        blocks_list.insert(0, platform_block(name))
    # 駅設備・周辺情報が欠けている駅は生成分で補う（手書き分は保持）
    if name in GENERATED_FACILITIES and not any("駅設備" in b for b in blocks_list):
        blocks_list.append(facility_block(name))
    if name in GENERATED_SURROUNDING and not any("周辺情報" in b for b in blocks_list):
        blocks_list.append(surrounding_block(name))
    if name in AUTO_STATION_SLUGS:
        if not any("駅設備" in b for b in blocks_list):
            blocks_list.append(auto_facility_block(name))
        if not any("周辺情報" in b for b in blocks_list):
            blocks_list.append(auto_surrounding_block(name))
    blocks_list = surrounding_additions(name, blocks_list)
    blocks = "\n".join(blocks_list)
    # パンくずの路線名は代表路線（黒崎系統は正式区分を優先）
    if seg_labels:
        primary_label = seg_labels[0]
        primary_slug = SEGMENT_PAGE_SLUGS[primary_label]
    elif lines and lines[0] == "中倉線":
        # 中央線／中倉線の分割に合わせる（境界駅の吉野は中倉線側を代表とする、仮置き）
        primary_label = "中倉線" if name in NAKAKURA_STATIONS else "中央線"
        primary_slug = "nakakura" if primary_label == "中倉線" else "chuo"
    elif lines:
        primary_label = display_name(lines[0])
        primary_slug = LINE_SLUGS.get(lines[0])
    else:
        primary_label = primary_slug = None
    crumb_items = [("ホーム", "../index.html"), ("路線・駅", "../route.html")]
    if primary_label:
        crumb_items.append((primary_label,
                            f"../line/{primary_slug}.html" if primary_slug else None))
    crumb_items.append((f"{name}駅", None))
    breadcrumb = breadcrumb_html(crumb_items)
    neighbor_nav = neighbor_nav_html(name)
    return HEADER.format(title=f"{name}駅｜路線・駅情報｜今急電鉄") + f"""
<section class="station-page">

{breadcrumb}
    <div class="station-hero{' station-hero--many-codes' if len(boxes) >= 5 else ''}">
{chr(10).join(boxes)}
        <div>
            <div class="station-line-links">
              {' '.join(line_links)}
            </div>
            <h2>{esc(name)}</h2>{reading_html}

            <div class="station-stop-types">
                {badges(types, name)}
            </div>
        </div>
    </div>

    <div class="station-action-buttons">
        <a href="../timetable.html?station={urllib.parse.quote(name)}">時刻表</a>
    </div>

{neighbor_nav}
{blocks}
</section>
""" + FOOTER

for name, slug in STATION_SLUGS.items():
    with open(os.path.join(SITE,"station",slug+"-sta.html"),"w",encoding="utf-8") as f:
        f.write(station_page(name))
print("station pages done")

# ---- route.html 更新（既存構成のまま路線・主要駅を全掲載） ----
route_path = os.path.join(SITE,"route.html")
route = open(route_path,encoding="utf-8").read()
# 「路線から探す」はピックアップ表示のみ（2026-12-17悠征指示:
# 高速線・黒崎小岩ライン・横倉スカイアクセス線・横倉空港線・赤倉都市線あたり。
# 全路線ページ自体は生成する）
ROUTE_PICKUP = [
    ("中央高速線", "chuo-kosoku", "CK", "ck"),
    ("今宮高速線", "imamiya-kosoku", "MK", "mk"),
    ("河津高速線・拠点高速線", "kawazu-kyoten-kosoku", None, "default"),
    ("黒崎小岩ライン", "kurosakikoiwa", "IK", "ik"),
    ("横倉スカイアクセス線", "yokokurakuko", "IS", "is"),
    ("横倉空港線", "yokokura-kuko-yokokura", "YK", "yk"),
    ("赤倉都市線", "akakura-toshisen", "AT", "at"),
]
buttons=[]
for line, slug, code, cls in ROUTE_PICKUP:
    span = f"<span>{esc(code)}</span>" if code else ""
    buttons.append(f'            <a href="line/{slug}.html" class="route-button route-{cls}">{span}{esc(line)}</a>')
route = re.sub(r'<div class="route-buttons">.*?</div>\s*</div>',
               '<div class="route-buttons">\n' + "\n".join(buttons) + '\n        </div>\n    </div>',
               route, count=1, flags=re.S)
major = ["新赤倉","第一拠点","有坂","松川橋","横倉空港","本小岩","東秋津","今宮","吉野","田原市","水谷","新熱川"]
rows=[]
for name in major:
    nums=[]; seen_nums=set()
    def _add_num(num):
        if num and num not in seen_nums:
            seen_nums.add(num)
            cls = {"NK":"ic"}.get(num.rsplit("-",1)[0], num.rsplit("-",1)[0].lower())
            nums.append(f'<span class="station-number number-{cls}">{esc(num)}</span>')
    for line in station_lines.get(name,[]):
        if line == "中倉線":
            for label in chuo_nakakura_labels(name):
                _add_num(numbers.get((label,name)))
        elif line == "黒崎小岩ライン":
            _add_num(numbers.get((line,name)))
            if name in AIRPORT_BRANCH:
                _add_num(numbers.get(("横倉スカイアクセス線",name)))
            for label in segment_names_for(name):
                _add_num(numbers.get((label,name)))
        else:
            _add_num(numbers.get((line,name)))
    def _labels(line):
        if line == "黒崎小岩ライン":
            return segment_names_for(name)
        if line == "中倉線":
            return chuo_nakakura_labels(name)
        return [display_name(line)]
    rows.append(f"""                <tr>
                    <td><div class="station-number-list">{' '.join(nums)}</div></td>
                    <td><a href="station/{STATION_SLUGS[name]}-sta.html">{esc(name)}</a></td>
                    <td>{esc('・'.join(dict.fromkeys(
                        l for line in station_lines.get(name,[]) for l in _labels(line))))}</td>
                </tr>""")
route = re.sub(r'(<div class="station-list">.*?<tbody>).*?(</tbody>)',
               r'\1\n' + "\n".join(rows) + r'\n            \2', route, count=1, flags=re.S)
# 駅名検索を有効化（駅ページがある駅のみ）
search_map = json.dumps({n:f"station/{s}-sta.html" for n,s in STATION_SLUGS.items()},ensure_ascii=False)
route = route.replace('<input type="text" placeholder="駅名を入力してください">',
                      '<input type="text" id="station-search-input" placeholder="駅名を入力してください">')
route = route.replace('<button type="button">検索</button>',
                      '<button type="button" id="station-search-button">検索</button>')
search_js = """
<script>
(function(){
  var MAP = __MAP__;
  function go(){
    var v = document.getElementById('station-search-input').value.trim().replace(/駅$/,'');
    if(MAP[v]){ location.href = MAP[v]; }
    else { location.href = 'timetable.html?station=' + encodeURIComponent(v); }
  }
  document.getElementById('station-search-button').addEventListener('click', go);
  document.getElementById('station-search-input').addEventListener('keydown', function(e){
    if(e.key === 'Enter') go();
  });
})();
</script>
</body>"""
if 'MAP =' in route:
    # 駅ページ追加に追随して検索マップを毎回更新する
    route = re.sub(r'var MAP = \{.*?\};', 'var MAP = ' + search_map + ';', route, count=1, flags=re.S)
elif 'station-search-button' in route:
    route = route.replace('</body>', search_js.replace('__MAP__', search_map), 1) \
        if '</body>' in route else route + search_js.replace('__MAP__', search_map)
open(route_path,"w",encoding="utf-8").write(route)
print("route.html done")

# 拠点小岩ライン正式ページは上で生成済み（パンくず・停車種別列なし）。
# 以下は旧下書き向けの後方互換パッチ（正式ページでは無操作）
draft_path = os.path.join(SITE, "line", "kyotenkoiwa.html")
if os.path.exists(draft_path):
    draft = open(draft_path, encoding="utf-8").read()
    orig_draft = draft
    if 'class="breadcrumb"' not in draft:
        crumb = breadcrumb_html([("ホーム", "../index.html"),
                                 ("路線・駅", "../route.html"), ("拠点小岩ライン", None)])
        draft = draft.replace('<section class="line-page">',
                              '<section class="line-page">\n\n' + crumb, 1)
    # 下書きページの停車種別列も他路線ページと同様に廃止（2026-12-17悠征指示）
    draft = draft.replace('                    <th>停車種別</th>\n', '')
    draft = re.sub(r'(</td>\s*)<td>-</td>(\s*<td>)', r'\1\2', draft)
    draft = draft.replace('駅数・路線延長・停車種別は未設定', '駅数・路線延長は未設定')
    if draft != orig_draft:
        open(draft_path, "w", encoding="utf-8").write(draft)
print("draft breadcrumb done")

# ---- CSS 追記（既存デザインに合わせた追加分のみ） ----
css_path = os.path.join(SITE,"style.css")
css = open(css_path,encoding="utf-8").read()
MARKER = "/* === 路線・駅ページ自動生成 2026-12-17 === */"
if MARKER not in css:
    css += """
""" + MARKER + """
.train-type.rapid{ background:#f97316; }
.train-type.limited-express{ background:#dc2626; }
.train-type.liner{ background:#38bdf8; }
.train-type.sleeper{ background:#3730a3; }
.line-header.route-default > span{
    display:flex; align-items:center; justify-content:center;
    width:70px; height:70px; background:#004A99; color:white;
    border-radius:8px; font-size:26px; font-weight:bold; flex-shrink:0;
}
.line-header.route-ck > span,.line-header.route-mk > span,
.line-header.route-iy > span,.line-header.route-ao > span{
    display:flex; align-items:center; justify-content:center;
    width:70px; height:70px; background:#004A99; color:white;
    border-radius:8px; font-size:26px; font-weight:bold; flex-shrink:0;
}
.number-ck,.number-mk,.number-iy,.number-ao{ border-color:#004A99; color:#004A99; }
.station-code-box.number-ms{ background:#00e007; }
.station-code-box.number-io{ background:#ff00dd; }
.line-note{ color:#666; font-size:14px; margin:0 0 16px; }
.table-scroll{ overflow-x:auto; }
.line-station-list table{ min-width:640px; }
.branch-divider td{ background:#eef4fb; font-weight:bold; color:#004A99; }
.station-hero{ flex-wrap:wrap; }
.station-line-links{ display:flex; flex-wrap:wrap; gap:6px 14px; }
@media (max-width: 768px){
    .line-summary{ grid-template-columns:1fr; }
    .station-hero{ padding:24px; }
    .station-action-buttons{ grid-template-columns:1fr; }
}
"""
    open(css_path,"w",encoding="utf-8").write(css)
print("css done")

# ---- CSS 追記2: パンくず・隣の駅ナビ（2026-12-17） ----
css = open(css_path,encoding="utf-8").read()
MARKER2 = "/* === パンくず・隣の駅ナビ 2026-12-17 === */"
if MARKER2 not in css:
    css += """
""" + MARKER2 + """
.breadcrumb{
    display:flex; flex-wrap:wrap; align-items:center; gap:4px 8px;
    font-size:14px; color:#666; margin:0 0 16px;
}
.breadcrumb a{ color:#004A99; text-decoration:none; }
.breadcrumb a:hover{ text-decoration:underline; }
.breadcrumb-sep{ color:#999; }
.station-neighbor-nav{
    background:white; padding:30px; border-radius:12px;
    margin-bottom:24px; box-shadow:0 5px 20px rgba(0,0,0,0.08);
}
.station-neighbor-nav h3{ margin-top:0; }
.neighbor-row{
    display:grid; grid-template-columns:180px 1fr; align-items:center;
    gap:8px 20px; padding:12px 0; border-top:1px solid #e5e9f0;
}
.neighbor-row:first-of-type{ border-top:none; }
.neighbor-line{
    color:#004A99; font-weight:bold; text-decoration:none; font-size:15px;
    overflow-wrap:anywhere;
}
.neighbor-line:hover{ text-decoration:underline; }
.neighbor-stations{
    display:grid; grid-template-columns:1fr auto 1fr; align-items:center;
    gap:8px; min-width:0;
}
.neighbor-prev{ text-align:left; min-width:0; overflow-wrap:anywhere; }
.neighbor-next{ text-align:right; min-width:0; overflow-wrap:anywhere; }
.neighbor-current{
    font-weight:bold; font-size:18px; text-align:center;
    background:#eef4fb; color:#004A99; border-radius:8px; padding:6px 14px;
    overflow-wrap:anywhere;
}
.neighbor-prev a,.neighbor-next a{ color:#333; text-decoration:none; }
.neighbor-prev a:hover,.neighbor-next a:hover{
    color:#004A99; text-decoration:underline;
}
.neighbor-arrow{ color:#004A99; font-weight:bold; margin:0 4px; }
.neighbor-kana{ display:block; font-size:12px; color:#888; }
.neighbor-next .neighbor-kana{ text-align:right; }
.neighbor-none{ color:#bbb; }
@media (max-width: 768px){
    .breadcrumb{ font-size:13px; }
    .station-neighbor-nav{ padding:20px; }
    .neighbor-row{ grid-template-columns:1fr; gap:6px; }
    .neighbor-current{ font-size:16px; padding:5px 10px; }
    .neighbor-prev,.neighbor-next{ font-size:14px; }
}
"""
    open(css_path,"w",encoding="utf-8").write(css)
print("css2 done")

# ---- CSS 追記3: 路線ページ駅一覧3列化（2026-12-17） ----
# 停車種別・営業キロ列の廃止に合わせ、駅番号と乗り換えの枠を広く取る。
# 旧CSSの min-width:640px は3列では不要（モバイルで横スクロールさせない）。
css = open(css_path,encoding="utf-8").read()
MARKER3 = "/* === 路線ページ駅一覧3列化 2026-12-17 === */"
if MARKER3 not in css:
    css += """
""" + MARKER3 + """
.line-station-list table{ min-width:0; table-layout:fixed; }
.line-station-list th.col-station-number,
.line-station-list td.col-station-number{ width:120px; }
.line-station-list th.col-station-name,
.line-station-list td.col-station-name{ width:34%; }
.line-station-list td{ overflow-wrap:anywhere; }
.line-station-list td.col-transfer{ line-height:1.7; }
@media (max-width: 768px){
    .line-station-list{ padding:20px; }
    .line-station-list th{ padding:10px 8px; }
    .line-station-list td{ padding:10px 8px; }
    .line-station-list th.col-station-number,
    .line-station-list td.col-station-number{ width:88px; }
    .line-station-list th.col-station-name,
    .line-station-list td.col-station-name{ width:38%; }
}
"""
    open(css_path,"w",encoding="utf-8").write(css)
print("css3 done")

# ---- CSS 追記4: 隣の駅ナビ コンパクト表示（2026-12-17） ----
# 路線数が多い駅（5路線以上: 第一拠点9・有坂6・新赤倉/東秋津5）用。
# 行の高さ・フォントを詰め、かな読みは横並びにして縦幅を抑える。
css = open(css_path,encoding="utf-8").read()
MARKER4 = "/* === 隣の駅ナビ コンパクト 2026-12-17 === */"
if MARKER4 not in css:
    css += """
""" + MARKER4 + """
.station-neighbor-nav--compact{ padding:20px 24px; }
.station-neighbor-nav--compact h3{ font-size:20px; margin-bottom:8px; }
.station-neighbor-nav--compact .neighbor-row{
    grid-template-columns:150px 1fr; gap:4px 16px; padding:6px 0;
}
.station-neighbor-nav--compact .neighbor-line{ font-size:13px; }
.station-neighbor-nav--compact .neighbor-prev,
.station-neighbor-nav--compact .neighbor-next{ font-size:14px; }
.station-neighbor-nav--compact .neighbor-current{
    font-size:14px; padding:3px 10px;
}
.station-neighbor-nav--compact .neighbor-kana{
    display:inline; font-size:11px; margin-left:6px;
}
@media (max-width: 768px){
    .station-neighbor-nav--compact{ padding:16px; }
    .station-neighbor-nav--compact .neighbor-row{
        grid-template-columns:1fr; gap:2px; padding:5px 0;
    }
    .station-neighbor-nav--compact .neighbor-prev,
    .station-neighbor-nav--compact .neighbor-next{ font-size:13px; }
    .station-neighbor-nav--compact .neighbor-current{
        font-size:13px; padding:2px 8px;
    }
}
"""
    open(css_path,"w",encoding="utf-8").write(css)
print("css4 done")

# ---- CSS 追記5: 駅ナンバリング新規コードの色（2026-12-17） ----
# 路線カラーが未確認のコードは仮置きの色。悠征が路線カラーを決めたら差し替える。
css = open(css_path,encoding="utf-8").read()
MARKER5 = "/* === 駅ナンバリング新規コード色（仮置き） 2026-12-17 === */"
if MARKER5 not in css:
    CODE_COLORS = {
        "at":"#e60012","yn":"#00a0a0","mz":"#00a9ce","aw":"#e87722","ki":"#6a4c93",
        "ws":"#c2185b","hh":"#1565c0","fs":"#2e7d32","hm":"#00838f","mh":"#558b2f",
        "ah":"#ad1457","ak":"#0277bd","sy":"#4527a0","kw":"#00897b","ks":"#7cb342",
        "kh":"#283593","tl":"#ef6c00","fl":"#039be5","kt":"#d84315","wk":"#b71c1c",
        "kk":"#004d40",
    }
    css += "\n" + MARKER5 + "\n"
    for c, color in CODE_COLORS.items():
        css += f".number-{c}{{ border-color:{color}; color:{color}; }}\n"
        css += f".route-{c} span{{ background:{color}; }}\n"
        css += (f".line-header.route-{c} > span{{ display:flex; align-items:center; "
                f"justify-content:center; width:70px; height:70px; background:{color}; "
                f"color:white; border-radius:8px; font-size:26px; font-weight:bold; "
                f"flex-shrink:0; }}\n")
        css += f".station-code-box.number-{c}{{ background:{color}; }}\n"
    # 番号ボックスが多い駅（第一拠点・有坂など5個以上）は小さくして縦幅を抑える
    css += """
.station-hero--many-codes{ gap:14px; }
.station-hero--many-codes .station-code-box{ width:64px; height:64px; }
.station-hero--many-codes .station-code-line{ font-size:19px; }
.station-hero--many-codes .station-code-number{ font-size:24px; margin-top:3px; }
@media (max-width: 768px){
    .station-hero--many-codes .station-code-box{ width:56px; height:56px; }
    .station-hero--many-codes .station-code-line{ font-size:16px; }
    .station-hero--many-codes .station-code-number{ font-size:20px; }
}
"""
    open(css_path,"w",encoding="utf-8").write(css)
print("css5 done")

# ---- CSS 追記6: ナンバリング追加決定コードの色（2026-12-17） ----
# IM（#004A99）・KY（#8e00d4）は既存CSSの色。MM・SS・OK・YKは路線カラー未確認のため仮置き。
css = open(css_path,encoding="utf-8").read()
MARKER6 = "/* === 駅ナンバリング追加コード色 2026-12-17 === */"
if MARKER6 not in css:
    CODE_COLORS6 = {
        "im":"#004A99","ky":"#8e00d4",
        "mm":"#6d4c41","ss":"#00838f","ok":"#33691e","yk":"#1565c0",
    }
    css += "\n" + MARKER6 + "\n"
    for c, color in CODE_COLORS6.items():
        css += f".number-{c}{{ border-color:{color}; color:{color}; }}\n"
        css += f".route-{c} span{{ background:{color}; }}\n"
        css += (f".line-header.route-{c} > span{{ display:flex; align-items:center; "
                f"justify-content:center; width:70px; height:70px; background:{color}; "
                f"color:white; border-radius:8px; font-size:26px; font-weight:bold; "
                f"flex-shrink:0; }}\n")
        css += f".station-code-box.number-{c}{{ background:{color}; }}\n"
    open(css_path,"w",encoding="utf-8").write(css)
print("css6 done")

# ---- CSS 追記7: デザインルール v88（design.md）2026-12-18 ----
# カラートークン・アイコン統一・コントラスト修正。詳細はサイト直下 design.md。
css = open(css_path,encoding="utf-8").read()
MARKER7 = "/* === デザインルール v88（design.md）2026-12-18 === */"
if MARKER7 not in css:
    css += "\n" + MARKER7 + """
:root{
    --color-primary:#004A99;
    --color-primary-2:#0066CC;
    --color-ink:#07111F;
    --color-ink-2:#10243E;
    --color-gold:#C9A24D;
    --color-gold-text:#8A6D1F;
    --color-bg:#F5F5F5;
    --color-surface:#FFFFFF;
    --color-text:#222222;
    --color-text-muted:#555555;
    --color-text-faint:#666666;
    --color-border:#DDDDDD;
    --color-cream:#F7F1E5;
}
body{ color:var(--color-text); line-height:1.7; }
img{ max-width:100%; }
a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible{
    outline:3px solid var(--color-primary-2); outline-offset:2px;
}
.pictogram{ display:inline-block; width:1.2em; height:1.2em; vertical-align:-0.2em; margin-right:0.35em; flex-shrink:0; }
.pictogram svg{ width:100%; height:100%; display:block; }
/* ナンバリングボックスは白文字が原則（.number-xxの文字色指定に負けないよう詳細度を上げる） */
.station-code-box[class*="number-"]{ color:#FFFFFF; }
/* 明るい路線カラーのバッジは濃紺文字（白文字だと4.5:1未満。design.md §5） */
.line-header.route-is > span, .line-header.route-io > span,
.line-header.route-ms > span, .line-header.route-yn > span,
.line-header.route-mz > span, .line-header.route-aw > span,
.line-header.route-mh > span, .line-header.route-ks > span,
.line-header.route-tl > span, .line-header.route-fl > span{
    color:var(--color-ink);
}
.station-code-box.number-is, .station-code-box.number-io,
.station-code-box.number-ms, .station-code-box.number-ic,
.station-code-box.number-yn, .station-code-box.number-mz,
.station-code-box.number-aw, .station-code-box.number-mh,
.station-code-box.number-ks, .station-code-box.number-tl,
.station-code-box.number-fl{
    color:var(--color-ink);
}
.station-line-name{ color:var(--color-text-faint); }
.seat.reserved, .select-train-button.disabled{ color:#E8E8E8; }
.room.reserved{ color:#E8E8E8; }
"""
    open(css_path,"w",encoding="utf-8").write(css)
print("css7 done")
