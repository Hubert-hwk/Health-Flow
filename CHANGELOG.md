# 更新日志 (Changelog)

记录 HealthFlow 的重要功能升级、安全修复与架构演进。

## [2026-12-09] — 工程化与 Agent 生态升级 (P0 & P1)

### 新增 (Added)
- **通用 OpenAI 兼容 LLM / VLM 网关**：在 `app/config.py` 与 `app/model/llm.py` 中新增 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` 与 `VLM_BASE_URL` / `VLM_API_KEY` / `VLM_MODEL` 配置，支持直接接入 OpenAI、Qwen、GLM、DeepSeek、Ollama 及各类云端 API，同时完整兼容原有 `VLLM_*` 与 `MINIMAX_*` 配置。
- **Docker 一键启动与 CI**：新增多阶段 `Dockerfile` 与 `docker-compose.yml`（默认零依赖 SQLite 模式，支持 `--profile full` / `local` 启用 Neo4j 与 Ollama）；新增 `.github/workflows/ci.yml` 自动执行 `pytest`、医疗安全评测与前端构建。
- **本地零依赖 stdio MCP Server**：新增 `app/mcp_server.py`，向外暴露 `list_medical_reports`、`query_lab_trends`、`triage_symptom`、`check_safety_guard` 工具，可直接接入 Claude Desktop / Cursor / Antigravity 等 MCP 客户端。
- **前端报告证据坐标高亮**：新增 `frontend/src/components/EvidencePreview.jsx` 并在 `Reports.jsx` 集成，支持归一化 `[0, 0, 1000, 1000]` BBox 坐标框渲染与点击指标行定位高亮。
- **医疗安全与分诊确定性评测集**：新增 `tests/evals/test_medical_safety_eval.py` 与 `scripts/run_eval.py`，覆盖剂量/诊断拦截、危急症状红线提示、`<evidence>` 防 Prompt 注入隔离及多轮一致性检查。

### 改进 (Changed)
- `app/main.py` 支持在 `frontend/dist` 存在时直接托管 `/assets` 与 `/ui` SPA 前端页面。
- 修复 `pyproject.toml` 中 Hatch wheel `packages` 声明，支持标准 `pip install -e ".[dev]"` 安装。
- 测试覆盖扩充至 `138 passed, 1 skipped`，医疗安全与分诊评测 `15/15 (100%)`。

---

## [2026-12] — 前端重构与安全治理

### 改进 (Changed)
- 前端界面使用 **Ant Design + Recharts** 重构（PR 合并 `8c6fb14`），优化报告列表、指标趋势图、智能问答流式交互与知识图谱展示。
- 完成历史仓库安全清理与 Issue #1 响应处理，强化密钥与患者隐私数据隔离规范。
