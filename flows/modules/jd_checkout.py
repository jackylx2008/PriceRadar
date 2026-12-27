"""校验京东 PLUS 单套商品的结算快照，金额统一为人民币分。"""

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
NonNegative = Annotated[int, Field(ge=0)]
Positive = Annotated[int, Field(gt=0)]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Selection(Record):
    name: Text
    model: Text
    sku: Text
    shop: Text
    region: Text
    bundle: dict[Text, Positive] = Field(min_length=1)


class Discount(Record):
    kind: Literal["plus", "coupon", "promotion"]
    amount_fen: Positive
    applied: bool
    # 已生效优惠必须明确归属当前套装，不能混入其他商品的满减。
    attributable: bool | None = None


class Quote(Record):
    source: Literal["checkout", "estimate"]
    selection: Selection
    plus_active: bool | None = None
    in_stock: bool | None = None
    single_bundle: bool | None = None
    subtotal_fen: Positive | None = None
    shipping_fen: NonNegative | None = None
    mandatory_fees_fen: NonNegative | None = None
    discounts: list[Discount] | None = None
    payable_fen: Positive | None = None
    estimate_fen: Positive | None = None


class Snapshot(Record):
    target: Selection
    quote: Quote


@dataclass(frozen=True)
class Verdict:
    status: Literal["verified", "reference", "unavailable", "review"]
    reason: str
    payable_fen: int | None = None


def verify(snapshot: Snapshot) -> Verdict:
    """仅返回与目标一致、结算字段齐全且明细相符的应付额。"""
    quote = snapshot.quote
    expected, actual = snapshot.target, quote.selection
    for key, label in (
        ("name", "商品名称"), ("model", "型号"), ("sku", "SKU"),
        ("shop", "店铺"), ("region", "地区"), ("bundle", "套装内容或数量"),
    ):
        if getattr(expected, key) != getattr(actual, key):
            return Verdict("review", f"{label}不匹配")
    if quote.in_stock is False:
        return Verdict("unavailable", "商品缺货")
    if quote.source == "estimate":
        return Verdict("reference", "预估到手价仅供参考")
    if quote.plus_active is not True:
        return Verdict("review", "未确认有效的 PLUS 身份")
    if quote.in_stock is not True or quote.single_bundle is not True:
        return Verdict("review", "未确认可单独购买一套指定商品")
    if quote.shipping_fen is None:
        return Verdict("review", "运费未知")
    if (quote.subtotal_fen is None or quote.mandatory_fees_fen is None
            or quote.discounts is None or quote.payable_fen is None):
        return Verdict("review", "结算明细或最终应付额缺失")

    total = quote.subtotal_fen + quote.shipping_fen + quote.mandatory_fees_fen
    for item in quote.discounts:
        if not item.applied:
            continue
        if item.attributable is not True:
            return Verdict("review", "已生效优惠无法明确分摊到该套装")
        total -= item.amount_fen
    if total != quote.payable_fen:
        return Verdict("review", "明细合计与结算应付额不符")
    return Verdict("verified", "结算快照核对一致", quote.payable_fen)
