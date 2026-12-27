# PriceRadar

PriceRadar 用于跟踪指定型号和套装的购买成本。当前提供 **京东 PLUS 离线核价工具**，输入一份脱敏 JSON 快照，即可检查所选商品、套装和结算明细是否一致。

工具只读取本地文件，不登录京东，也不提交订单。`verified` 表示输入的结算应付额与明细相符。它无法确认页面真实性、实时会员资格或订单实付金额。

## 快速开始

建议使用 Python 3.12，在项目根目录执行以下命令。

```sh
python -m pip install -r requirements.txt
python -m flows.verify_jd --input tests/fixtures/jd_demo.json
```

[示例快照](tests/fixtures/jd_demo.json)中的商品小计为 1,000 元，PLUS 优惠 50 元，已生效店铺券 60 元，运费 9 元。未领取的 30 元券不参与计算。应付 **899.00 元**，程序以分返回金额。

```json
{"status": "verified", "reason": "结算快照核对一致", "payable_fen": 89900}
```

## 使用自己的快照

在项目根目录新建 `data` 目录，将示例复制为 `data/jd_checkout.json`。这个目录已由 Git 忽略。请只填写核价所需的脱敏信息，避免录入账号、详细地址、Cookie 或订单原文。

1. 在 `target` 填写想买的商品名称、型号、SKU、店铺、地区代号和套装清单。每个配件用准确名称或型号作为键，数量为正整数。
2. 根据实际选项独立填写 `quote.selection`。两组字段去除首尾空格后逐项精确匹配，套装清单的排列顺序不影响结果。
3. 结算页填写 `"source": "checkout"`。分别用 `plus_active`、`in_stock`、`single_bundle` 表示 PLUS 身份有效、有货和单独结算一套商品。无法确认时填 `null`。
4. 金额统一使用人民币整数分。`subtotal_fen` 为优惠前小计，`shipping_fen` 为运费，`mandatory_fees_fen` 为其他必付费用，`payable_fen` 为最终应付。运费和其他费用确实为零时填 0，未知填 `null`。小计和最终应付必须为正。
5. 在 `discounts` 逐条列出 PLUS、券或普通促销（`plus`、`coupon`、`promotion`）。`applied` 标记优惠是否生效，`attributable` 标记能否明确归属本套装。确认无优惠时填空列表。

只有详情页预估价时，保留目标和实际选项，将 `quote.source` 设为 `"estimate"`，用 `estimate_fen` 记录参考金额，结算字段可以省略。[京东帮助中心](https://help.jd.com/user/issue/35-3983.html)说明了预估价与结算价可能不同的原因。

保存后执行以下命令。

```sh
python -m flows.verify_jd
```

[config.yaml](config.yaml) 设置默认输入位置和日志级别。默认路径相对于项目根目录，命令行 `--input` 指定的相对路径则从当前工作目录解析。

## 结果与排查

| 退出码 | 状态 | 含义与处理 |
| --- | --- | --- |
| 0 | `verified` | 条件一致，按分返回结算应付金额 |
| 1 | `reference` | 仅有预估价，需补充结算明细 |
| 1 | `unavailable` | 所选商品缺货，待恢复供应后再核对 |
| 1 | `review` | 根据 `reason` 核对规格、身份、运费、优惠归属或金额差异 |
| 2 | 输入或配置错误 | 查看标准错误，检查路径、JSON 格式、字段类型及配置 |

退出码 0 和 1 时，标准输出为 JSON。只有 `verified` 会返回非空的 `payable_fen`。运行状态写入标准错误和 `logs/verify_jd.log`，日志不记录快照原文及金额。

## 开发与测试

[命令行入口](flows/verify_jd.py) 加载配置和日志，[工作流](flows/workflows/verify_jd_flow.py) 读取并校验 JSON，[核价模块](flows/modules/jd_checkout.py) 检查套装及费用。运行[离线测试](tests/test_verify_jd.py)无需平台账号。

```sh
python -m unittest discover -s tests -v
```

## 更新记录

### 2026-12-27 · 京东 PLUS 离线核价

- 新增单套商品核对、结算金额复算与结构化结果。套装数量错配、运费未知、已生效优惠归属不明或相差 1 分都会转入复核。
- 提供示例配置、脱敏快照及 13 项测试，覆盖输入校验、核价、退出码和日志脱敏。
- 下一阶段将验证京东线上结算数据的获取方式。定时监控、历史曲线、飞书提醒及其他平台尚未接入。
