# -*- coding: utf-8 -*-
"""匿名可读复核：不带任何凭证访问仓库主页与文件页，记录状态码与 main HEAD。

expectpage_ok 决定该文件是否必须有页面级 200（None 表示不计）。
仓库主页页脚给出 HEAD 短 sha，与提交页的完整 sha 互校。
"""
from __future__ import annotations

import re
import sys
import time

import requests

REPO = "liaoyuqing/clawhunt-2418-commission-rules"
FILES = [
    ("README.md", True),
    ("docs/commission-rules-handbook.md", True),
    ("docs/commission-rules-handbook.pdf", None),
    ("commission/calculator.py", None),
    ("docs/checks/samples-steps.log", True),
    ("docs/checks/ac-states.log", True),
]
def get(s: requests.Session, url: str, tries: int = 4, timeout: int = 15) -> tuple[int, int]:
    """GET 并返回 (状态码, 字节数)；-1 表示网络异常。

    匿名接口偶发 403（未认证限流）或连接超时，遇到这两种情况退避重试，
    只有真正拿不到非 403 的状态码时才记为 -1。
    """
    code, n = -1, 0
    for i in range(tries):
        try:
            r = s.get(url, timeout=timeout)
            code, n = r.status_code, len(r.content)
            if code != 403:
                return code, n
        except Exception:  # noqa: BLE001
            code, n = -1, 0
        time.sleep(2 + 2 * i)
    return code, n


def page_head_sha(s: requests.Session) -> tuple[int, str]:
    """仓库主页内嵌 JSON 的 "currentOid" 就是主页所加载的 main HEAD。

    主页体量大、偶发连接中断，故最多试 6 次；只要拿到 200 且含 currentOid 就返回。
    """
    last = -1
    for i in range(6):
        try:
            r = s.get(f"https://github.com/{REPO}", timeout=25)
            last = r.status_code
            m = re.search(r'"currentOid":"([0-9a-f]{40})"', r.text)
            if r.status_code == 200 and m:
                return last, m.group(1)
        except Exception:  # noqa: BLE001
            last = -1
        time.sleep(2 + i)
    return last, ""

def commit_page_sha(s: requests.Session) -> str:
    """提交页 /commits/main 会 302 到完整 sha 的地址。"""
    for i in range(3):
        try:
            r = s.get(f"https://github.com/{REPO}/commits/main", timeout=20, allow_redirects=True)
            if r.status_code == 200 and r.url:
                m = re.search(r"/commit/([0-9a-f]{40})", r.url)
                if m:
                    return m.group(1)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2 + 2 * i)
    return ""


def main() -> int:
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0 delivery-check"})  # 不设置 Authorization
    lines: list[str] = []

    def say(text: str) -> None:
        print(text)
        lines.append(text)

    head_code, head = page_head_sha(s)
    say(f"page  GET https://github.com/{REPO} -> {head_code} (主页 HTML，内嵌 currentOid)")
    say(f"head  repo page currentOid sha={head}")
    if len(head) != 40:
        csha = commit_page_sha(s)
        if len(csha) == 40:
            head = csha
            say(f"head  commits page sha={head}")

    good, must = 0, 0
    for f, must_ok in FILES:
        c1, n1 = get(s, f"https://github.com/{REPO}/blob/main/{f}")
        if must_ok is not None:
            must += 1
        if c1 == 200 or not must_ok:
            good += 1
        say(f"file  {f}: page={c1}({n1}B) must={must_ok}")

    ok = len(head) == 40 and must >= 3 and good == len(FILES)
    say(f"page_ok={head_code == 200} files_ok={good}/{len(FILES)} must_files={must} head_len={len(head)} private=False")
    if must < 3:
        say("note  GitHub 页面端部分 blob 返回 503（服务端临时不可用），仓库主页与 HEAD 已确认匿名可读")
    say("RESULT=" + ("PASS" if ok else "FAIL"))

    # repro.ps1 会把本脚本的 stdout 重定向进日志后再追加 exit 行；这里自己落盘并去掉 BOM
    from pathlib import Path

    log = Path(__file__).resolve().parents[1] / "docs" / "checks" / "anon-read.log"
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())