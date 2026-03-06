# DownloadManager — auto_dl.py

Otomatik HLS video indirici. Embed URL'sinden veya direkt m3u8 playlist'ten video segmentlerini paralel olarak indirir ve ffmpeg ile tek dosyaya birleştirir.

## Özellikler

- **Otomatik playlist çözümleme** — Master playlist'ten en yüksek kaliteyi seçer
- **Paralel indirme** — Çok thread'li indiriciyle hız optimize edilmiştir
- **Cookie desteği** — Chrome'dan otomatik cookie alır veya manuel cookie alır
- **Cloudflare bypass** — `cf_clearance` cookie ile Cloudflare korumalı siteleri destekler
- **Devam ettirme** — Yarım kalan indirmeleri segment bazında devam ettirir
- **ffmpeg entegrasyonu** — Segmentleri otomatik olarak birleştirir

## Kurulum

```bash
pip install requests browser-cookie3
```

> **Gereksinim:** Sistemde `ffmpeg` kurulu ve PATH'de bulunmalıdır.

## Kullanım

```bash
# Direkt m3u8 URL ile (cookie Chrome'dan otomatik alınır)
python auto_dl.py "https://cdn.example.com/hls/playlist.m3u8" --direct -o video.mp4

# Embed URL ile
python auto_dl.py "https://player.example.com/embed/12345" -o dizi.mp4 -t 16

# Manuel cookie ile
python auto_dl.py "https://cdn.example.com/hls/playlist.m3u8" --direct \
  --cookie "cf_clearance=xxx; session=yyy" -o video.mp4

# Farklı domain ve referer
python auto_dl.py "https://..." --direct \
  --domain "cdn.example.com" \
  --referer "https://www.example.com/" \
  -o video.mp4 -t 8
```

## Parametreler

| Parametre | Varsayılan | Açıklama |
|-----------|-----------|---------|
| `url` | — | Embed veya m3u8 URL'si |
| `-o, --output` | `output.mp4` | Çıktı dosya adı |
| `-t, --threads` | `8` | Paralel indirme thread sayısı |
| `--direct` | `false` | URL direkt m3u8 playlist'i işaret ediyor |
| `--cookie` | — | Manuel cookie string: `'isim=deger; ...'` |
| `--referer` | `https://www.dizibox.live/` | Referer header |
| `--domain` | `molystream.org` | Cookie domain (browser_cookie3 için) |
| `--keep-parts` | `false` | Geçici segment dosyalarını silme |

## Notlar

- Cookie expire olursa sitenin orijinal sayfasını Chrome'da açıp yeniledikten sonra tekrar çalıştırın
- `browser-cookie3` kurulu değilse `--cookie` parametresiyle manuel cookie verebilirsiniz
- `--threads` değerini artırmak indirme hızını iyileştirir ancak sunucu rate-limit uygulayabilir
