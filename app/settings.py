# -*- coding: utf-8 -*-
"""
@author: duanwei
统一 AI 配置管理台的路径与工具注册表
"""
import json
import os
from pathlib import Path

HOME = Path.home()
APP_HOME = HOME / ".ai-control-center"
BACKUP_DIR = APP_HOME / "backups"
EXPORT_DIR = APP_HOME / "exports"
STATE_FILE = APP_HOME / "state.json"

MASTER_SKILLS = HOME / ".agents" / "skills"
RULES_DIR = HOME / ".agents" / "rules"
SKILL_LOCK = HOME / ".agents" / ".skill-lock.json"

# 主库中的软链来源可识别为外部技能源
SOURCE_MARKERS = {
    ".bailian": "阿里云百炼",
    ".codex/plugins": "Codex 插件",
    ".agents/.archive": "归档目录",
}


def _expand(path_text):
    return Path(os.path.expanduser(path_text))


TOOL_DEFINITIONS = [
    {
        "id": "codex", "name": "Codex", "vendor": "OpenAI", "badge": "CX",
        "skills": "~/.codex/skills",
        "mcp": ["~/.codex/config.toml"],
        "mcpFormat": "toml",
        "agents": ["~/.codex/AGENTS.md"],
    },
    {
        "id": "claude", "name": "Claude Code", "vendor": "Anthropic", "badge": "CL",
        "skills": "~/.claude/skills",
        "mcp": ["~/.claude.json", "~/Library/Application Support/Claude/claude_desktop_config.json"],
        "mcpFormat": "json",
        "agents": ["~/.claude/CLAUDE.md"],
    },
    {
        "id": "cursor", "name": "Cursor", "vendor": "Anysphere", "badge": "CU",
        "skills": "~/.cursor/skills",
        "mcp": ["~/.cursor/mcp.json"],
        "mcpFormat": "json",
        "agents": ["~/.cursor/AGENTS.md"],
    },
    {
        "id": "gemini", "name": "Gemini CLI", "vendor": "Google", "badge": "GM",
        "skills": ["~/.gemini/config/skills", "~/.gemini/skills"],
        "mcp": ["~/.gemini/config/mcp_config.json"],
        "mcpFormat": "json",
        "agents": ["~/.gemini/AGENTS.md", "~/.gemini/GEMINI.md"],
    },
    {
        "id": "antigravity", "name": "Antigravity", "vendor": "Google", "badge": "AG",
        "skills": "~/.gemini/antigravity/skills",
        "mcp": ["~/.gemini/antigravity/mcp_config.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "antigravity-ide", "name": "Antigravity IDE", "vendor": "Google", "badge": "AI",
        "skills": "~/.gemini/antigravity-ide/skills",
        "mcp": ["~/.gemini/antigravity-ide/mcp_config.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "kiro", "name": "Kiro", "vendor": "AWS", "badge": "KI",
        "skills": "~/.kiro/skills",
        "mcp": ["~/.kiro/settings/mcp.json"],
        "mcpFormat": "json",
        "agents": ["~/.kiro/AGENTS.md"],
    },
    {
        "id": "codebuddy", "name": "CodeBuddy", "vendor": "腾讯", "badge": "CB",
        "skills": "~/.codebuddy/skills",
        "mcp": ["~/.codebuddy/mcp.json"],
        "mcpFormat": "json",
        "agents": ["~/.codebuddy/AGENTS.md"],
    },
    {
        "id": "codebuddy-cn", "name": "CodeBuddy CN", "vendor": "腾讯", "badge": "CN",
        "skills": "~/.codebuddycn/skills",
        "mcp": ["~/.codebuddycn/mcp.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "trae", "name": "Trae", "vendor": "字节跳动", "badge": "TR",
        "skills": "~/.trae/skills",
        "mcp": ["~/.trae/mcp.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "trae-cn", "name": "Trae CN", "vendor": "字节跳动", "badge": "TC",
        "skills": "~/.trae-cn/skills",
        "mcp": ["~/.trae-cn/mcp.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "qoder", "name": "Qoder", "vendor": "阿里云", "badge": "QD",
        "skills": "~/.qoder/skills",
        "mcp": ["~/.qoder/mcp.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "qoder-cn", "name": "Qoder CN", "vendor": "阿里云", "badge": "QC",
        "skills": "~/.qoder-cn/skills",
        "mcp": ["~/.qoder-cn/mcp.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "devin", "name": "Devin", "vendor": "Cognition", "badge": "DV",
        "skills": "~/.config/devin/skills",
        "mcp": ["~/.config/devin/mcp_config.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "commandcode", "name": "CommandCode", "vendor": "CommandCode", "badge": "CC",
        "skills": "~/.commandcode/skills",
        "mcp": ["~/.commandcode/mcp.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "continue", "name": "Continue", "vendor": "Continue", "badge": "CT",
        "skills": "~/.continue/skills",
        "mcp": ["~/.continue/config.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "windsurf", "name": "Windsurf", "vendor": "Codeium", "badge": "WS",
        "skills": "~/.codeium/windsurf/skills",
        "mcp": ["~/.codeium/windsurf/mcp_config.json"],
        "mcpFormat": "json",
        "agents": [],
    },
    {
        "id": "bailian", "name": "阿里云百炼", "vendor": "阿里云", "badge": "BL",
        "skills": "~/.bailian/skills",
        "mcp": [],
        "mcpFormat": "json",
        "agents": [],
        "sourceOnly": True,
    },
]

AGENT_FILES = [
    ("codex", "~/.codex/AGENTS.md"),
    ("claude", "~/.claude/CLAUDE.md"),
    ("gemini", "~/.gemini/AGENTS.md"),
    ("gemini", "~/.gemini/GEMINI.md"),
    ("cursor", "~/.cursor/AGENTS.md"),
    ("codebuddy", "~/.codebuddy/AGENTS.md"),
    ("kiro", "~/.kiro/AGENTS.md"),
    ("共享规则", "~/.agents/AGENTS.md"),
]

RULES_GLOBS = [
    ("共享规则", "~/.agents/rules/*.md"),
    ("Codex Agents", "~/.codex/agents/*.md"),
    ("Kiro Agents", "~/.kiro/agents/*.md"),
    ("CodeBuddy Agents", "~/.codebuddy/agents/*.md"),
]

IGNORED_DIR_NAMES = {".git", "node_modules", "__pycache__", ".DS_Store"}


def ensure_app_dirs():
    """创建管理台自身的数据目录"""
    for path in (APP_HOME, BACKUP_DIR, EXPORT_DIR):
        path.mkdir(parents=True, exist_ok=True)


def get_tool_definitions():
    """读取工具注册表，允许 ~/.ai-control-center/tools.json 覆盖"""
    definitions = [dict(item) for item in TOOL_DEFINITIONS]
    override_file = APP_HOME / "tools.json"
    if override_file.is_file():
        try:
            custom = json.loads(override_file.read_text(encoding="utf-8"))
            if isinstance(custom, list) and custom:
                definitions = custom
        except (OSError, ValueError):
            pass
    return definitions


def find_tool(tool_id):
    for tool in get_tool_definitions():
        if tool.get("id") == tool_id:
            return tool
    return None


def get_skills_dirs(tool):
    """返回工具的技能目录列表（部分工具有多个扫描目录）"""
    value = tool.get("skills")
    if not value:
        return []
    if isinstance(value, str):
        value = [value]
    return [_expand(item) for item in value]


def get_skills_dir(tool):
    """兼容旧逻辑：返回第一个技能目录"""
    dirs = get_skills_dirs(tool)
    return dirs[0] if dirs else None


def get_mcp_files(tool):
    value = tool.get("mcp") or []
    if isinstance(value, str):
        value = [value]
    return [_expand(item) for item in value]


def _expand_list(values):
    """把路径字符串列表展开为用户绝对路径"""
    if not values:
        return []
    return [_expand(item) for item in values]


def load_state():
    if STATE_FILE.is_file():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {"disabled": {}, "lastSync": None, "settings": {"defaultMode": "link"}}


def save_state(state):
    ensure_app_dirs()
    temp_file = STATE_FILE.with_suffix(".tmp")
    temp_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_file.replace(STATE_FILE)
