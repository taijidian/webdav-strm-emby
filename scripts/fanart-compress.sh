#!/bin/bash
# 背景图原图平均 879KB（多为 3840x2160），全量约 13G 磁盘不够。
# 压缩到宽 1280、q5（约 100-200KB），详情页背景足够。保留原 mtime 防 Emby 重下。
exec 9>/tmp/fanart-compress.lock
flock -n 9 || exit 0
find /opt/strm/emby-config/metadata -name 'fanart.jpg' -size +250k -mmin +2 -print0 |
while IFS= read -r -d '' f; do
  tmp="$f.tmp.jpg"
  if nice -n 10 ffmpeg -threads 1 -filter_threads 1 -v error -y -i "$f" -vf "scale='min(1280,iw)':-2" -q:v 5 -threads 1 "$tmp" 2>/dev/null; then
    touch -r "$f" "$tmp"
    mv "$tmp" "$f"
  else
    rm -f "$tmp"
  fi
done
