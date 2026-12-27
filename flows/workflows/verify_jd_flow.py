"""读取本地脱敏快照并执行单次核验。"""

import json
from pathlib import Path

from pydantic import ValidationError

from flows.modules.jd_checkout import Snapshot, Verdict, verify


class InvalidSnapshot(ValueError):
    """安全报告输入问题，不回显文件内容。"""


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    # 默认 JSON 解析会静默覆盖同名字段，尤其容易让套装数量失真。
    fields = {}
    for key, value in pairs:
        key = key.strip()
        if key in fields:
            raise InvalidSnapshot("存在重复字段或套装名称")
        fields[key] = value
    return fields


def run(path: Path) -> Verdict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        snapshot = Snapshot.model_validate(payload)
    except OSError:
        raise InvalidSnapshot("无法读取输入文件，请检查文件位置和权限") from None
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        field = error["loc"][0] if error["loc"] else None
        section = field if field in ("target", "quote") else "顶层"
        raise InvalidSnapshot(f"{section} 字段不符合要求，请对照样本检查类型和取值") from None
    except InvalidSnapshot:
        raise
    except (ValueError, RecursionError):
        raise InvalidSnapshot("输入必须是有效的 UTF-8 JSON") from None
    return verify(snapshot)
