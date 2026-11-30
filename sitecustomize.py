"""让 CLI/脚本在 Windows 控制台（cp936）下也按 UTF-8 输出中文。

只在 Python 启动时自动导入，不改动任何业务行为；PowerShell 侧额外设置 PYTHONIOENCODING=utf-8。
"""
import sys
for stream_name in ("stdout", "stderr"):
    stream = getattr(sys, stream_name, None)
    if stream is not None and hasattr(stream, "reconfigure"):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
