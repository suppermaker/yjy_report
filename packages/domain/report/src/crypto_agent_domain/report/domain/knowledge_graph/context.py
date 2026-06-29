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


def walk_dicts(value: Any) -> Iterable[JsonDict]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_dicts(child)
