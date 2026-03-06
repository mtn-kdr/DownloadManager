#!/usr/bin/env python3
"""
auto_dl.py — Otomatik HLS indirici
Kullanım:
  python auto_dl.py "https://dbx.molystream.org/embed/27609-xxx/q/1" --direct -o dizi.mp4 -t 16
  python auto_dl.py "https://..." --direct --cookie "cf_clearance=xxx; session=yyy" -o dizi.mp4
"""

import sys, re, time, argparse, subprocess, threading, shutil, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

try:
    import requests
except ImportError:
    sys.exit("pip install requests")

G="\033[92m"; Y="\033[93m"; R="\033[91m"; C="\033[96m"; B="\033[1m"; X="\033[0m"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"

# ── Cookie alma ───────────────────────────────────────────────────────────────

def get_cookies_from_browser(domain):
    try:
        import browser_cookie3
        jar = browser_cookie3.chrome(domain_name=domain)
        cookies = {c.name: c.value for c in jar}
        if cookies:
            print(f"  {G}✔ Chrome'dan {len(cookies)} cookie alındı{X}")
            return cookies
    except ImportError:
        print(f"  {Y}browser_cookie3 kurulu değil: pip install browser-cookie3{X}")
    except Exception as e:
        print(f"  {Y}browser_cookie3 hatası: {e}{X}")
    return {}

# ── Playlist ──────────────────────────────────────────────────────────────────

def fetch_playlist(url, session):
    r = session.get(url, timeout=15)
    r.raise_for_status()
    content = r.text

    if "#EXT-X-STREAM-INF" in content:
        lines = content.splitlines()
        best_bw, best_url = 0, None
        for i, line in enumerate(lines):
            if "#EXT-X-STREAM-INF" in line:
                bw = int(re.search(r"BANDWIDTH=(\d+)", line).group(1)) if re.search(r"BANDWIDTH=(\d+)", line) else 0
                nxt = lines[i+1].strip() if i+1 < len(lines) else ""
                if nxt.startswith("http") and bw >= best_bw:
                    best_bw, best_url = bw, nxt
        if best_url:
            print(f"  En iyi kalite: {best_bw//1000} kbps")
            return fetch_playlist(best_url, session)

    segments = []
    duration = 0.0
    for line in content.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF:"):
            duration = float(line.split(":")[1].rstrip(","))
        elif line.startswith("http"):
            segments.append((line, duration))
            duration = 0.0
    return segments

# ── İndirme ───────────────────────────────────────────────────────────────────

def download_segment(session, url, out_path, retries=5):
    for attempt in range(retries):
        try:
            r = session.get(url, timeout=20, stream=True)
            r.raise_for_status()
            with open(out_path, "wb") as f:
                for chunk in r.iter_content(65536):
                    if chunk:
                        f.write(chunk)
            return True
        except Exception:
            if attempt == retries - 1:
                return False
            time.sleep(1.5 * (attempt + 1))
    return False

def download_all(segments, tmp_dir, threads, session):
    total = len(segments)
    counter = {"done": 0, "ok": 0}
    failed = []
    lock = threading.Lock()
    t0 = time.time()

    def worker(args_tuple):
        idx, url = args_tuple
        out = tmp_dir / f"seg_{idx:06d}.ts"
        if out.exists() and out.stat().st_size > 0:
            with lock:
                counter["done"] += 1
                counter["ok"] += 1
            return idx, True
        ok = download_segment(session, url, out)
        with lock:
            counter["done"] += 1
            if ok:
                counter["ok"] += 1
            d = counter["done"]
            elapsed = time.time() - t0
            speed = d / elapsed if elapsed else 1
            eta = (total - d) / speed
            pct = d / total * 100
            bar = "█" * int(pct/2) + "░" * (50-int(pct/2))
            status = G if ok else R
            print(f"\r  |{status}{bar}{X}| {pct:.1f}%  {counter['ok']}/{total} OK  ETA {int(eta//60)}:{int(eta%60):02d}  ", end="", flush=True)
        return idx, ok

    jobs = [(i, url) for i, (url, _) in enumerate(segments)]
    with ThreadPoolExecutor(max_workers=threads) as ex:
        for idx, ok in ex.map(worker, jobs):
            if not ok:
                failed.append(idx)

    print()
    return failed

def merge_with_ffmpeg(tmp_dir, total, output):
    # concat.txt'yi output ile aynı dizine yaz
    concat_file = Path(output).parent / "concat.txt"
    
    written = 0
    with open(concat_file, "w", encoding="utf-8") as f:
        for i in range(total):
            part = tmp_dir / f"seg_{i:06d}.ts"
            if part.exists() and part.stat().st_size > 0:
                # ffmpeg concat için forward slash ve escape
                safe = str(part.resolve()).replace("\\", "/").replace("'", "\\'")
                f.write(f"file '{safe}'\n")
                written += 1

    if written == 0:
        print(f"{R}Birleştirilecek segment yok!{X}")
        return False

    print(f"\n{C}ffmpeg ile birleştiriliyor ({written} segment)...{X}")
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(output)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)

    concat_file.unlink(missing_ok=True)

    if result.returncode == 0:
        size = Path(output).stat().st_size / 1024 / 1024
        print(f"{G}✔ Tamamlandı:{X} {output}  ({size:.1f} MB)")
        return True
    else:
        print(f"{R}ffmpeg hatası:{X}\n{result.stderr[-1500:]}")
        return False

# ── Ana akış ──────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="Otomatik HLS indirici")
    p.add_argument("url",             help="Embed veya m3u8 URL'si")
    p.add_argument("-o", "--output",  default="output.mp4")
    p.add_argument("-t", "--threads", type=int, default=8)
    p.add_argument("--direct",        action="store_true", help="URL direkt m3u8 playlist")
    p.add_argument("--cookie",        default="", help="Manuel cookie: 'cf_clearance=xxx; session=yyy'")
    p.add_argument("--referer",       default="https://www.dizibox.live/")
    p.add_argument("--domain",        default="molystream.org")
    p.add_argument("--keep-parts",    action="store_true")
    args = p.parse_args()

    print(f"\n{B}auto_dl.py{X}")

    # Session
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Referer": args.referer})

    # Cookie
    if args.cookie:
        print(f"  Manuel cookie kullanılıyor.")
        for part in args.cookie.split(";"):
            part = part.strip()
            if "=" in part:
                k, _, v = part.partition("=")
                session.cookies.set(k.strip(), v.strip(), domain=args.domain)
    else:
        print(f"\n{B}Chrome cookie alınıyor ({args.domain})...{X}")
        cookies = get_cookies_from_browser(args.domain)
        if not cookies:
            print(f"\n{R}Cookie alınamadı!{X}")
            print(f"Çözüm 1: pip install browser-cookie3")
            print(f"Çözüm 2: --cookie 'cf_clearance=xxx'")
            sys.exit(1)
        for k, v in cookies.items():
            session.cookies.set(k, v, domain=args.domain)
        if "cf_clearance" not in cookies:
            print(f"  {Y}⚠ cf_clearance yok — Cloudflare sorunu olabilir{X}")

    # Test isteği — cookie çalışıyor mu?
    print(f"\n{C}Bağlantı test ediliyor...{X}")
    try:
        test = session.get(args.url, timeout=10)
        print(f"  HTTP {test.status_code}", end="")
        if test.status_code == 200:
            print(f" {G}✔{X}")
        elif test.status_code in (403, 404):
            print(f" {R}✘ — Cookie geçersiz veya expire olmuş{X}")
            print(f"  Chrome'da {args.domain} adresine git, sayfayı yenile, tekrar dene.")
            sys.exit(1)
        else:
            print()
    except Exception as e:
        print(f"  {R}Bağlantı hatası: {e}{X}")
        sys.exit(1)

    # Playlist
    print(f"\n{C}Playlist çekiliyor...{X}")
    try:
        segments = fetch_playlist(args.url, session)
    except Exception as e:
        print(f"  {R}Playlist alınamadı: {e}{X}")
        sys.exit(1)

    if not segments:
        print(f"  {R}Segment bulunamadı!{X}")
        sys.exit(1)

    total = len(segments)
    total_dur = sum(d for _, d in segments)
    print(f"  {G}✔ {total} segment  |  {int(total_dur//60)}:{int(total_dur%60):02d} süre{X}")

    # Geçici klasör — output ile aynı dizinde
    out_path = Path(args.output).resolve()
    tmp_dir = out_path.parent / (out_path.stem + "_parts")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # İndir
    print(f"\n{B}İndiriliyor ({args.threads} thread)...{X}")
    failed = download_all(segments, tmp_dir, args.threads, session)

    ok_count = total - len(failed)
    if len(failed) == total:
        print(f"{R}Hiçbir segment indirilemedi!{X}")
        print(f"Cookie expire olmuş olabilir. Chrome'da siteyi aç, tekrar dene.")
        sys.exit(1)
    elif failed:
        print(f"{Y}⚠ {len(failed)} segment başarısız, {ok_count} segment tamam.{X}")
    else:
        print(f"{G}✔ Tüm {total} segment indirildi!{X}")

    # Birleştir
    ok = merge_with_ffmpeg(tmp_dir, total, out_path)

    if ok and not args.keep_parts:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        print("  Geçici dosyalar temizlendi.")

if __name__ == "__main__":
    main()