from __future__ import annotations

import json
from pathlib import Path
import sys

from .constants import DEFAULT_CONTAINER_GROUP_RULES, GROUP_RULES_DIRNAME, GROUP_RULES_FILENAME


def clone_default_group_rules() -> list[dict[str, object]]:
    return [
        {
            "name": str(rule["name"]),
            "match": str(rule["match"]),
            "patterns": [str(pattern) for pattern in rule["patterns"]],
        }
        for rule in DEFAULT_CONTAINER_GROUP_RULES
    ]


def normalize_group_rules(raw_rules: object) -> list[dict[str, object]]:
    if not isinstance(raw_rules, list):
        return clone_default_group_rules()

    normalized_rules: list[dict[str, object]] = []
    seen_names: set[str] = set()
    for raw_rule in raw_rules:
        if not isinstance(raw_rule, dict):
            continue

        name = str(raw_rule.get("name", "")).strip()
        normalized_name_key = name.lower()
        if not name or normalized_name_key in seen_names:
            continue

        match_mode = str(raw_rule.get("match", "contains")).strip().lower()
        if match_mode not in {"contains", "prefix"}:
            match_mode = "contains"

        raw_patterns = raw_rule.get("patterns", [])
        if isinstance(raw_patterns, str):
            raw_pattern_items = raw_patterns.split(",")
        elif isinstance(raw_patterns, list):
            raw_pattern_items = raw_patterns
        else:
            raw_pattern_items = []

        patterns: list[str] = []
        seen_patterns: set[str] = set()
        for raw_pattern in raw_pattern_items:
            pattern = str(raw_pattern).strip().lower()
            if not pattern or pattern in seen_patterns:
                continue
            patterns.append(pattern)
            seen_patterns.add(pattern)

        if not patterns:
            patterns = [normalized_name_key]

        normalized_rules.append({"name": name, "match": match_mode, "patterns": patterns})
        seen_names.add(normalized_name_key)

    return normalized_rules or clone_default_group_rules()


class GroupRuleStore:
    def __init__(self) -> None:
        self.config_path = self._resolve_config_path()

    def _resolve_config_path(self) -> Path:
        if getattr(sys, "frozen", False):
            base_dir = Path(sys.executable).resolve().parent
        else:
            base_dir = Path(__file__).resolve().parents[2]
        return base_dir / GROUP_RULES_DIRNAME / GROUP_RULES_FILENAME

    def load(self) -> list[dict[str, object]]:
        if not self.config_path.exists():
            return clone_default_group_rules()

        try:
            payload = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return clone_default_group_rules()

        if isinstance(payload, dict):
            payload = payload.get("rules", [])

        return normalize_group_rules(payload)

    def save(self, rules: list[dict[str, object]]) -> list[dict[str, object]]:
        normalized_rules = normalize_group_rules(rules)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"rules": normalized_rules}
        self.config_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return normalized_rules