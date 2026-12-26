import json
import csv
import unicodedata
from html import unescape
from pathlib import Path
from collections import defaultdict

# ===== 設定 =====
BASE_DIR = Path(__file__).resolve().parent

INPUT_TSV = BASE_DIR / "organize" / "chiatro_setlist_new.tsv"
SONGS_DIR = BASE_DIR / "data" / "songs"
ANOTHER_SONGS_DIR = BASE_DIR / "data" / "another_songs"
QUIZZES_DIR = BASE_DIR / "data" / "quizzes"
UNMATCHED_LOG = BASE_DIR / "data" / "unmatched_quizzes.tsv"

MAX_ARTISTS = 6

QUIZZES_DIR.mkdir(parents=True, exist_ok=True)

# ===== 正規化関数 =====
def normalize(text: str) -> str:
    if not text:
        return ""
    # HTMLエンティティ（&amp; など）を元の文字に戻してから比較する
    return unicodedata.normalize("NFKC", unescape(text)).lower().strip()

# ===== 楽曲インデックス構築 =====
# (song_normalized, artist_normalized) -> contentId
song_artist_index = {}

# 通常曲を先に登録し、別バージョンは通常曲にない組み合わせのみ補完する
for songs_dir, use_original in (
    (SONGS_DIR, False),
    (ANOTHER_SONGS_DIR, True),
):
    for path in songs_dir.glob("*.json"):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        # another_songs は自身の contentId ではなく元曲の original を使用
        content_id = data.get("original" if use_original else "contentId")
        if not content_id:
            continue

        song_names = set()
        song_names.add(data.get("song", ""))
        song_names.add(data.get("title", ""))
        for s in data.get("sub_song", []):
            song_names.add(s)

        artist_names = set()
        for a in data.get("artist", []):
            artist_names.add(a)
        for a in data.get("sub_artist", []):
            artist_names.add(a)

        for song in song_names:
            ns = normalize(song)
            if not ns:
                continue
            for artist in artist_names:
                na = normalize(artist)
                if not na:
                    continue

                key = (ns, na)
                if use_original:
                    song_artist_index.setdefault(key, content_id)
                else:
                    song_artist_index[key] = content_id

# ===== クイズデータ処理 =====
quizzes = {}
unmatched_logs = []

with open(INPUT_TSV, encoding="utf-8") as f:
    reader = csv.reader(f, delimiter="\t")

    for row_no, row in enumerate(reader, start=1):
        if not row:
            continue

        song_raw = row[1]
        song_n = normalize(song_raw)

        artists_raw = row[2:2 + MAX_ARTISTS]
        artists_n = [normalize(a) for a in artists_raw if a.strip()]

        idx = 2 + MAX_ARTISTS
        quiz_no = int(row[idx])
        group = row[idx + 1]
        date = row[idx + 2].replace("/", "-")

        answers_raw = row[idx + 3:]

        # --- contentId 検索（高速） ---
        content_id = None
        for a in artists_n:
            key = (song_n, a)
            if key in song_artist_index:
                content_id = song_artist_index[key]
                break

        if not content_id:
            unmatched_logs.append({
                "row": row_no,
                "song": song_raw,
                "artists": artists_raw
            })
            continue

        quiz_key = f"{quiz_no}{group}"

        if quiz_key not in quizzes:
            quizzes[quiz_key] = {
                "quiz_no": quiz_no,
                "group": group,
                "date": date,
                "songs": []
            }

        order = len(quizzes[quiz_key]["songs"]) + 1

        answers = []
        for i in range(0, len(answers_raw), 2):
            user = answers_raw[i].strip() if i < len(answers_raw) else ""
            result = answers_raw[i + 1].strip() if i + 1 < len(answers_raw) else ""
            
            if not user and not result:
                continue
            
            answers.append({
                "user": user,
                "result": result
            })

        quizzes[quiz_key]["songs"].append({
            "order": order,
            "contentId": content_id,
            "answers": answers
        })

# ===== JSON出力 =====
for key, data in quizzes.items():
    out_path = QUIZZES_DIR / f"quiz_{key}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ===== ログ出力 =====
with open(UNMATCHED_LOG, "w", encoding="utf-8", newline="") as f:
    if unmatched_logs:
        # ヘッダー
        headers = ["contentId", "song"] + [f"artist.{i}" for i in range(MAX_ARTISTS)]
        f.write("\t".join(headers) + "\n")

        for u in unmatched_logs:
            row = [str(u["row"]), u["song"]]
            artists = u["artists"][:MAX_ARTISTS]
            artists += [""] * (MAX_ARTISTS - len(artists))
            row.extend(artists)
            f.write("\t".join(row) + "\n")
    else:
        f.write("NO_UNMATCHED_QUIZZES\n")
