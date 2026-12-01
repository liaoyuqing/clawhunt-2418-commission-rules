# 提成规则表 · 文档与试算交付（订单 2418）

面向招商主管、业务员与财务的**提成规则表配置手册与计算口径说明**，外加一个可运行的试算器与 FastAPI 接口桩。所有金额以「分」存整数（100 分 = 1 元），比例用「万分比」整数（500 = 5%）。样例数据全部虚构，不含任何客户与个人信息。

## 交付物

| 交付物 | 路径 | 说明 |
| --- | --- | --- |
| 手册 Markdown | `docs/commission-rules-handbook.md` | 4 个一级章节（名词与口径 9 小节 / 配置流程 F1-F6 / 6 个样例 / FAQ 10 条） |
| 手册 PDF | `docs/commission-rules-handbook.pdf` | 由同一份 Markdown 渲染（reportlab + 中文字体），pypdf 读回页数 |
| 文档源 | `tools/docsrc.py` | Markdown 与 PDF 的唯一内容源，样例数字全部来自试算器实跑 |
| 试算器（纯函数 + CLI） | `commission/calculator.py`、`commission/cli.py` | `python -m commission.cli calc --all --steps` |
| 规则表模型与校验 | `commission/rules.py` | `RuleSet` / `RuleRow` / `DiscountTier`、`validate_ruleset`（E01-E14）、`select_version` |
| FastAPI 接口桩 | `commission/api_stub.py` | `POST /api/v1/commission/preview`，与 CLI 同函数同字段 |
| 样例数据 | `data/samples.json`、`data/rule_versions.json` | 7 个样例（6 个文档样例 + N07 边界样例）、2 个虚构规则版本 |
| mock 页面契约 | `data/mock_pages.json` | 6 个配置流程的页面路径与字段清单 |
| 测试 | `tests/test_calculator.py`、`tests/test_api.py` | pytest，32 个用例（含主协尾差断言） |
| 证据日志 | `docs/checks/` | 真实运行原始输出，含退出码 |

## 环境与安装

- Python 3.11+；依赖：`fastapi`、`uvicorn`、`pydantic`、`pytest`、`httpx`、`reportlab`、`pypdf`、`playwright`（仅截图需要）
- `pip install -r requirements.txt`
- 截图步骤需要 Chromium：`python -m playwright install chromium`
- 所有脚本都在仓库根目录执行；配置与密钥只从环境变量读取（例如数据库连接串 `COMMISSION_DB_URL`，本仓库的离线试算不需要它）

## 运行

```bash
# 1. 单测（32 个用例）
python -m pytest -q

# 2. 逐步计算（6 个文档样例 + N07，每步一行公式，单位分）
python -m commission.cli calc --all --steps

# 3. JSON 输出（API 契约同构，用于 AC2 比对）
python -m commission.cli calc --all --json

# 4. 只算单个样例
python -m commission.cli calc --case N04

# 5. 规则版本列表
python -m commission.cli versions

# 6. 接口预览（TestClient，不占用端口；真实部署用 uvicorn 启动同一 app）
python tools/api_preview.py

# 7. 逐字段比对 CLI 与接口（AC2 核心证据）
python tools/compare_cli_api.py

# 8. 重建手册 Markdown + PDF（同一源）
python tools/build_docs.py

# 9. 重新生成样例截图与流程截图（需要 playwright）
python tools/render_shots.py
python tools/render_mock_pages.py

# 10. 生成 docs/checks/ac-states.log（五列机器可读证据）
python tools/dump_ac_states.py
```

一键复跑全部：

```powershell
powershell -ExecutionPolicy Bypass -File docs/checks/repro.ps1
powershell -ExecutionPolicy Bypass -File docs/checks/repro.ps1 -Quick   # 跳过截图，只跑文档重建/试算/比对/单测
```

接口部署（真实端口）：

```bash
python -m uvicorn commission.api_stub:app --host <监听主机> --port <端口>
```

## 计算口径（实现位置对照）

| 口径 | 实现 |
| --- | --- |
| 计提基数 = 实收回款 - 押金 - 代收，下限 0 | `calculator.calculate` 第 1 步 |
| 按合同签约日选版本 | `rules.select_version` |
| 超额累进阶梯，逐档四舍五入 | `calculator.tier_breakdown` |
| 折扣系数（命中首个 tier） | `calculate` 第 3 步 |
| 单合同封顶 | `calculate` 第 4 步 |
| 主协分配，尾差归协谈（样例 N05 主谈四舍五入多 1 分由协谈吸收） | `calculator._split` |
| 退款按比例扣回 / 90 天内终止全额扣回 | `calculate` 第 6 步 |
| 取整 | `calculator.rule_half_up`（.5 进位，不用银行家舍入） |

## 样例（单位：分）

| 样例 | 场景 | 版本 | 应发 |
| --- | --- | --- | --- |
| N01 | 新签单档 | v1 | 500000 |
| N02 | 跨档 | v2 | 707000 |
| N03 | 折扣降系数 | v1 | 630000 |
| N04 | 触发封顶 | v1 | 1500000 |
| N05 | 主协分配尾差 | v2 | 200001 |
| N06 | 部分退款扣回 | v1 | 600000 |

## 与其他工单的对接点

- 接口桩 `POST /api/v1/commission/preview` 固定入参/出参（见 `tests/test_api.py`），CRM 与月结单工单直接按此契约对接；替换 `commission/store.py` 的 `load_versions` 为数据库读取即可接入真实规则表。
- 规则版本表 `commission_rule_version` 与阶梯行表 `commission_rule_row` 的字段名与 `RuleSet`/`RuleRow` 一一对应。
- 业务表统一字段 `id`、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at` 由平台基类提供，本仓库只给出规则模型的业务字段。

## 证据

`docs/checks/` 下每个日志都是真实运行的原始输出，末行为 `[exit code: N]`：

| 文件 | 内容 |
| --- | --- |
| `repro-summary.log` | 全部复跑步骤与退出码 |
| `build-docs.log` | Markdown/PDF 字节数、PDF 页数、章节一致性 |
| `samples-steps.log` | 7 个样例的逐步计算公式 |
| `samples.json` | CLI JSON 输出（AC2 比对左值） |
| `api-preview.log`、`api/*.json` | 接口预览输出（AC2 比对右值） |
| `compare-cli-vs-api.log` | 逐字段比对结果 |
| `pytest.log` | 单测结果 |
| `ac-states.log` | 五列机器可读状态（AC编号｜状态项｜期望值｜实测值｜证据文件） |
| `shots/*.png` | 6 张样例计算截图 + 6 张流程截图 |

## 许可

交付给平台审核与买方验收使用。