import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"


def fetch_text(url, timeout=8):
  req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
  with urllib.request.urlopen(req, timeout=timeout) as resp:
    return resp.read().decode("utf-8", errors="ignore"), resp.geturl()


def check_stream(url, depth=0):
  if depth > 3:
    return False
  try:
    content, final_url = fetch_text(url)
    if "#EXTM3U" not in content:
      return False
    lines = [
        line.strip()
        for line in content.splitlines()
        if line.strip() and not line.startswith("#")
    ]
    if not lines:
      return False
    if "#EXT-X-STREAM-INF" in content:
      next_url = urllib.parse.urljoin(final_url, lines[0])
      return check_stream(next_url, depth + 1)
    ts_url = urllib.parse.urljoin(final_url, lines[0])
    req = urllib.request.Request(
        ts_url, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-1024"}
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
      return resp.status in (200, 206) and len(resp.read(512)) > 0
  except Exception:
    return False


def parse_source(filepath):
  channels = []
  seen_urls = set()
  with open(filepath, "r", encoding="utf-8") as f:
    lines = [l.strip() for l in f if l.strip()]

  extinf = ""
  for line in lines:
    if line.startswith("#EXTM3U") or line.startswith("#EXT-X-"):
      continue
    if line.startswith("#EXTINF"):
      extinf = line
      continue
    if line.startswith("#"):
      continue

    if "," in line and not line.startswith(("http://", "https://")):
      name, url = line.split(",", 1)
      name, url = name.strip(), url.strip()
      extinf_line = f"#EXTINF:-1,{name}"
    else:
      url = line.strip()
      name = extinf.split(",")[-1].strip() if extinf else "未知频道"
      extinf_line = extinf if extinf else f"#EXTINF:-1,{name}"
    extinf = ""

    if url.startswith(("http://", "https://")) and url not in seen_urls:
      seen_urls.add(url)
      channels.append((extinf_line, name, url))
  return channels


def main():
  channels = parse_source("source.m3u")

  def verify(item):
    extinf, name, url = item
    start = time.time()
    ok = check_stream(url)
    cost = int((time.time() - start) * 1000)
    print(f"[{'OK' if ok else 'FAIL'}] {name} ({cost}ms)")
    return item if ok else None

  with ThreadPoolExecutor(max_workers=8) as pool:
    valid = [r for r in pool.map(verify, channels) if r]

  with open("live.m3u", "w", encoding="utf-8") as f_m3u, open(
      "live.txt", "w", encoding="utf-8"
  ) as f_txt:
    f_m3u.write("#EXTM3U\n")
    for extinf, name, url in valid:
      f_m3u.write(f"{extinf}\n{url}\n")
      f_txt.write(f"{name},{url}\n")


if __name__ == "__main__":
  main()
