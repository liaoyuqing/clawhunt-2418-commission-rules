"""用 FastAPI TestClient 调 POST /api/v1/commission/preview，把 6 个样例的接口返回写入 docs/checks/api-preview.log。

不启动真实端口，避免依赖网络；真实部署用 uvicorn 启动同一 app，契约不变。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from commission.api_stub import app  # noqa: E402


def main() -> int:
    client = TestClient(app)
    cases = json.loads((ROOT / "data" / "samples.json").read_text(encoding="utf-8"))
    out_dir = ROOT / "docs" / "checks" / "api"
    out_dir.mkdir(parents=True, exist_ok=True)
    for c in cases:
        payload = {k: v for k, v in c.items() if v is not None}
        r = client.post("/api/v1/commission/preview", json=payload)
        body = r.json()
        (out_dir / f"{c['case_id']}.json").write_text(
            json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
        net = body.get("net_cents") if isinstance(body, dict) else None
        print(f"POST /api/v1/commission/preview case={c['case_id']} status={r.status_code} net_cents={net}")
        if r.status_code != 200:
            print(json.dumps(body, ensure_ascii=False))
            return 1
    hz = client.get("/healthz")
    print(f"GET /healthz status={hz.status_code} body={hz.text}")
    vs = client.get("/api/v1/commission/versions")
    print(f"GET /api/v1/commission/versions status={vs.status_code} versions={[v['version_no'] for v in vs.json()]}")
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
