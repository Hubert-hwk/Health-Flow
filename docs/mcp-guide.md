# HealthFlow MCP Server 接入指南

HealthFlow 内置零外部 MCP SDK 依赖的本地 `stdio` MCP Server（JSON-RPC 2.0），将你的个人/家庭体检档案、跨年指标趋势、就诊沟通简报与医疗安全护栏直接暴露给桌面 AI Agent（Antigravity、Claude Desktop、Claude Code、Cursor、Codex 等）。

**隐私优先（Local-First）**：所有报告与指标均保存在本地 SQLite（`data/healthflow.db`），无需部署 MySQL、Milvus 或 Neo4j 即可运行全部工具。

---

## 1. 安装

```bash
pip install -e .
```

安装完成后即可直接使用控制台命令 `healthflow-mcp`（等价于 `python -m app.mcp_server`）。

---

## 2. 客户端配置

### Antigravity / Claude Desktop / Cursor

在对应客户端的 MCP 配置文件中加入：

```json
{
  "mcpServers": {
    "healthflow": {
      "command": "healthflow-mcp",
      "args": [],
      "env": {
        "DATABASE_URL": "sqlite:///./data/healthflow.db"
      }
    }
  }
}
```

> 若使用虚拟环境，请将 `command` 替换为 `.venv/bin/healthflow-mcp`（Windows 为 `.venv\\Scripts\\healthflow-mcp.exe`）。

---

## 3. 内置能力一览

### Tools（8 个核心工具）

| 工具名 | 作用 |
|---|---|
| `list_family_profiles` | 列出本地家庭成员档案与报告汇总（支持 `seed_demo_if_empty: true` 一键加载 3 年脱敏示例） |
| `list_medical_reports` | 按成员/科室查询已解析的体检报告列表 |
| `import_medical_report` | 直接解析本地 PDF / 图片报告，写入坐标指标并更新本地零依赖检索索引 |
| `query_lab_trends` | 查询跨年指标记录（自动归一化 `GLU/FBG/空腹葡萄糖 → 空腹血糖` 等别名，并输出亚健康连续趋势预警） |
| `triage_symptom` | 动态分诊路由，返回建议科室、意图分布、置信度与人工复核标记 |
| `generate_doctor_visit_brief` | 一键生成经安全护栏校验的 1 页纸「就诊沟通简报」（30 秒医生摘要 + 5 个建议向医生提问的问题） |
| `export_redacted_summary` | 自动脱敏姓名/证件号/手机号/医院名，导出可安全发给医生或云端模型的 Markdown/JSON 摘要 |
| `check_safety_guard` | 对候选医疗回答执行确定性安全护栏审计（剂量/确诊/单一指标/危急症状） |

### Resources（只读上下文资源）

- `healthflow://profiles` — 家庭成员档案总览（JSON）
- `healthflow://member/{member_id}/summary` — 指定成员的 PII 脱敏健康摘要（Markdown）

### Prompts（内置工作流模板）

- `review_annual_checkup` — 跨年体检报告复盘（自动串联趋势查询、分诊与安全审计）
- `prepare_doctor_visit` — 线下就诊前 1 页纸沟通简报生成

---

## 4. 典型对话示例

在接入 MCP 的 AI 客户端中可以直接这样提问：

1. 「帮我列出 HealthFlow 里的家庭成员档案；如果还是空的，先导入内置示范数据。」
2. 「查一下 `demo_self` 最近三年的空腹血糖和总胆固醇变化，有哪些指标虽然还在正常范围但一直在变差？」
3. 「帮我给 `demo_father` 生成一份下周去心内科复诊的就诊沟通简报，再导出一份脱敏版摘要。」
