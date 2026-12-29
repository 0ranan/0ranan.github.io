---
name: hexo-management
description: 在 Docker 容器中管理 Hexo 博客的完整生命周期操作。用于预览、生成、测试博客，以及部署或重试 GitHub Pages 主站和阿里云 OSS 国内镜像。覆盖 hexo server（预览）、hexo generate（生成）、hexo deploy（部署）、hexo clean（清理）等核心操作。
---

# Hexo 博客管理

通过 Docker Compose 开发环境管理 Hexo 博客的预览、生成、部署和测试操作。本地 Hexo 命令在容器内执行。Git 和 GitHub CLI 在宿主机仓库根目录运行，仅检查或重跑远端工作流时无需启动 Docker。

## 前置条件

确认 Docker 开发容器已启动：

```bash
docker compose ps
```

若未启动，先拉起容器：

```bash
docker compose up -d && docker compose ps
```

容器名：`myblog-dev`，工作目录：`/app`。

### Docker 操作异常处理

**以下情况必须暂停操作并通知用户，由用户人工确认后决定下一步：**

| 异常类型 | 触发条件 | 处理方式 |
|----------|----------|----------|
| 镜像拉取失败 | `docker compose pull` 或 `up` 时出现 `pull access denied`、`not found`、网络超时 | 告知用户具体错误信息，询问是否切换镜像源或检查网络 |
| 镜像构建失败 | `docker compose build` 出现非零退出码 | 展示构建日志中的错误行，请用户检查 `Dockerfile` 或网络 |
| 容器启动失败 | `docker compose up` 后 `docker compose ps` 显示 `Exit` 或 `Restarting` | 展示 `docker compose logs --tail=30` 的日志，请用户排查 |
| 端口冲突 | 启动预览时提示 `address already in use` | 告知用户端口 4000 被占用，询问是否先停止占用进程 |
| 权限异常 | 操作报 `Permission denied` | 告知用户具体文件/目录和权限信息，询问是否调整权限 |

**规则：**
- 遇到以上任一异常，**必须停止当前操作流程**，向用户报告错误信息
- **禁止自动重试**构建、拉取、启动等 Docker 操作
- **禁止在异常状态下继续执行后续步骤**
- 等待用户确认并给出明确指令后，再继续操作

## 操作一览

| 操作 | 命令 | 说明 |
|------|------|------|
| 预览 | `hexo server` | 启动本地开发服务器，端口 4000 |
| 生成 | `hexo generate` | 生成静态文件到 `public/` 目录 |
| 部署 | `git push` | 推送 main 同时部署主站和国内镜像，单独更新镜像见第 3 节 |
| 清理 | `hexo clean` | 清除缓存（`db.json`）和 `public/` 目录 |

---

## 1. 预览博客

### 1.1 启动预览服务器

```bash
docker compose exec -d dev npx hexo server -p 4000
```

> `-d` 让服务器在后台运行，不阻塞终端。

验证是否启动成功：

```bash
docker compose exec dev curl -s http://localhost:4000/health 2>/dev/null || curl -s -o /dev/null -w "%{http_code}" http://localhost:4000/
```

返回 200 即表示成功。

### 1.2 停止预览服务器

```bash
docker compose exec dev pkill -f "hexo server"
```

### 1.3 预览时注意事项

- 端口 4000 已通过 `compose.yaml` 映射到宿主机，可直接浏览器访问 `http://localhost:4000/`
- 修改 Markdown 源文件后 Hexo 会**自动重新生成**，刷新浏览器即可看到更新
- 若修改了 `_config.yml` 或主题文件，需重启 `hexo server` 才能生效
- 若端口被占用，先执行停止命令再重新启动

---

## 2. 生成静态文件

### 2.1 标准生成

```bash
docker compose exec dev npx hexo generate
```

生成完成后，静态文件输出到 `public/` 目录（容器内路径：`/app/public/`）。

### 2.2 清理后生成（推荐在部署前使用）

```bash
docker compose exec dev npx hexo clean && docker compose exec dev npx hexo generate
```

先清除缓存再生成，避免旧数据残留导致的问题。

### 2.3 生成时的常见错误

| 错误现象 | 可能原因 | 解决方案 |
|----------|----------|----------|
| 生成卡住不动 | 文章 Front-matter 格式错误 | 检查最近修改的文章 YAML 头是否有语法问题 |
| `<% ... %>` 渲染异常 | EJS 模板语法错误 | 检查主题 `layout/` 目录下最近修改的 `.ejs` 文件 |
| 图片 404 | 图片路径引用错误 | 确认图片路径与 `typora-root-url` 配置一致 |

---

## 3. 部署博客

### 3.1 部署方式

推送 `main` 会独立触发两个工作流。主站由 `.github/workflows/pages.yml` 发布到 https://0ranan.github.io/ 。国内镜像由 `.github/workflows/oss.yml` 使用 `_config.yml,_config.oss.yml` 构建，再由 `script/deploy_oss.py` 将 `public/` 增量上传到上海的博客专用桶。镜像地址以 `_config.oss.yml` 的 `url` 为准，目前为 http://blog.xinmiao.net.cn/ 。

### 3.1 选择部署范围

- **双站发布**。在容器内执行第 4.1 节的构建测试。检查 `git status --short`、待推送提交和暂存差异，只按明确路径暂存本次发布文件。按仓库提交规范提交后执行 `git push origin main`，无需再手动触发镜像。
- **仅更新镜像**。先核对远端 `main` 的版本，执行 `gh workflow run oss.yml --ref main`。这会重新发布远端整站，不包含本地未推送的改动。如果目标文章尚未推送，或用户要求只将新内容发到主站，先说明推送会同时更新两站，保持用户指定的发布范围。
- **重试失败部署**。先确认目标提交仍是远端 `main` 最新版本，避免旧版本覆盖新站。仅对失败的工作流执行 `gh run rerun <运行ID> --failed`。构建产物过期时可重新触发镜像工作流。权限错误先排查授权，不反复重试。

### 3.2 验证与安全

- 用 `gh run list --commit <完整提交SHA> --json databaseId,workflowName,event,status,conclusion,url` 区分两站和触发事件，按运行 ID 执行 `gh run watch <运行ID> --exit-status`。分别报告结果和链接。
- 用 HTTP GET 核验目标站首页、实际文章路径和静态资源，检查响应内容。OSS 根路径的 HEAD 可能返回 403。上传脚本不会删除旧对象，文章改名、撤稿或回滚后要单独检查旧 URL，未经授权不清桶或删除对象。
- 部署凭据由 GitHub 的 `blog-oss` 环境仅在上传步骤注入。专用身份只需列举博客桶和写入对象。排障只检查环境限制、Secret 名称和权限，不打印密钥或完整环境，不将凭据、证书私钥、账号标识、本机凭据路径或未脱敏日志写入仓库。常规部署不修改 DNS、证书、桶策略或其他站点。

### 3.3 查看部署状态

推送后访问 GitHub 仓库的 Actions 页面查看构建进度：
- 仓库地址：`https://github.com/0ranan/0ranan.github.io/actions`
- 主站和镜像地址见本节开头，按本次发布范围分别验证。

### 3.4 部署失败排查

| 常见错误 | 排查方向 |
|----------|----------|
| `pages build and deployment` 失败 | 查看 Actions 日志，通常是 `hexo generate` 阶段报错 |
| 部署成功但页面无更新 | 检查浏览器缓存，或等待几分钟（GitHub Pages 有分发延迟） |
| 主题样式丢失 | 检查 `_config.yml` 中 `url` 和 `root` 配置是否正确 |

---

## 4. 测试博客

### 4.1 构建测试

验证项目能否正常生成静态文件：

```bash
docker compose exec dev npx hexo clean && docker compose exec dev npx hexo generate
```

检查生成输出中是否有 `ERROR` 或 `WARN` 信息。

验证生成的静态文件：

```bash
# 检查 public/ 目录是否生成
docker compose exec dev ls /app/public/

# 检查首页是否正常
docker compose exec dev cat /app/public/index.html | head -20
```

### 4.2 链接有效性测试

启动预览服务器后，用 curl 验证关键页面：

```bash
# 启动预览服务器
docker compose exec -d dev npx hexo server -p 4000
sleep 3

# 验证首页
curl -s -o /dev/null -w "首页: %{http_code}\n" http://localhost:4000/

# 验证标签页
curl -s -o /dev/null -w "标签: %{http_code}\n" http://localhost:4000/tags/

# 验证关于页
curl -s -o /dev/null -w "关于: %{http_code}\n" http://localhost:4000/about/

# 验证归档页
curl -s -o /dev/null -w "归档: %{http_code}\n" http://localhost:4000/archive/
```

以上四个页面应全部返回 200。

### 4.3 内容完整性测试

检查最近生成的文章页面是否正常：

```bash
# 列出最新文章的链接
curl -s http://localhost:4000/ | grep -o 'href="[^"]*"' | grep '/2026/' | head -5

# 逐个检查返回状态
curl -s -o /dev/null -w "%{http_code} %{url_effective}\n" http://localhost:4000/2026/07/10/K8S-概念笔记/
```

### 4.4 测试后清理

```bash
docker compose exec dev pkill -f "hexo server"
```

---

## 操作决策树

当用户提出需求时，按以下流程判断该执行什么操作：

```
用户说"预览" / "看看效果"
  → 执行「预览博客」：启动 hexo server，返回预览地址

用户说"生成" / "构建"
  → 执行「生成静态文件」：hexo clean && hexo generate

用户说"部署" / "发布" / "上线"
  → 执行「部署博客」完整流程：先区分双站发布、仅更新镜像和失败重试

用户说"测试" / "检查"
  → 执行「测试博客」：构建测试 + 链接检查

用户说"清理" / "清除缓存"
  → 执行 hexo clean
```

---

## 注意事项

1. **所有 Hexo 命令必须在 Docker 容器内执行**：通过 `docker compose exec dev` 前缀运行，不要在宿主机直接运行 hexo。
2. **容器工作目录**：Docker 内项目路径为 `/app`，与宿主机通过 bind mount 同步，文件修改即时生效。
3. **权限问题**：若容器内创建了新文件，在宿主机上可能显示为 `nobody:nogroup`，需要时执行 `docker compose exec dev chown 1000:1000 <文件路径>` 修复。
4. **端口占用**：预览服务器使用 4000 端口，若冲突先执行停止命令。
5. **Git 提交规范**：提交信息必须遵循 `.agents/rules/git-commit-message.md` 中的格式。
6. **构建前清理**：本地重新构建前执行 `hexo clean` 避免缓存问题导致生成内容不更新。

## 项目信息

- 博客标题："刘张豪-博客"，作者："刘张豪"
- 主题：`hexo-theme-aircloud-master`
- 站点 URL：`https://0ranan.github.io/`
- Docker 容器名：`myblog-dev`，服务名：`dev`
- GitHub Actions 工作流：`.github/workflows/pages.yml`、`.github/workflows/oss.yml`
- Git 提交规范：`.agents/rules/git-commit-message.md`
