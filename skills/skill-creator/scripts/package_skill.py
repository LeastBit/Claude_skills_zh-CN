#!/usr/bin/env python3
# 本文件基于 Anthropic Skills 进行简体中文本地化。
"""
将技能目录打包为可分发的 .skill 文件。

用法：
    python -m scripts.package_skill <path/to/skill-folder> [output-directory]

示例：
    python -m scripts.package_skill skills/public/my-skill
    python -m scripts.package_skill skills/public/my-skill ./dist
"""

import fnmatch
import sys
import zipfile
from pathlib import Path
from scripts.quick_validate import validate_skill

# 打包技能时排除这些路径模式。
EXCLUDE_DIRS = {"__pycache__", "node_modules"}
EXCLUDE_GLOBS = {"*.pyc"}
EXCLUDE_FILES = {".DS_Store"}
# 只排除技能根目录下的这些目录，保留子目录中的同名项。
ROOT_EXCLUDE_DIRS = {"evals"}


def should_exclude(rel_path: Path) -> bool:
    """判断打包时是否应排除指定路径。"""
    parts = rel_path.parts
    if any(part in EXCLUDE_DIRS for part in parts):
        return True
    # rel_path 相对于 skill_path.parent。parts[0] 是技能目录名，
    # parts[1]（如果存在）是其下的第一级子目录。
    if len(parts) > 1 and parts[1] in ROOT_EXCLUDE_DIRS:
        return True
    name = rel_path.name
    if name in EXCLUDE_FILES:
        return True
    return any(fnmatch.fnmatch(name, pat) for pat in EXCLUDE_GLOBS)


def package_skill(skill_path, output_dir=None):
    """
    Package a skill folder into a .skill file.

    Args:
        skill_path: Path to the skill folder
        output_dir: Optional output directory for the .skill file (defaults to current directory)

    Returns:
        Path to the created .skill file, or None if error
    """
    skill_path = Path(skill_path).resolve()

    # 检查技能目录是否存在。
    if not skill_path.exists():
        print(f"❌ Error: 找不到技能目录：{skill_path}")
        return None

    if not skill_path.is_dir():
        print(f"❌ Error: 路径不是目录：{skill_path}")
        return None

    # 检查技能说明文件是否存在。
    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        print(f"❌ Error: 在 {skill_path} 中找不到 SKILL.md")
        return None

    # 打包前执行校验。
    print("🔍 正在校验技能…")
    valid, message = validate_skill(skill_path)
    if not valid:
        print(f"❌ 校验失败：{message}")
        print("   请先修复校验发现的问题，再打包。")
        return None
    print(f"✅ {message}\n")

    # 确定输出路径。
    skill_name = skill_path.name
    if output_dir:
        output_path = Path(output_dir).resolve()
        output_path.mkdir(parents=True, exist_ok=True)
    else:
        output_path = Path.cwd()

    skill_filename = output_path / f"{skill_name}.skill"

    # 创建 ZIP 格式的 .skill 文件。
    try:
        with zipfile.ZipFile(skill_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
            # 遍历技能目录，排除构建产物。
            for file_path in skill_path.rglob('*'):
                if not file_path.is_file():
                    continue
                arcname = file_path.relative_to(skill_path.parent)
                if should_exclude(arcname):
                    print(f"  已跳过：{arcname}")
                    continue
                zipf.write(file_path, arcname)
                print(f"  已加入：{arcname}")

        print(f"\n✅ 技能已打包至：{skill_filename}")
        return skill_filename

    except Exception as e:
        print(f"❌ 无法创建 .skill 文件：{e}")
        return None


def main():
    if len(sys.argv) < 2:
        print("用法：python -m scripts.package_skill <path/to/skill-folder> [output-directory]")
        print("\n示例：")
        print("  python -m scripts.package_skill skills/public/my-skill")
        print("  python -m scripts.package_skill skills/public/my-skill ./dist")
        sys.exit(1)

    skill_path = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) > 2 else None

    print(f"📦 正在打包技能：{skill_path}")
    if output_dir:
        print(f"   输出目录：{output_dir}")
    print()

    result = package_skill(skill_path, output_dir)

    if result:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
