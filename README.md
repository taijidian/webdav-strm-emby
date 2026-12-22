# webdav-strm-emby

把第三方 WebDAV 影视库爬成 STRM 指针文件，挂到自建 Emby 免费版播放的工具集。
视频流经 302 重定向直连源站 CDN，不经过 VPS 中转。

## 架构

- `scripts/crawl.py` — 并发 PROPFIND 爬 WebDAV 目录树，镜像生成 `.strm` 文件
- `scripts/emby-intercept-proxy.py` — 拦截代理：爆米花（Filmly）等客户端坚持向服务器请求流端点时，
  用请求 token 查 Emby 条目 Path，带 WebDAV 凭据换 302 Location 直接返回客户端
- `scripts/redirect-proxy.py` — 简单的 `/r/<路径>` 302 重定向代理
- `scripts/rename-*.py` — 脏命名清洗链：规格词坏名、tmdb- 子文件夹、纯数字集号混入电影库、
  全角括号年份、分类/合集子文件夹展开等，全部幂等，可加入每日增量同步
- `scripts/nameparse.py` — guessit + anitopy 解析层（中文规则优先）
- `scripts/poster-fill.py` / `backdrop-*.py` — 海报/背景图补齐
- `scripts/sync.sh` — 每日增量：crawl → rename 链 → 逐库刷新
- `scripts/maintenance-guard.py` — 内存/磁盘护栏下的维护任务调度

另需一个 dnsmasq 容器把源站 CDN 域名解析到 127.0.0.1，让 Emby 媒体探测快速失败，
避免 PlaybackInfo 长时间等待（代价：条目无码率/编码信息）。

## 配置

凭据不进代码，运行时从本地文件读：

- `webdav.env`（600）：`WEBDAV_USER=` / `WEBDAV_PASS=`，crawl.py 里的
  `webdav.example.com` 换成你的 WebDAV 主机
- `emby-admin.txt`（600）：Emby 管理员账号密码（脚本里用户名占位 `admin`）
- 路径默认 `/opt/strm/`，按需改各脚本顶部常量

## 注意

- STRM 文件内嵌 WebDAV 账号密码，不要公开分享 STRM 库
- Emby 刮削内存吃紧，小内存机器建议给容器设 1.5G 上限、逐库刷新
- 仅供个人学习与自用，请遵守源站服务条款与当地法律

## License

MIT
