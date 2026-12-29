---
name: migrate-51cto-post
description: 把 51CTO 鸿蒙开发者社区（含其他外部站点）的旧博客迁移到本 Hexo 仓库。用户手动提供 md 正文与原始发布日期、并带有 !`https://dl-harmonyos.51cto.com/...` 形式的外链图片时调用。负责建文、改日期、下载图片到本地、把外链替换为站内路径、校验生成结果，并在成功后自动提交推送到 main 触发主站和国内镜像部署。
---

# 迁移 51CTO 博客文章

用户会手动把正文（markdown 片段）和原始发布日期贴过来，通常还夹着 51CTO 的图片外链。目标是在本仓库落地一篇可直接发布的文章，图片全部本地化。

与 `new-blog-post` 的区别：文章不是从零写的，而是**搬运**。正文一律照录，不改措辞、不润色、不补内容；只做格式、日期、链接和图片的规范化。

迁移成功（`hexo generate` 通过）后自动提交并推送到 `main`，由 GitHub Actions 部署 GitHub Pages 和国内 OSS 镜像，无需用户再下指令。

**前置判断**：仓库里已经有内容相同的文章时，本次**什么都不做**，见步骤 0。

## 前置

确认 Docker 开发容器已启动，未启动则：

```bash
docker compose up -d && docker compose ps
```

所有 hexo 命令都在容器内执行：`docker compose exec dev ...`，容器内仓库路径为 `/app`。

## 工作流程

### 0. 查重：仓库已有这篇文章就什么都不做

动手建文前，先确认这篇是否已经迁移过：

```bash
grep -rl "^title: <标题>" source/_posts/ || true
ls source/_posts | grep -i "<标题关键词>" || true
```

命中后读一遍命中的 md，对比用户粘贴的正文：

- 内容一致（只差链接是否规范化、有无 `博客原文链接` 引用等排版差异）→ **什么都不做**：不建文、不改日期、不改文件名、不下载图片、不 `hexo generate`、不提交、不推送。
- 只向用户回报命中的文件路径与现有 `date`，说明正文已完整存在，等用户明确要求（例如「改成原文发布日期」）再动手。

日期与文件名不同不算「不存在」——同一篇文章在仓库里只允许有一份，不得为了对齐发布日期而新建重复文章。

只有确认仓库里没有这篇（标题、H1、正文首段都对不上）才继续往下走。

### 1. 解析用户给的素材

从粘贴内容中提取：

| 字段 | 来源 | 处理方式 |
|------|------|----------|
| 标题 | 原文标题（或首行 H1） | 去掉「草稿」「转载」等后缀 |
| 发布日期 | 用户口述的「发布于 YYYY-M-D HH:mm」 | 转成 `YYYY/MM/DD HH:mm:ss`，**不要**用今天日期 |
| tags / categories | 原文主题 | 推断 2-3 个，不确定就问用户 |
| 正文 | 用户粘贴的 markdown | 原样保留 |
| 图片 | `!`URL`` 或裸外链 | 全部本地化，见步骤 3 |

### 2. 建文并修正 front matter

```bash
docker compose exec dev hexo new "<标题>"
```

`hexo new` 会用**当天日期**命名，需要改成原文发布日期：

```bash
docker compose exec dev mv "/app/source/_posts/<今天>-<标题>.md" "/app/source/_posts/<原文YYYYMMDD>-<标题>.md"
```

然后整体重写 front matter（heredoc 或编辑器均可），关键字段：

```yaml
---
title: <标题>
comments: true
typora-root-url: ..
date: <原文YYYY/MM/DD HH:mm:ss>
updated: <原文YYYY/MM/DD HH:mm:ss>
tags:
  - <tag1>
categories:
  - <分类>
---
```

注意脚手架的三个坑：`# {{ title }}` 必须替换为真实标题；日期要改成斜线格式；`tags:`/`categories:` 不能留空。

### 3. 下载图片并本地化

本仓库的图片约定是 **`source/images/<文章文件名去 .md>/`**，正文用站内绝对路径 `/images/<目录>/<文件名>` 引用。仓库虽然开了 `post_asset_folder: true`，但既有文章都不用 `_posts/<同名>/` 那套，迁移时保持一致。

```bash
# 1) 去掉 ?x-oss-process=image/resize,... 参数拿原图（实测 51CTO 原图比 820 宽更大）
mkdir -p /tmp/51cto_imgs
curl -sSL -o /tmp/51cto_imgs/board-1.png "https://dl-harmonyos.51cto.com/images/202403/xxxx.png"
curl -sSL -o /tmp/51cto_imgs/board-2.png "https://dl-harmonyos.51cto.com/images/202403/xxxx.png"
curl -sSL -o /tmp/51cto_imgs/wiring.png  "https://dl-harmonyos.51cto.com/images/202403/xxxx.png"

# 2) 确认真的是图片而不是错误页
file /tmp/51cto_imgs/*.png

# 3) 按语义命名后拷进仓库
mkdir -p "source/images/<原文YYYYMMDD>-<标题>"
cp /tmp/51cto_imgs/board-1.png "source/images/<原文YYYYMMDD>-<标题>/主控外观-1.png"
```

命名用中文语义名（`主控外观-1.png`、`项目接线图.png`），比 `image-2024...png` 更好维护；hexo 生成时会自动做 URL 编码，中文文件名没问题。

### 4. 清理正文里的图片残留

从 51CTO 复制出来的正文，图片常会变成三种残骸，逐一替换为真实图片：

| 残骸形态 | 处理 |
|----------|------|
| 一整行光秃秃的 alt 文本，如 `OpenHarmony获取北斗定位-鸿蒙开发者社区` | 删掉，换成 `![描述](/images/<目录>/<文件名>)` |
| 畸形语法 `!`https://...png`` | 取 URL 下载后改成标准 `![](/...)` |
| 图片在文中无位置线索 | 按上下文小标题就近插入，并在交付说明里指出 |

### 5. 结构与链接规范化

- 原文若每节都用 `#`，把小节降为 `##`，全文只保留一个 H1 文章标题。
- 「开发环境」这类罗列改成无序列表。
- 裸 URL 改成 `[url](url)` 可点击链接。
- 正文文字一个字都不改，包括错别字（如 `传感器器`、`UPD`、`URAT`）。发现后单独列出来问用户是否修正，不要擅自改。

### 6. 收尾与生成验证

```bash
# 容器内创建的文件属 root，必须改回宿主用户
docker compose exec dev chown 1000:1000 "/app/source/_posts/<...>.md"
docker compose exec dev chown -R 1000:1000 "/app/source/images/<目录>"

# hexo new 会自动建空的 _posts/<同名>/ 目录，迁移用不上，删掉
docker compose exec dev rmdir "/app/source/_posts/<原文YYYYMMDD>-<标题>" 2>/dev/null

# 生成验证
docker compose exec dev hexo generate
```

验证图片真的落地：`hexo generate` 的输出里应出现 `Generated: images/<目录>/<文件名>`，`public/<年>/<月>/<日>/<标题>/index.html` 里的 `img src` 应是 `/images/<URL编码后的目录>/<URL编码后的文件名>`。

生成通过后再清理 `/tmp` 里的临时图片。

### 7. 提交并推送

`hexo generate` 无报错、图片全部落地后，直接提交并推送，不需要再向用户确认。推送 `main` 会触发 `.github/workflows/pages.yml` 自动构建部署，所以这是迁移的最后一步。

**只暂存本篇新增的文件**，不要用 `git add -A`：工作区常有其他未提交的改动（其他文章、`agents.md` 等），一并提交会污染这次迁移。

```bash
git add "source/_posts/<原文YYYYMMDD>-<标题>.md" "source/images/<原文YYYYMMDD>-<标题>"
git status --short
```

确认暂存区里只有本篇文章和它的图片目录后，按 `.agents/rules/git-commit-message.md` 的格式提交（标题行 + 空行 + 编号正文）：

```bash
git commit -m "$(cat <<'EOF'
docs: 迁移 <原标题> 文章并本地化图片

1. 新增 source/_posts/<原文YYYYMMDD>-<标题>.md，front matter 使用原文发布日期 <原文YYYY/MM/DD HH:mm:ss>
2. 下载 <N> 张外链图片至 source/images/<目录>/，正文改用站内绝对路径
3. 规范化标题层级、列表与裸链接
EOF
)"
git push origin main
```

收尾时回报：commit 短哈希、推送后的分支状态（`git status` 应为 clean 或只剩与本次无关的改动），并按 [Hexo 管理技能第 3 节](../hexo-management/SKILL.md) 分别核验两站部署和文章访问结果。

**例外**：`hexo generate` 失败、或图片下载不完整时不要提交；用户在本次对话中明确说过「先别提交/别推送」时也不提交，改为在交付说明里列出待提交的文件。

## 已知问题

1. **Gitee 仓库可能拉不下来**：原文里的开源地址若是私有/受限仓库，`git clone` 会返回 `Unauthorized`，`WebFetch` 会是 403。不要重试，直接告诉用户图片和代码只能从原文页取。
2. **搜索引擎找不到原文**：51CTO 鸿蒙社区的老文章常搜不到，需要用户提供文章 URL 或直接粘贴带图片的版本。
3. **Docker 时区可能与宿主不同**：只有用 `hexo new` 默认日期时才会受影响；本流程使用原文日期，不受影响。
4. **不要用 `docker compose exec -T` 管道喂 `npm run newblog`**：readline 需要 TTY，会静默失败。用 `hexo new`。
5. **图片 URL 的查询串**：`?x-oss-process=image/resize,w_820,h_616` 只是 OSS 缩略图参数，去掉即得原图，优先用原图。
6. **不要 `git add -A`**：仓库工作区经常有其他未完成的文章或配置改动，全量暂存会把它们带进迁移提交。始终按路径只提交本篇 md 与 `source/images/<目录>/`。
7. **推送即部署**：`main` 分支的 push 会触发 GitHub Pages 和国内 OSS 镜像构建，推送前务必已通过 `hexo generate`；推错了用 `git revert` 生成新提交回滚，不要 `push --force`。
8. **重复迁移会造出重复页面**：同一篇文章常被多次粘贴过来（51CTO 的发布日期与本仓库 `date` 往往不同），没先查重就按新日期建文，站内会出现两篇正文近乎相同的文章。先按步骤 0 查重，命中就停手，不要为了对齐日期而新建。

## 交付说明

迁移完成后，向用户列出：

- 新文件路径与最终 front matter（日期、标签、分类）
- 下载了哪几张图、本地路径与原图尺寸
- 结构上做了哪些规范化（标题降级、列表化、链接可点击）
- 保留了哪些原文笔误，问是否修正
- 是否已通过 `hexo generate` 验证
- 提交与推送结果：commit 短哈希、推送到的分支，以及两个工作流的实际状态和文章链接
