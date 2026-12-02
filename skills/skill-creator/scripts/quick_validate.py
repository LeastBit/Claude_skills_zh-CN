#!/usr/bin/env python3
# 本文件基于 Anthropic Skills 进行简体中文本地化。
"""
对技能目录和 frontmatter 执行快速校验。
"""

import sys
import os
import re
import yaml
from pathlib import Path

def validate_skill(skill_path):
    """对技能执行基础校验。"""
    skill_path = Path(skill_path)

    # 检查 SKILL.md 是否存在。
    skill_md = skill_path / 'SKILL.md'
    if not skill_md.exists():
        return False, "找不到 SKILL.md"

    # 读取并校验 frontmatter。
    content = skill_md.read_text()
    if not content.startswith('---'):
        return False, "缺少 YAML frontmatter"

    # 提取 frontmatter。
    match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
    if not match:
        return False, "frontmatter 格式无效"

    frontmatter_text = match.group(1)

    # 解析 YAML frontmatter。
    try:
        frontmatter = yaml.safe_load(frontmatter_text)
        if not isinstance(frontmatter, dict):
            return False, "frontmatter 必须是 YAML 映射"
    except yaml.YAMLError as e:
        return False, f"frontmatter 包含无效的 YAML：{e}"

    # 定义允许的属性。
    ALLOWED_PROPERTIES = {'name', 'description', 'license', 'allowed-tools', 'metadata', 'compatibility'}

    # 检查多余属性，metadata 下的嵌套字段不受此限制。
    unexpected_keys = set(frontmatter.keys()) - ALLOWED_PROPERTIES
    if unexpected_keys:
        return False, (
            f"SKILL.md frontmatter 包含不支持的键： {', '.join(sorted(unexpected_keys))}. "
            f"Allowed properties are: {', '.join(sorted(ALLOWED_PROPERTIES))}"
        )

    # 检查必填字段。
    if 'name' not in frontmatter:
        return False, "frontmatter 缺少 'name'"
    if 'description' not in frontmatter:
        return False, "frontmatter 缺少 'description'"

    # 提取并校验 name。
    name = frontmatter.get('name', '')
    if not isinstance(name, str):
        return False, f"name 必须为字符串，收到的类型为 {type(name).__name__}"
    name = name.strip()
    if name:
        # 检查 kebab-case 命名规范。
        if not re.match(r'^[a-z0-9-]+$', name):
            return False, f"名称 '{name}' 应使用 kebab-case，仅包含小写字母、数字和连字符"
        if name.startswith('-') or name.endswith('-') or '--' in name:
            return False, f"名称 '{name}' 不能以连字符开头或结尾，也不能包含连续连字符"
        # 规范要求 name 最长 64 个字符。
        if len(name) > 64:
            return False, f"name 有 {len(name)} 个字符，最多允许 64 个。"

    # 提取并校验 description。
    description = frontmatter.get('description', '')
    if not isinstance(description, str):
        return False, f"description 必须为字符串，收到的类型为 {type(description).__name__}"
    description = description.strip()
    if description:
        # 检查尖括号。
        if '<' in description or '>' in description:
            return False, "description 不得包含尖括号（< 或 >）"
        # 规范要求 description 最长 1024 个字符。
        if len(description) > 1024:
            return False, f"description 有 {len(description)} 个字符，最多允许 1024 个。"

    # 若填写了可选的 compatibility 字段，则校验其内容。
    compatibility = frontmatter.get('compatibility', '')
    if compatibility:
        if not isinstance(compatibility, str):
            return False, f"compatibility 必须为字符串，收到的类型为 {type(compatibility).__name__}"
        if len(compatibility) > 500:
            return False, f"compatibility 有 {len(compatibility)} 个字符，最多允许 500 个。"

    return True, "技能通过校验。"

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法：python quick_validate.py <skill_directory>")
        sys.exit(1)

    valid, message = validate_skill(sys.argv[1])
    print(message)
    sys.exit(0 if valid else 1)
