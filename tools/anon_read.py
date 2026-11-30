# -*- coding: utf-8 -*-
"""匿名可读复核：不带任何凭证 GET 仓库主页、关键文件与 main HEAD，记录状态码。

网络不稳时 github.com 页面端经常连接超时，因此单独开启一步：
该步失败只记录不中断全流程（其余步骤必须全绿），最终结果以本步 RESULT=PASS/FAIL 为准。
"""
from __future__ import annotations

import sys

import requests

REPO = "liaoyuqing/clawhunt-2418-commission-rules"
API = f"https://api.github.com/repos/{REPO}"
FILES = [
    "README.md",
    "docs/commission-rules-handbook.md",
    "docs/commission-rules-handbook.pdf",
    "commission/calculator.py",
    "docs/checks/samples-steps.log",
    "docs/checks/ac-states.log",
]


def get(s: requests.Session, url: str, tries: int = 2, timeout: int = 12) -> tuple[int, int]:
    for _ in range(tries):
        try:
            r = s.get(url, timeout=timeout)
            return r.status_code, len(r.content)
        except Exception as exc:  # noqa: BLE001
            last = type(exc).__name__
    return -1, 0  # -1 表示网络异常（附异常名打印在日志里）


def main() -> int:
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0 delivery-check"})  # 不设置 Authorization

    code, n = get(s, f"https://github.com/{REPO}")
    print(f"page  GET https://github.com/{REPO} -> {code} bytes={n}")

    api_code, api_n = get(s, API)
    print(f"api   GET {API} -> {api_code} bytes={api_n}")
    private = None
    if api_code == 200:
        private = s.get(API, timeout=25).json().get("private")
        print(f"api   repo.private={private} public_repo={private is False}")

    file_ok = 0
    for f in FILES:
        c1, n1 = get(s, f"https://github.com/{REPO}/blob/main/{f}")
        c2, n2 = get(s, f"{API}/contents/{f}")
        if c1 == 200 or c2 == 200:
            file_ok += 1
        print(f"file  {f}: page={c1}({n1}B) api={c2}({n2}B)")

    head = ""
    c3, _ = get(s, f"{API}/commits/main")
    if c3 == 200:
        head = s.get(f"{API}/commits/main", timeout=25).json().get("sha", "")
        print(f"head  main HEAD {head[:7]}")

    ok = private is False and file_ok == len(FILES) and len(head) == 40
    print(f"files_anonymous_200={file_ok}/{len(FILES)} head_len={len(head)} private={private}")
    print("RESULT=" + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
