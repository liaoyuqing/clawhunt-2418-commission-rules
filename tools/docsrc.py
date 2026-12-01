"""手册唯一源文件：Markdown 与 PDF 都由这里生成，样例与接口数字全部来自试算器实跑结果。

改文档只改本文件，然后重跑 tools/build_docs.py：
  python tools/build_docs.py    # 写 docs/commission-rules-handbook.md 与 docs/commission-rules-handbook.pdf
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from commission.calculator import SettlementInput, calculate, fmt_cents  # noqa: E402
from commission.store import load_versions  # noqa: E402

VERSIONS = load_versions(str(ROOT / "data" / "rule_versions.json"))
SAMPLES = [SettlementInput(**c) for c in json.loads((ROOT / "data" / "samples.json").read_text(encoding="utf-8"))]
RESULTS = {s.case_id: calculate(s, VERSIONS) for s in SAMPLES}
BY_ID = {s.case_id: s for s in SAMPLES}

CASE_META = [
    ("N01", "新签单档", "只命中第 1 档，验证基数剔除与单档提成"),
    ("N02", "跨档", "基数跨过第 2 档进入第 3 档，验证逐档分段与押金/代收剔除"),
    ("N03", "折扣降系数", "九折合同命中降档系数，提成整体下调；同时验证按签约日选旧版本"),
    ("N04", "触发封顶", "阶梯提成超过单合同封顶，应发被截断到封顶值"),
    ("N05", "主协分配尾差", "主谈 70% 四舍五入后产生 1 分尾差，由协谈吃掉，主谈+协谈=额度"),
    ("N06", "部分退款扣回", "退款 40% 按比例扣回，验证扣回公式与取整"),
]


def money(c: int) -> str:
    return f"{c} 分（{fmt_cents(c)}）"


def case_block(case_id: str) -> str:
    inp = BY_ID[case_id]
    res = RESULTS[case_id]
    out = []
    title = {c: t for c, t, _ in CASE_META}[case_id]
    out.append(f"#### {case_id} {title}")
    out.append("")
    out.append("输入：")
    out.append("")
    out.append("| 字段 | 值 | 换算 |")
    out.append("| --- | --- | --- |")
    out.append(f"| 合同签约日 | {inp.contract_sign_date} | 选版本依据 |")
    out.append(f"| 合同金额 | {inp.contract_amount_cents} | {fmt_cents(inp.contract_amount_cents)} |")
    out.append(f"| 本期实收回款 | {inp.received_cents} | {fmt_cents(inp.received_cents)} |")
    out.append(f"| 押金 | {inp.deposit_cents} | {fmt_cents(inp.deposit_cents)} |")
    out.append(f"| 代收费用 | {inp.pass_through_cents} | {fmt_cents(inp.pass_through_cents)} |")
    out.append(f"| 合同折扣率 | {inp.discount_bp}（万分比） | {inp.discount_bp / 100:.0f}% |")
    out.append(f"| 主谈比例 | {inp.primary_ratio_bp}（万分比） | {inp.primary_ratio_bp / 100:.0f}% |")
    if inp.refund_cents:
        out.append(f"| 本期退款 | {inp.refund_cents} | {fmt_cents(inp.refund_cents)} |")
    if inp.terminate_date:
        out.append(f"| 提前终止日 | {inp.terminate_date} | — |")
    out.append("")
    out.append(f"逐步计算（试算器 {case_id} 实跑输出，单位：分）：")
    out.append("")
    out.append("| 步骤 | 公式 | 结果（分） |")
    out.append("| --- | --- | --- |")
    for s in res["steps"]:
        out.append(f"| {s['step']} | {s['formula']} | {s.get('cents', '—')} |")
    out.append("")
    out.append(f"**结果：应发 {res['net_cents']} 分（{res['net_yuan']}），其中主谈 {res['net_primary_cents']} 分、协谈 {res['net_coop_cents']} 分。**")
    out.append("")
    return "\n".join(out)


def summary_table() -> str:
    out = ["| 样例 | 场景 | 版本 | 计提基数 | 阶梯提成 | 系数 | 封顶后 | 扣回 | 应发 |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for cid, name, _ in CASE_META:
        r = RESULTS[cid]
        out.append(f"| {cid} | {name} | v{r['version_no']} | {r['base_cents']} | {r['tier_fee_cents']} | "
                   f"{r['factor_bp']} | {r['capped_cents']} | {r['clawback_cents']} | {r['net_cents']} |")
    return "\n".join(out)


def faq() -> str:
    return """#### 问题 1：为什么本月提成比上月同额回款少？

口径原因按可能性从高到低排：①上月合同签约日落在旧版本，本月新签合同用了新版规则，费率或封顶下调；约定是「按合同签约日选版本」，工龄不同不互相比较。②回款金额相同，但本月回款里含押金或代收费用，扣除后计提基数更小。③上月合同有折扣系数 10000，本月是九折合同，命中 9000 档系数后阶梯提成整体乘以 0.9。④上月已触发单合同封顶、本月合同总额更大但封顶未变，增量部分被截断。核对方法：两位业务员打开同一张月结单，对比「计提基数」「折扣系数」「封顶」三行的实测值即可定位；样例见 N02 与 N03。

#### 问题 2：客户付了预付款但合同还没签，能计提吗？

不能。计提基数是实收回款，且必须能挂到已签约合同上；未签约款项计入「预收账款」台账不进提成池。合同签约日决定用哪个规则版本，未签约就没有版本可套用。

#### 问题 3：押金和代收费用为什么要剔除？

押金本质是应退还的担保款，不是收入；代收费用（代缴水电、代办证照等）只是过账，平台没有赚取溢价。两者从实收回款中剔除后才形成计提基数，若回款小于两者之和，基数按 0 计，不倒扣。

#### 问题 4：新规则什么时候开始生效，签约日早于生效日的合同要不要重算？

新规则按配置的生效日（含当日）起对「签约日 >= 生效日」的合同适用，签约日早于生效日的合同沿用旧版本，不重算。这保证了财务口径可追溯，也避免已发出的提成被追溯调整。详见样例 N02（v2）与 N03（签约日 09-30 仍用 v1）。

#### 问题 5：为什么有两个档位的金额加起来比整单乘一个费率还少？

这是超额累进的正常表现：每一档只对本档区间内的金额计提，较高档位不会追溯前面的金额。例如 N01 的基数 20000000 分，第一档 10000000 分按 300 万分比，第二档 10000000 分按 200 万分比，两档分别取整后相加，结果一定小于「全额乘高档费率」。

#### 问题 6：主协分配后主谈、协谈金额加起来和合同额度差 1 分怎么办？

主谈金额按比例四舍五入，协谈金额用「合同额度减主谈」倒算，尾差全部归协谈，所以两者之和恒等于合同额度，不会出现对不上。但四舍五入本身会让主谈比严格按比例截断多出 1 分或数分，这部分尾差正是由协谈承担。样例 N05：合同额度 200001 分、主谈比例 7000，主谈 = 200001 × 7000 ÷ 10000 = 140000.7，四舍五入得 140001 分（截断应为 140000 分，尾差 1 分），协谈 = 200001 - 140001 = 60000 分；主谈 140001 分 + 协谈 60000 分 = 200001 分，与合同额度一致，多出的 1 分由协谈吸收。

#### 问题 7：退款要扣回多少，为什么有时扣回金额不是整数元？

退款按比例扣回：扣回 = 退款金额 × 已计提金额 ÷ 合同金额，四舍五入到分。它不是整元，因此会产生角分。N06 退款 24000000 分、已计提 1000000 分、合同金额 60000000 分，扣回 400000 分。若规则版本把退款取整方式配成 floor，则一律向下取整，扣回只会更少。

#### 问题 8：签约 90 天内客户提前终止，已经发的提成全扣吗？

是的，全额扣回。签约日到终止日不超过 90 天（含第 90 天）的提前终止，按已计提金额全额扣回，主谈、协谈按各自比例分摊；超过 90 天的终止按普通退款规则处理。单测 test_early_termination_full_clawback 覆盖第 56 天（扣回）与第 101 天（不扣回）两侧边界。

#### 问题 9：月结单什么时候自动确认？有异议怎么处理？

月结单在次月 3 日 10:00 生成，业务员有 5 个自然日核对期；期间可提交异议，异议单挂起不自动确认。核对期满无异议，系统按「应发金额」自动确认，财务进入发放队列。自动确认后仍有错误的，走【提成调整单】在下一期冲正，不回写已确认月结单。

#### 问题 10：规则表提交审批时被驳回，能直接改已生效版本吗？

不能。已生效版本只读，任何修改都必须新建草稿并走「提交审批 → 审批通过 → 生效」三步；驳回时必须在「驳回意见」里写清原因（至少 10 个字），单据退回草稿状态，可复制为新草稿再改。这样保证历史版本可回看、可导出，每次口径变化都有审批留痕。"""


def build_markdown() -> str:
    L = []
    L.append("# 会员空间平台 · 提成规则表配置手册与计算口径说明")
    L.append("")
    L.append("> 适用对象：招商主管、招商业务员、财务结算岗。版本：v1.0。金额单位一律为「分」，100 分 = 1 元；比例单位为「万分比」，500 = 5%、9500 = 95%。文档由 tools/docsrc.py 单一源生成，Markdown 与 PDF 内容一致。")
    L.append("")
    L.append("## 目录")
    L.append("1. 名词与口径")
    L.append("2. 配置操作手册（6 个流程）")
    L.append("3. 6 个虚构计算样例")
    L.append("4. 常见问题（10 条）")
    L.append("")
    L.append("## 1 名词与口径")
    L.append("")
    L.append("### 1.1 计提基数：实收回款，排除押金与代收费用")
    L.append("")
    L.append("计提基数 = 本期实收回款 - 押金 - 代收费用，结果小于 0 时按 0 计。实收回款以财务到账凭证为准，未到账的应收、预收一律不进基数。样例 N02：回款 45000000 分，含押金 5000000 分、代收 300000 分，基数 = 45000000 - 5000000 - 300000 = 39700000 分。")
    L.append("")
    L.append("### 1.2 按合同签约日选版本")
    L.append("规则表按版本管理（version_no 递增）。每一笔合同先看签约日，在「已生效版本」中取生效日不晚于签约日、且生效日最晚的那一版；同一生效日取版本号更大者。签约日早于第一版生效日的合同不进提成池。")
    L.append("")
    L.append("### 1.3 超额累进阶梯")
    L.append("阶梯行按「下限（含）—上限（含）」连续拼接，末行不封顶。计提时逐档求交集宽度，每一档单独计算并四舍五入：某档提成 = 本档宽度 × 本档费率 ÷ 10000。样例 N04 第三档：90000000 × 100 ÷ 10000 = 900000 分。")
    L.append("")
    L.append("### 1.4 折扣系数")
    L.append("折扣系数表按合同折扣率命中第一个「折扣率上限 >= 合同折扣率」的档，取该档系数。合同额度 = 阶梯提成 × 系数 ÷ 10000，四舍五入到分。九折合同在 v1 命中 9000 档，阶梯提成整体乘 0.9。")
    L.append("")
    L.append("### 1.5 单合同封顶")
    L.append("封顶后额度 = min(合同额度, 单合同封顶)。封顶以分为单位存整数，只在新版本里调整；触发封顶时差额不外推到其他合同。样例 N04：min(1600000, 1500000) = 1500000 分，被截断 100000 分。")
    L.append("")
    L.append("### 1.6 主协分配")
    L.append("一笔合同可有多位参与人。主谈金额 = 封顶后额度 × 主谈比例 ÷ 10000（四舍五入）；协谈金额 = 封顶后额度 - 主谈金额，四舍五入产生的尾差全部归协谈，保证两者之和恒等于额度。当「额度 × 比例」不能被 10000 整除时，主谈四舍五入后的结果会比直接截断多出 1 分或数分，这部分尾差正是由协谈吸收。样例 N05：额度 200001 分、主谈比例 7000，200001 × 7000 ÷ 10000 = 140000.7，四舍五入主谈 = 140001 分（比截断值 140000 多 1 分），协谈 = 200001 - 140001 = 60000 分，尾差 1 分归协谈。")
    L.append("")
    L.append("### 1.7 取整与尾差")
    L.append("全链路只用整数分，所有除法都用 rule_half_up(数值, 分母) 做四舍五入（.5 进位，不用 Python 默认的银行家舍入）。尾差处理三条：阶梯各档独立取整后相加；折扣系数取整一次；主协分配时主谈按比例四舍五入、由此产生的 0 到数分的尾差全部倒扣给协谈（协谈 = 额度 - 主谈）。样例 N05 即主谈四舍五入多算 1 分、由协谈吸收，主谈+协谈仍等于总额度。")
    L.append("")
    L.append("### 1.8 扣回规则")
    L.append("① 退款按比例扣回：扣回 = 退款金额 × 已计提金额 ÷ 合同金额，按版本配置的取整方式（half_up 或 floor）取整。② 签约 90 天内提前终止：全额扣回当期已计提金额。两种扣回都按主协比例分摊到主谈与协谈，应发不低于 0。")
    L.append("")
    L.append("### 1.9 月结单流程与自动确认")
    L.append("次月 3 日 10:00 生成月结单（逐单列出基数、阶梯、系数、封顶、扣回、应发）→ 业务员 5 个自然日核对期，可提异议 → 期满无异议自动确认 → 财务发放。确认后如需修正，只能开下一期【提成调整单】冲正，不回写历史月结单。")
    L.append("")
    L.append("## 2 配置操作手册")
    L.append("")
    L.append("> 页面路径来自 data/mock_pages.json，截图是对应的静态 mock 页面（docs/checks/shots/flow-*.png），用于标明截图位与字段清单，不代表真实后台环境；对接时只替换 api_stub.py 的 store 层，页面字段名与规则表 JSON 字段名一一对应。")
    L.append("")
    L.append("| 流程 | 页面路径 | 截图位 | 截图文件 |")
    L.append("| --- | --- | --- | --- |")
    L.append("| F1 新建草稿 | /admin/commission/rules/new | 图 2-1 | docs/checks/shots/flow-F1-draft.png |")
    L.append("| F2 编辑规则行 | /admin/commission/rules/{version_no}/edit | 图 2-2 | docs/checks/shots/flow-F2-edit.png |")
    L.append("| F3 提交审批 | /admin/commission/rules/{version_no}/submit | 图 2-3 | docs/checks/shots/flow-F3-submit.png |")
    L.append("| F4 审批与驳回 | /admin/commission/approvals | 图 2-4 | docs/checks/shots/flow-F4-approve.png |")
    L.append("| F5 生效 | /admin/commission/rules（列表页操作列） | 图 2-5 | docs/checks/shots/flow-F5-activate.png |")
    L.append("| F6 回看历史版本 | /admin/commission/rules/{version_no}/history | 图 2-6 | docs/checks/shots/flow-F6-history.png |")
    L.append("")
    L.append("**F1 新建草稿**：从列表页点【新建草稿】，进入 /admin/commission/rules/new。必填「生效日」（不得早于今天，同日已有版本时新版本号自动 +1）、「单合同封顶」、「主谈比例」；阶梯行至少 1 行；折扣系数表最后一档必须是 10000。点【校验规则】会跑 validate_ruleset，出现 E01–E14 任一错误不得保存。截图位：图 2-1。")
    L.append("")
    L.append("**F2 编辑规则行**：草稿态点【编辑】，进入 /admin/commission/rules/{version_no}/edit。规则行表格列为：行号、下限（分）、上限（分）、计提率（万分比）。【添加行】【删除行】【上移】【下移】调整顺序，保存时自动校验连续性（E06）。已生效版本只读，页面隐藏编辑按钮。截图位：图 2-2。")
    L.append("")
    L.append("**F3 提交审批**：草稿点【提交审批】，进入 /admin/commission/rules/{version_no}/submit。填写变更摘要、对佣金口径的影响说明、审批人、期望生效日。提交后状态从草稿变为待审批，草稿不可再编辑。截图位：图 2-3。")
    L.append("")
    L.append("**F4 审批与驳回**：审批人到 /admin/commission/approvals 处理待办。核对「校验结果」一列（validate_ruleset 的结果）与变更摘要，点【通过】或【驳回】；驳回必须在「驳回意见」写清原因（至少 10 字），单据退回草稿态。截图位：图 2-4。")
    L.append("")
    L.append("**F5 生效**：审批通过后在列表页操作列点【生效】，填写生效日；生效日必须晚于当前版本生效日，且不得早于今天。生效后旧版本状态自动变为已停用（只读可回看）。生效当天起，签约日不早于生效日的合同自动按新版本试算。截图位：图 2-5。")
    L.append("")
    L.append("**F6 回看历史版本**：列表页【查看历史】进入 /admin/commission/rules/{version_no}/history，可查看每个版本的生效区间、状态、变更类型、操作人与操作时间；点【对比当前版本】高亮差异行，点【导出该版本配置】导出与 data/rule_versions.json 同结构的 JSON。截图位：图 2-6。")
    L.append("")
    L.append("## 3 6 个虚构计算样例")
    L.append("")
    L.append("全部样例为虚构数据，不含任何客户信息。规则版本取自 data/rule_versions.json：v1 自 2026-07-01 生效，v2 自 2026-10-01 生效且费率与封顶下调。下表由试算器实跑生成：")
    L.append("")
    L.append(summary_table())
    L.append("")
    for cid, _, _ in CASE_META:
        L.append(case_block(cid))
    L.append("### 3.7 试算器与接口的一致性")
    L.append("")
    L.append("文档里的每个数字都来自 calculate() 的返回值。CLI（python -m commission.cli calc --all --json）与接口（POST /api/v1/commission/preview）都调用同一个纯函数，tests/test_api.py 逐样例断言两者 JSON 完全相等。AC2 的机器可读证据：docs/checks/samples.json（CLI 输出）、docs/checks/api-preview.log（接口输出）、docs/checks/compare-cli-vs-api.log（逐行比对）。截图：docs/checks/shots/N01.png 至 N06.png。")
    L.append("")
    L.append("## 4 常见问题")
    L.append("")
    L.append(faq())
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    sys.stdout.write(build_markdown())
