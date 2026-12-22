#!/bin/bash
# 每日增量：重爬 WebDAV 生成新 STRM（只新增不删除），然后刷新 Emby 五库
cd /opt/strm
exec 9>/opt/strm/logs/sync.lock
flock -n 9 || exit 0
python3 -u crawl.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
python3 rename-full.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
python3 rename-badname.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
python3 rename-tmdb-series.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
python3 rename-spec-file.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
python3 rename-digit-episodes.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
python3 rename-bracket-folder.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
/opt/strm/venv/bin/python rename-parse.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
python3 rename-category-expand.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
python3 emby-refresh.py >> logs/crawl-$(date +%Y%m%d).log 2>&1
