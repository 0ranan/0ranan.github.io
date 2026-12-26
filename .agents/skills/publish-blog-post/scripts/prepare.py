"""将一篇 Hexo 文章导出为本地分发预览，依赖 PyYAML。"""
import argparse
import json
import re
from pathlib import Path

import yaml


def prepare(source, directory):
    raw = source.read_text(encoding="utf-8-sig")
    parts = re.split(r"^---[ \t]*$", raw, maxsplit=2, flags=re.M)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError("未找到完整的 Hexo YAML 头部")
    meta = yaml.safe_load(parts[1])
    title = meta.get("title") if isinstance(meta, dict) else None
    if not isinstance(title, str) or not title.strip() or len(title.splitlines()) != 1:
        raise ValueError("需要单行文章标题")
    title = title.strip()
    body = parts[2].strip("\n")
    first, _, rest = body.partition("\n")
    if first.strip() == "# " + title:
        body = rest.lstrip("\n")
    if not body.strip():
        raise ValueError("文章正文为空")
    checks = []
    for number, line in enumerate(body.splitlines(), 1):
        if re.search(r"!\[|<img\b|{%|<!--\s*more|\]\((?!https?://|#)", line, re.I):
            checks.append(number)
    output = directory / "article.md"
    with output.open("x", encoding="utf-8") as file:
        file.write("# " + title + "\n\n" + body + "\n")
    return {"标题": title, "预览文件": str(output), "预览需检查行号": [n + 2 for n in checks],
            "未发布标记": meta.get("published") is False or meta.get("draft") is True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("directory", type=Path, help="已有的临时目录")
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.directory), ensure_ascii=False))
