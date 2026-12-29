"""增量同步 Hexo 输出到博客专用桶，保留非本站管理的对象。"""
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import oss2

auth = oss2.Auth(os.environ["OSS_ACCESS_KEY_ID"], os.environ["OSS_ACCESS_KEY_SECRET"])
bucket = oss2.Bucket(auth, "https://oss-cn-shanghai.aliyuncs.com", "ranan-blog")
root = Path("public")
if not (root / "index.html").stat().st_size:
    raise RuntimeError("首页为空，停止部署")

remote = {obj.key: obj.etag.strip('"').lower() for obj in oss2.ObjectIterator(bucket)}
files = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}


def upload(key):
    path = files[key]
    digest = hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()
    if remote.get(key) != digest:
        result = bucket.put_object_from_file(key, str(path))
        if result.etag.strip('"').lower() != digest:
            raise RuntimeError(f"上传校验失败 {key}")


with ThreadPoolExecutor(max_workers=8) as pool:
    for html in (False, True):
        list(pool.map(upload, (k for k in files if k.endswith(".html") == html and k != "index.html")))
upload("index.html")
print(f"已核对 {len(files)} 个文件")
