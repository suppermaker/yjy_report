from __future__ import annotations

from collections.abc import Iterable
from typing import Any

JsonDict = dict[str, Any]


CHAPTER_CONTEXT_SECTIONS: dict[str, tuple[str, ...]] = {
    "system": ("front_", "section_1", "section_2"),
    "assets": ("section_2", "section_3", "front_overall_3"),
    "crypto": ("section_3", "section_4", "front_overall_3"),
    "data_protection": ("section_3", "section_4", "front_overall_3"),
    "findings": ("section_4", "section_5", "section_6", "front_overall_3"),
    "evidence": ("section_4", "section_5", "section_6", "appendix", "front_overall_3"),
    "quality_flags": ("section_4", "section_5", "section_6", "front_overall_3"),
}


def chapter_context_keys(chapter_id: str) -> tuple[str, ...]:
    normalized = str(chapter_id or "").strip()
    if not normalized:
        return ("system", "assets", "crypto", "data_protection", "findings", "evidence", "quality_flags")
    keys = [
        key
        for key, prefixes in CHAPTER_CONTEXT_SECTIONS.items()
        if any(normalized.startswith(prefix) for prefix in prefixes)
    ]
    return tuple(keys or ("system", "assets", "crypto", "data_protection", "findings", "evidence", "quality_flags"))


def collect_quality_flags(*groups: Any) -> list[JsonDict]:
    output: list[JsonDict] = []
    seen: set[tuple[str, str]] = set()
    for group in groups:
        for item in walk_dicts(group):
            flags = item.get("quality_flags")
            if not flags:
                continue
            item_id = str(item.get("id") or item.get("name") or "")
            key = (item_id, str(flags))
            if key in seen:
                continue
            seen.add(key)
            output.append(
                {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "labels": item.get("labels"),
                    "quality_flags": flags,
                    "source_section": item.get("source_section"),
                    "source_text": item.get("source_text"),
                }
            )
    return output


def format_chapter_context_summary(context: dict[str, Any]) -> str:
    if not context:
        return ""
    lines: list[str] = ["【Neo4j知识图谱上下文】"]
    chapter_id = str(context.get("chapter_id") or "").strip()
    context_keys = [str(key) for key in context.get("context_keys") or [] if str(key).strip()]
    if chapter_id:
        lines.append(f"- 章节：{chapter_id}")
    if context_keys:
        lines.append(f"- 图谱分组：{'、'.join(context_keys)}")

    _append_system(lines, context.get("system"))
    _append_assets(lines, context.get("assets"))
    _append_crypto(lines, context.get("crypto_products"), context.get("crypto_applications"))
    _append_important_data(lines, context.get("important_data"))
    _append_data_protection(lines, context.get("data_protection"))
    _append_findings(lines, context.get("findings"))
    _append_evidences(lines, context.get("evidences"))
    _append_quality_flags(lines, context.get("quality_flags"))
    return "\n".join(lines).strip() + "\n"


def walk_dicts(value: Any) -> Iterable[JsonDict]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_dicts(child)


ASSET_GROUP_LABELS: dict[str, str] = {
    "physical_environments": "物理环境",
    "security_facilities": "安全设施",
    "servers": "服务器",
    "network_devices": "网络设备",
    "databases": "数据库",
    "middlewares": "中间件",
    "business_applications": "业务应用",
    "crypto_products": "密码产品",
    "important_data": "重要数据",
    "management_documents": "管理制度",
    "persons": "人员",
    "user_roles": "用户角色",
    "security_areas": "安全区域",
    "network_links": "网络链路",
    "crypto_services": "密码服务",
    "crypto_applications": "密码应用",
}


def _append_system(lines: list[str], system: Any) -> None:
    if not isinstance(system, dict) or not system:
        return
    fields = [
        ("名称", system.get("name")),
        ("主要功能", system.get("description")),
        ("部署环境", system.get("deployment_env")),
        ("网络结构", system.get("network_architecture")),
        ("服务器部署", system.get("server_deployment")),
        ("安全区域", system.get("security_area")),
    ]
    values = [f"{label}：{_format_scalar(value)}" for label, value in fields if _present(value)]
    if values:
        lines.append("【系统事实】")
        lines.extend(f"- {value}" for value in values)


def _append_assets(lines: list[str], assets: Any) -> None:
    if not isinstance(assets, dict):
        return
    appended = False
    for key, label in ASSET_GROUP_LABELS.items():
        items = _dict_items(assets.get(key))
        if not items:
            continue
        if not appended:
            lines.append("【资产事实】")
            appended = True
        lines.append(f"- {label}：{_format_named_items(items)}")


def _append_crypto(lines: list[str], products: Any, applications: Any) -> None:
    product_items = _dict_items(products)
    application_items = _dict_items(applications)
    if not product_items and not application_items:
        return
    lines.append("【密码能力事实】")
    for product in product_items:
        extras = []
        if _present(product.get("vendor")):
            extras.append(f"厂商={_format_scalar(product.get('vendor'))}")
        if _present(product.get("certificate_no")):
            extras.append(f"证书={_format_scalar(product.get('certificate_no'))}")
        algorithms = _format_named_items(_dict_items(product.get("algorithms")))
        if algorithms:
            extras.append(f"算法={algorithms}")
        lines.append(f"- 密码产品：{_entity_name(product)}{_suffix(extras)}")
    for application in application_items:
        extras = []
        products_text = _format_named_items(_dict_items(application.get("products")))
        algorithms = _format_named_items(_dict_items(application.get("algorithms")))
        usages = _format_named_items(_dict_items(application.get("usages")))
        protected_data = _format_named_items(_dict_items(application.get("protected_data")))
        if products_text:
            extras.append(f"产品={products_text}")
        if algorithms:
            extras.append(f"算法={algorithms}")
        if usages:
            extras.append(f"用途={usages}")
        if protected_data:
            extras.append(f"保护数据={protected_data}")
        lines.append(f"- 密码应用：{_entity_name(application)}{_suffix(extras)}")


def _append_important_data(lines: list[str], data_items: Any) -> None:
    items = _dict_items(data_items)
    if not items:
        return
    lines.append("【重要数据事实】")
    for item in items:
        extras = []
        categories = _format_named_items(_dict_items(item.get("data_categories")))
        applications = _format_named_items(_dict_items(item.get("business_applications")))
        servers = _format_named_items(_dict_items(item.get("servers")))
        databases = _format_named_items(_dict_items(item.get("databases")))
        if categories:
            extras.append(f"类别={categories}")
        if applications:
            extras.append(f"所属应用={applications}")
        if databases:
            extras.append(f"存储数据库={databases}")
        if servers:
            extras.append(f"存储服务器={servers}")
        lines.append(f"- {_entity_name(item)}{_suffix(extras)}")


def _append_data_protection(lines: list[str], protection: Any) -> None:
    if not isinstance(protection, dict):
        return
    relationships = _dict_items(protection.get("relationships"))
    if not relationships:
        return
    node_names = {
        str(node.get("id") or node.get("name")): _entity_name(node)
        for node in _dict_items(protection.get("nodes"))
        if node.get("id") or node.get("name")
    }
    lines.append("【保护关系事实】")
    for relationship in relationships:
        rel_type = str(relationship.get("type") or "")
        start = node_names.get(str(relationship.get("start_id")), str(relationship.get("start_id") or ""))
        end = node_names.get(str(relationship.get("end_id")), str(relationship.get("end_id") or ""))
        evidence = _format_scalar(relationship.get("source_text"))
        text = f"{start} -[{rel_type}]-> {end}".strip()
        if evidence:
            text = f"{text}；证据：{evidence}"
        lines.append(f"- {text}")


def _append_findings(lines: list[str], findings: Any) -> None:
    items = _dict_items(findings)
    if not items:
        return
    lines.append("【问题与发现】")
    for item in items:
        extras = []
        if _present(item.get("severity")):
            extras.append(f"等级={_format_scalar(item.get('severity'))}")
        evidences = _format_named_items(_dict_items(item.get("evidences")))
        if evidences:
            extras.append(f"证据={evidences}")
        lines.append(f"- {_entity_name(item)}{_suffix(extras)}")


def _append_evidences(lines: list[str], evidences: Any) -> None:
    items = _dict_items(evidences)
    if not items:
        return
    lines.append("【证据索引】")
    for item in items[:8]:
        extras = []
        if _present(item.get("source_type")):
            extras.append(f"类型={_format_scalar(item.get('source_type'))}")
        if _present(item.get("source_ref")):
            extras.append(f"来源={_format_scalar(item.get('source_ref'))}")
        lines.append(f"- {_entity_name(item)}{_suffix(extras)}")


def _append_quality_flags(lines: list[str], flags: Any) -> None:
    items = _dict_items(flags)
    if not items:
        return
    lines.append("【质量标记】")
    for item in items:
        lines.append(f"- {_entity_name(item)}：{_format_scalar(item.get('quality_flags'))}")


def _dict_items(value: Any) -> list[JsonDict]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _format_named_items(items: list[JsonDict]) -> str:
    names = [_entity_name(item) for item in items if _entity_name(item)]
    return "、".join(dict.fromkeys(names))


def _entity_name(item: JsonDict) -> str:
    return _format_scalar(item.get("name") or item.get("id") or item.get("code"))


def _suffix(parts: list[str]) -> str:
    clean = [part for part in parts if part]
    return f"（{'；'.join(clean)}）" if clean else ""


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _format_scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        return "、".join(_format_scalar(item) for item in value if _present(item))
    if isinstance(value, dict):
        return "、".join(f"{key}={_format_scalar(item)}" for key, item in value.items() if _present(item))
    return str(value).strip()
