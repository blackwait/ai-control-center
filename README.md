# AI 控制台

一套本地网页，统一管理本机所有 AI 工具的 Skills、MCP 和规则文件。技能只维护 `~/.agents/skills` 一份，改完点一下同步，所有工具一起生效。

## 能做什么

| 功能 | 说明 |
| --- | --- |
| 工具总览 | 自动发现本机 18 个 AI 工具，显示每个工具已接入多少技能、有没有断链或过期副本 |
| 技能库 | 搜索、预览、编辑 `SKILL.md`，按工具开关技能（软链分发） |
| 一键同步 | 缺失的新增、断链的修复、过期副本更新，写操作自动备份 |
| 清理孤立技能 | 主库已删除的技能，从各工具目录移除；副本移入备份而不是直接删除 |
| MCP 管理 | 汇总各工具 MCP 服务，脱敏展示密钥，支持原文编辑与跨工具补全 |
| 规则与 Agents | 查看/编辑 `AGENTS.md`、`CLAUDE.md`、`~/.agents/rules` 等文件 |
| 打包下载 | 全部技能或勾选技能打成 zip，附带 `manifest.json` 和安装说明 |

## 启动

```bash
cd ~/IdeaProjects/ai-control-center
./start.sh
```

浏览器会自动打开 `http://127.0.0.1:8420`。指定端口：

```bash
./start.sh 8500
```

只想后台跑、不开浏览器：

```bash
python3 server.py --port 8420
```

## 日常怎么用

1. **改技能**：在技能库点开技能，直接编辑 `SKILL.md`，保存后自动备份原文件。
2. **加技能**：把技能目录放进 `~/.agents/skills/`，或在技能库点「吸收各工具独有技能」。
3. **同步**：点右上角「同步到全部工具」，或某个工具行尾的「同步」。
4. **归档技能后**：主库删掉的技能会残留在各工具里，点技能库的「清理孤立技能」统一移除。
5. **打包带走**：技能库勾选后点「打包选中技能」，或到「打包导出」生成全量包。

## 目录说明

```text
ai-control-center/
├── server.py           # HTTP 服务入口
├── app/
│   ├── settings.py     # 工具注册表与路径
│   ├── scanner.py      # 扫描 skills / MCP / 规则
│   ├── operations.py   # 同步、备份、打包、写回
│   └── router.py       # API 路由
├── web/                # 前端单页
├── scripts/            # 常驻服务安装脚本
└── start.sh
```

管理台自身数据放在 `~/.ai-control-center/`：

- `backups/`：每次写文件前的自动备份
- `exports/`：生成的 zip 包，自动保留最近 10 个
- `tools.json`：可选，自定义工具列表

## 安全说明

- 服务只监听 `127.0.0.1`，并校验 `Host`，局域网访问不到。
- MCP 的密码、Token 类环境变量在页面上显示为 `••••••`，原文只保存在本机配置里。
- 修改 `SKILL.md`、MCP 配置、规则文件前都会先备份。
- MCP 跨工具同步只补缺失项，同名服务不覆盖。
- Codex 的 MCP 配置是 TOML，跨工具同步会跳过并提示手动处理。

## 常驻后台（可选）

```bash
./scripts/install-service.sh
```

开机自动启动，日志在 `~/.ai-control-center/logs/`。卸载：

```bash
./scripts/uninstall-service.sh
```

## 扩

工具列表在 `app/settings.py` 的 `TOOL_DEFINITIONS`。也可以新建 `~/.ai-control-center/tools.json` 覆盖，格式：

```json
[
  {
    "id": "my-tool",
    "name": "我的工具",
    "vendor": "厂商",
    "badge": "MT",
    "skills": "~/.my-tool/skills",
    "mcp": ["~/.my-tool/mcp.json"],
    "mcpFormat": "json"
  }
]
```

## 常见问题

**同步用软链还是复制？**
默认软链，改主库立即生效。部分 IDE 不跟随软链时，可在 API 里传 `"mode": "copy"`；页面上的单技能开关和批量同步默认用软链。

**为什么有的工具显示「缺失」？**
该工具的技能目录里没有主库的这个技能，点同步即可补上。

**关掉终端服务就停了吗？**
是。需要长期运行就用 `./scripts/install-service.sh`。

---

作者：duanwei
