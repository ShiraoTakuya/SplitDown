import os
import requests
import configparser
from urllib.parse import urlparse, parse_qs
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

# 保存先フォルダ名
SAVE_DIR = "downloads"

# ファイル名決定
def get_filename_from_url(url):
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    if "filename" in params:
        return params["filename"][0]
    basename = os.path.basename(parsed.path)
    if "?" in basename:
        basename = basename.split("?")[0]
    return basename if basename else "downloaded_file"

# ファイルサイズ取得
def get_file_size(url):
    head = requests.head(url, allow_redirects=True)
    if "Content-Length" in head.headers:
        return int(head.headers["Content-Length"])

    test = requests.get(url, headers={"Range": "bytes=0-0"}, stream=True)
    if test.status_code == 206 and "Content-Range" in test.headers:
        crange = test.headers["Content-Range"]
        size = int(crange.split("/")[-1])
        return size

    return None

# 部分ダウンロード
def download_chunk(url, start, end, filepath, desc, position):
    headers = {"Range": f"bytes={start}-{end}"}
    resp = requests.get(url, headers=headers, stream=True)
    if resp.status_code not in (200, 206):
        raise Exception(f"Failed to download range {start}-{end}")

    total = end - start + 1
    # filepath（downloads/ファイル名）に対して書き込み
    with open(filepath, "r+b") as f, tqdm(
        total=total, unit="B", unit_scale=True, desc=desc, position=position, leave=True
    ) as pbar:
        f.seek(start)
        for chunk in resp.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)
                pbar.update(len(chunk))

# メイン処理
def download_file(url, split_count):
    filename = get_filename_from_url(url)
    filesize = get_file_size(url)

    if filesize is None:
        print(f"Cannot determine file size for {url}")
        return

    # 保存先ディレクトリを作成
    os.makedirs(SAVE_DIR, exist_ok=True)
    # フルパス（downloads/filename）を生成
    filepath = os.path.join(SAVE_DIR, filename)

    print(f"Downloading {filename} to {SAVE_DIR}/ ({filesize} bytes, {split_count} parts)")

    # 空のファイルを作成
    with open(filepath, "wb") as f:
        f.truncate(filesize)

    ranges = []
    part_size = filesize // split_count
    for i in range(split_count):
        start = i * part_size
        end = filesize - 1 if i == split_count - 1 else (start + part_size - 1)
        ranges.append((start, end))

    with ThreadPoolExecutor(max_workers=split_count) as executor:
        futures = []
        for i, (start, end) in enumerate(ranges):
            desc = f"Part {i+1}"
            futures.append(
                executor.submit(download_chunk, url, start, end, filepath, desc, i)
            )
        for future in as_completed(futures):
            future.result()

# 設定読み込み
config = configparser.ConfigParser(strict=False, interpolation=None)
config.read("SET.INI", encoding="utf-8")
split_count = config.getint("SETTINGS", "split", fallback=4)

# リスト読み込み
if not os.path.exists("LIST.INI"):
    print("LIST.INI not found.")
else:
    with open("LIST.INI", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip()]

    for url in urls:
        try:
            download_file(url, split_count)
        except Exception as e:
            print(f"Error downloading {url}: {e}")