"""ワールドのナビパネルが読む天気ファイルを作る。

VRChat のワールドは許可された場所(GitHub Pages など)からしか文字を読めないため、
Open-Meteo の予報をここで取ってきて、Udon で分解しやすいタブ区切りの文字にして置く。
地域の並びと名前はこのファイルが正になる。ワールド側は読んだ順にボタンへ並べるだけ。

出力の1行目:  #<TAB>更新時刻(UTC)
2行目以降:    名前, 既定印, UTCとの差(秒), 今日[天気, アイコン, 最高, 最低, 降水%], 明日[同じ],
              英語名, 韓国語名, 今日の天気(英), 今日の天気(韓), 明日の天気(英), 明日の天気(韓), 国(日本は jp)
既定印 "*" は、同じ時差の地域が複数あるときにどれを最初に見せるかの印。
訳の列は後ろに足している。前の列だけを読む古いワールドもそのまま動くようにするため。
"""

import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

# (表示名, 緯度, 経度, 既定印)  都道府県は県庁所在地の位置
REGIONS = [
    ("北海道", 43.06, 141.35, ""), ("青森", 40.82, 140.74, ""), ("岩手", 39.70, 141.15, ""),
    ("宮城", 38.27, 140.87, ""), ("秋田", 39.72, 140.10, ""), ("山形", 38.24, 140.36, ""),
    ("福島", 37.75, 140.47, ""), ("茨城", 36.34, 140.45, ""), ("栃木", 36.57, 139.88, ""),
    ("群馬", 36.39, 139.06, ""), ("埼玉", 35.86, 139.65, ""), ("千葉", 35.61, 140.12, ""),
    ("東京", 35.69, 139.69, "*"), ("神奈川", 35.45, 139.64, ""), ("新潟", 37.90, 139.02, ""),
    ("富山", 36.70, 137.21, ""), ("石川", 36.59, 136.63, ""), ("福井", 36.07, 136.22, ""),
    ("山梨", 35.66, 138.57, ""), ("長野", 36.65, 138.18, ""), ("岐阜", 35.39, 136.72, ""),
    ("静岡", 34.98, 138.38, ""), ("愛知", 35.18, 136.91, ""), ("三重", 34.73, 136.51, ""),
    ("滋賀", 35.00, 135.87, ""), ("京都", 35.02, 135.76, ""), ("大阪", 34.69, 135.52, ""),
    ("兵庫", 34.69, 135.18, ""), ("奈良", 34.69, 135.83, ""), ("和歌山", 34.23, 135.17, ""),
    ("鳥取", 35.50, 134.24, ""), ("島根", 35.47, 133.05, ""), ("岡山", 34.66, 133.93, ""),
    ("広島", 34.40, 132.46, ""), ("山口", 34.19, 131.47, ""), ("徳島", 34.07, 134.56, ""),
    ("香川", 34.34, 134.04, ""), ("愛媛", 33.84, 132.77, ""), ("高知", 33.56, 133.53, ""),
    ("福岡", 33.61, 130.42, ""), ("佐賀", 33.25, 130.30, ""), ("長崎", 32.74, 129.87, ""),
    ("熊本", 32.79, 130.74, ""), ("大分", 33.24, 131.61, ""), ("宮崎", 31.91, 131.42, ""),
    ("鹿児島", 31.56, 130.56, ""), ("沖縄", 26.21, 127.68, ""),
]

# 海外の都市。英語と韓国語の表示では、こちらを地域の一覧の先に出す
WORLD = [
    ("ソウル", 37.57, 126.98, ""), ("釜山", 35.18, 129.08, ""),
    ("台北", 25.03, 121.57, "*"), ("上海", 31.23, 121.47, ""), ("香港", 22.32, 114.17, ""),
    ("シンガポール", 1.29, 103.85, ""), ("バンコク", 13.76, 100.50, "*"),
    ("シドニー", -33.87, 151.21, "*"), ("ホノルル", 21.31, -157.86, "*"),
    ("ロサンゼルス", 34.05, -118.24, "*"), ("ニューヨーク", 40.71, -74.01, "*"),
    ("ロンドン", 51.51, -0.13, "*"), ("パリ", 48.86, 2.35, "*"),
]

JAPAN = REGIONS
REGIONS = JAPAN + WORLD

# 地名の英語と韓国語。キーは REGIONS の表示名
NAMES = {
    "北海道": ("Hokkaido", "홋카이도"), "青森": ("Aomori", "아오모리"), "岩手": ("Iwate", "이와테"),
    "宮城": ("Miyagi", "미야기"), "秋田": ("Akita", "아키타"), "山形": ("Yamagata", "야마가타"),
    "福島": ("Fukushima", "후쿠시마"), "茨城": ("Ibaraki", "이바라키"), "栃木": ("Tochigi", "도치기"),
    "群馬": ("Gunma", "군마"), "埼玉": ("Saitama", "사이타마"), "千葉": ("Chiba", "지바"),
    "東京": ("Tokyo", "도쿄"), "神奈川": ("Kanagawa", "가나가와"), "新潟": ("Niigata", "니가타"),
    "富山": ("Toyama", "도야마"), "石川": ("Ishikawa", "이시카와"), "福井": ("Fukui", "후쿠이"),
    "山梨": ("Yamanashi", "야마나시"), "長野": ("Nagano", "나가노"), "岐阜": ("Gifu", "기후"),
    "静岡": ("Shizuoka", "시즈오카"), "愛知": ("Aichi", "아이치"), "三重": ("Mie", "미에"),
    "滋賀": ("Shiga", "시가"), "京都": ("Kyoto", "교토"), "大阪": ("Osaka", "오사카"),
    "兵庫": ("Hyogo", "효고"), "奈良": ("Nara", "나라"), "和歌山": ("Wakayama", "와카야마"),
    "鳥取": ("Tottori", "돗토리"), "島根": ("Shimane", "시마네"), "岡山": ("Okayama", "오카야마"),
    "広島": ("Hiroshima", "히로시마"), "山口": ("Yamaguchi", "야마구치"), "徳島": ("Tokushima", "도쿠시마"),
    "香川": ("Kagawa", "가가와"), "愛媛": ("Ehime", "에히메"), "高知": ("Kochi", "고치"),
    "福岡": ("Fukuoka", "후쿠오카"), "佐賀": ("Saga", "사가"), "長崎": ("Nagasaki", "나가사키"),
    "熊本": ("Kumamoto", "구마모토"), "大分": ("Oita", "오이타"), "宮崎": ("Miyazaki", "미야자키"),
    "鹿児島": ("Kagoshima", "가고시마"), "沖縄": ("Okinawa", "오키나와"),
    "ソウル": ("Seoul", "서울"), "釜山": ("Busan", "부산"), "台北": ("Taipei", "타이베이"),
    "上海": ("Shanghai", "상하이"), "香港": ("Hong Kong", "홍콩"), "シンガポール": ("Singapore", "싱가포르"),
    "バンコク": ("Bangkok", "방콕"), "シドニー": ("Sydney", "시드니"), "ホノルル": ("Honolulu", "호놀룰루"),
    "ロサンゼルス": ("Los Angeles", "로스앤젤레스"), "ニューヨーク": ("New York", "뉴욕"),
    "ロンドン": ("London", "런던"), "パリ": ("Paris", "파리"),
}

# 天気の表示の英語と韓国語。キーは WEATHER の日本語
LABELS = {
    "快晴": ("Clear", "맑음"), "晴れ": ("Sunny", "맑음"), "晴れ時々くもり": ("Partly cloudy", "구름 조금"),
    "くもり": ("Cloudy", "흐림"), "霧": ("Fog", "안개"), "霧雨": ("Drizzle", "이슬비"),
    "小雨": ("Light rain", "약한 비"), "雨": ("Rain", "비"), "大雨": ("Heavy rain", "폭우"),
    "冷たい雨": ("Freezing rain", "어는 비"), "小雪": ("Light snow", "약한 눈"), "雪": ("Snow", "눈"),
    "大雪": ("Heavy snow", "폭설"), "にわか雨": ("Showers", "소나기"), "強いにわか雨": ("Heavy showers", "강한 소나기"),
    "にわか雪": ("Snow showers", "소낙눈"), "雷雨": ("Thunderstorm", "뇌우"), "-": ("-", "-"),
}

# WMO の天気コード -> (表示, アイコン)。アイコン名はワールド側のスプライトと揃える
WEATHER = {
    0: ("快晴", "sun"), 1: ("晴れ", "sun"), 2: ("晴れ時々くもり", "partly"), 3: ("くもり", "cloud"),
    45: ("霧", "cloud"), 48: ("霧", "cloud"),
    51: ("霧雨", "rain"), 53: ("霧雨", "rain"), 55: ("霧雨", "rain"), 56: ("霧雨", "rain"), 57: ("霧雨", "rain"),
    61: ("小雨", "rain"), 63: ("雨", "rain"), 65: ("大雨", "rain"), 66: ("冷たい雨", "rain"), 67: ("冷たい雨", "rain"),
    71: ("小雪", "snow"), 73: ("雪", "snow"), 75: ("大雪", "snow"), 77: ("雪", "snow"),
    80: ("にわか雨", "rain"), 81: ("にわか雨", "rain"), 82: ("強いにわか雨", "rain"),
    85: ("にわか雪", "snow"), 86: ("にわか雪", "snow"),
    95: ("雷雨", "thunder"), 96: ("雷雨", "thunder"), 99: ("雷雨", "thunder"),
}


def fetch():
    query = urllib.parse.urlencode({
        "latitude": ",".join(str(r[1]) for r in REGIONS),
        "longitude": ",".join(str(r[2]) for r in REGIONS),
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto",
        "forecast_days": 2,
    })
    with urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?" + query, timeout=60) as res:
        data = json.load(res)
    # 地点が1つだと配列ではなく単体で返る
    return data if isinstance(data, list) else [data]


def day(daily, i):
    code = daily["weather_code"][i]
    label, icon = WEATHER.get(code, ("-", "cloud"))
    tmax = daily["temperature_2m_max"][i]
    tmin = daily["temperature_2m_min"][i]
    pop = daily["precipitation_probability_max"][i]
    return [
        label, icon,
        "-" if tmax is None else str(round(tmax)),
        "-" if tmin is None else str(round(tmin)),
        "-" if pop is None else str(pop),
    ]


def main(out_path):
    results = fetch()
    if len(results) != len(REGIONS):
        sys.exit(f"地点数が合いません: {len(results)} / {len(REGIONS)}")

    lines = ["#\t" + datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")]
    for (name, lat, lon, flag), res in zip(REGIONS, results):
        daily = res["daily"]
        today, tomorrow = day(daily, 0), day(daily, 1)
        row = [name, flag, str(res["utc_offset_seconds"])] + today + tomorrow
        row += list(NAMES[name]) + list(LABELS[today[0]]) + list(LABELS[tomorrow[0]])
        row.append("jp" if (name, lat, lon, flag) in JAPAN else "")
        lines.append("\t".join(row))

    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{len(REGIONS)} 地点を書き出しました")


if __name__ == "__main__":
    main(sys.argv[1])
