"""Refresh a Speedtaier-compatible public iOS speed-test catalog without probing nodes."""
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.error import URLError

SOURCE = "https://down.cnspeedtest.cn:8043/TaierIOS/Config/serverlist_encrypt.json"
OUTPUT = Path(__file__).resolve().parent / "serverlist_decrypted.json"
LIMIT = 2 * 1024 * 1024
FIELDS = {"ip": "hostip", "port": "port", "name": "hostname",
          "p": "pname", "c": "location", "o": "oper"}


def download():
    # Use the standard TLS trust store. Never fall back to the Android directory.
    for attempt in range(3):
        try:
            with urllib.request.urlopen(SOURCE, timeout=25) as response:
                if response.status != 200 or response.geturl() != SOURCE:
                    raise ValueError("iOS 目录响应状态或下载地址异常")
                data = response.read(LIMIT + 1)
                if len(data) > LIMIT:
                    raise ValueError("目录文件超出大小限制")
                return data
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def parse_catalog(payload):
    raw = payload.strip()
    if not raw or len(raw) % 16 or not re.fullmatch(rb"[a-fA-F0-9]+", raw):
        raise ValueError("下载的文件不是完整的十六进制目录")
    key = os.environ.get("SERVERLIST_DES_KEY", "")
    if len(key.encode()) != 8:
        raise ValueError("请在 Actions Secrets 配置 8 字节 SERVERLIST_DES_KEY")
    # DES is the vendor's legacy file format. Authenticity relies on HTTPS.
    binary = shutil.which("openssl")
    if not binary:
        raise RuntimeError("找不到 OpenSSL")
    version = subprocess.check_output([binary, "version"])
    args = [binary, "enc", "-d", "-des-ecb", "-nosalt"]
    if re.match(rb"OpenSSL [34]\.", version):
        args.extend(["-provider", "legacy"])
    dec = subprocess.run(args + ["-K", key.encode().hex()],
                         input=bytes.fromhex(raw.decode("ascii")), capture_output=True)
    if dec.returncode:
        raise ValueError("iOS 目录解码失败，保留旧版")
    rows = json.loads(dec.stdout.decode("utf-8-sig"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("iOS 目录应为非空数组")
    result, ids = [], set()
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not set(FIELDS.values()) <= row.keys():
            raise ValueError(f"第 {i} 条记录缺少字段")
        node_id = row.get("hostid")
        if not isinstance(node_id, str) or not node_id.isdecimal() or node_id in ids:
            raise ValueError(f"第 {i} 条节点编号无效或重复")
        ids.add(node_id)
        result.append({k: row[v] for k, v in FIELDS.items()})
    return result


def index(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("节点库不是非空数组")
    out = {}
    endpoints = set()
    for i, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or set(row) != set(FIELDS) or
                any(not isinstance(v, str) or len(v) > 100 or not v.isprintable()
                    for v in row.values()) or
                any(not row[k].strip() for k in ("name", "p", "c"))):
            raise ValueError(f"第 {i} 条节点格式异常")
        address = ipaddress.IPv4Address(row["ip"])
        if not address.is_global or address.is_multicast or address.is_reserved:
            raise ValueError(f"第 {i} 条不是公网单播 IPv4")
        if not re.fullmatch(r"[1-9][0-9]{0,4}", row["port"]) or int(row["port"]) > 65535:
            raise ValueError(f"第 {i} 条端口无效")
        identity = tuple(row[k] for k in ("name", "p", "c", "o"))
        dest = (str(address), row["port"])
        if identity in out or dest in endpoints:
            raise ValueError(f"第 {i} 条节点或地址重复")
        out[identity] = dest
        endpoints.add(dest)
    return out


def update(rows, output=OUTPUT):
    old = index(json.loads(output.read_text(encoding="utf-8")))
    new = index(rows)
    added = len(new.keys() - old.keys())
    removed = len(old.keys() - new.keys())
    changed = sum(new[k] != old[k] for k in new.keys() & old.keys())
    stats = (f"共 {len(new)} 条，新增 {added}，移除 {removed}，"
             f"地址或端口变更 {changed}")
    if old == new:
        return "目录未变化，" + stats
    if 10 * (max(added, removed) + changed) > len(old):
        raise ValueError("单次变动超过 10%，暂停更新并保留旧版。" + stats)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        name = Path(scratch) / output.name
        name.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + "\n",
                        encoding="utf-8")
        if index(json.loads(name.read_text(encoding="utf-8"))) != new:
            raise ValueError("写入校验未通过")
        os.replace(name, output)
    return "目录已更新，" + stats


def main():
    try:
        result = update(parse_catalog(download()))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"更新失败，未发布新目录。{error}", file=sys.stderr)
        return 1
    print(result)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            print(result, file=f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
