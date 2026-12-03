# BuildDev.Bot 评测

正式报告见同目录的 [2026-12-02 评测报告](REPORT.zh-CN.md)。逐题结果只保存 ID、判定、工具名与计量。公开模型运行使用 backend/.env 或进程环境配置的模型，每题使用全新的临时工作区、会话、技能目录和数据库。个人样本走独立的离线命令，路径仅由调用者传入。

## 在 Windows 复测

在项目的 backend 目录运行。先安装项目常规依赖，再安装评测专用的 Monty。公开源下载到系统临时目录，取题和评分都会校验内容摘要。需要长期保存题库时，可给相应的命令传入相同的 `--cache` 目录。

```powershell
.\.venv\Scripts\python.exe -m pip install -r evals/requirements.txt
.\.venv\Scripts\python.exe -m evals.sources
.\.venv\Scripts\python.exe -m evals.public --output evals/results/public.json
.\.venv\Scripts\python.exe -m evals.baseline --output evals/results/direct.json
.\.venv\Scripts\python.exe -m evals.memory longmem --output evals/results/longmem.json
.\.venv\Scripts\python.exe -m evals.memory personal --archive "D:/BuildDev.Bot/builddev-bot-memory-2026-11-30.zip" --merged "D:/BuildDev.Bot/builddev-bot-memory-full-2026-11-30.md" --output evals/results/personal.json
```

运行 public 和 baseline 会按当前提供商计费。每道题只取一次计分输出。public 的 `--retry-errors` 可跳过已有的 pass/fail 并重试基础设施异常。要做新一轮对比，指定新的输出文件。检测到模型或题库版本变化时，续跑会停止。提供商的采样会引入轮次差异。

产品回归使用独立临时数据库。先在 desktop 中执行 `npm.cmd run build` 与 `npm.cmd test`，随后在 backend 中执行以下命令。真实 Chrome 或 Edge 和 Playwright 需可用。

```powershell
$env:PYTHON_DOTENV_DISABLED='1'
$env:BUILDDEV_BROWSER_QA='1'
.\.venv\Scripts\python.exe -m pytest -q --junitxml=evals/results/product.xml
```

## 判分与可比性

| 评测 | 测量对象与判据 |
| --- | --- |
| HumanEval | 固定 8 个公开 ID。通过 BuildDev.Bot 对话提交完整函数。逐题先运行官方参考实现和故意错误的实现，再在无文件挂载、有限时和内存限制的 Monty 中运行原题测试。直接模型对照复用同一句提示和评分器。 |
| 真实代码修复 | 基于 SemVer 2.0.0 的更新器故障。给 BuildDev.Bot 两个临时源文件，收到指定文件的一次性写入申请时通过。读取落盘文件，检查 7 个边界及调用方完整性。 |
| BFCL V4 | 使用官方函数描述、问题和参考参数。6 个简单工具题按函数名及参数备选值核对，4 个无关题要求零调用。经 BuildDev.Bot 的 ModelClient，用题目自身的工具表替换产品工具表。选中调用不会被执行。这是本地确定性判分的子集。 |
| τ-bench retail 改编 | 用官方零售任务 62、68 的模拟订单、商品和答案，改写为中文用户给私人助理的只读请求，走真实附件和 read_file。按原题期望数值核对，续航必须带单位。这里没有模拟身份验证、取消订单或完整用户策略。 |
| LongMemEval 检索 | 从 Oracle 版中取六个题类各前两题，每题保留提供的上下文，按题 ID 固定加入 12 段其他公开会话作干扰。通过产品的候选、审核与全文检索流程，把每段会话视为一条记忆。按官方证据会话 ID 计算 Top-5 证据覆盖及完整覆盖率。 |
| LongMemEval 最终回答 | 另选 5 个答案为整数的公开问题，向真实对话提问。输入可供审核的会话及日期，每段摘要只取前 300 字。问题、相关会话标签和参考答案不参与建库。答案必须是与参考值相等的整数。各题记录调用工具、步数、首段文字与 token。两组 LongMemEval 均采用缩小的语料，与完整 S/M 榜单分开报告。 |
| 个人记忆 | 读取 ZIP 里三个结构化档案，并用合并 Markdown 对照，另行走一次合并文档预览。在临时数据库中模拟候选审核、重复导入、中文自然问句检索及负对照。相关章节由预先指定的来源档与证据标记确定。另从结构化档案检查当前事实、历史状态及一页摘要。无模型、无向量端点、无外部裁判。 |
| 功能回归 | pytest 与 Vitest 的原生断言。浏览器操作核对已渲染页面、键盘焦点、草稿、附件可见性，后台场景核对 SQLite 状态、决策与投递。定时与流式输入使用可控时钟或本地模型事件。 |

公开题库版本与 SHA-256 在 [sources.py](sources.py)。既有仓库修复基准入口为 `python -m kore_next.benchmark`，支持 SWE-bench Verified 和 FeatureBench。它依赖 Docker 引擎和下游官方评分流程。

编程题来自 [OpenAI HumanEval](https://github.com/openai/human-eval)。工具题来自 [Berkeley BFCL](https://gorilla.cs.berkeley.edu/leaderboard.html)。零售任务来自 [τ-bench](https://github.com/sierra-research/tau-bench)。记忆会话来自 [LongMemEval](https://github.com/xiaowu0162/LongMemEval)。更新器用例依据 [SemVer 2.0.0 第 11 条](https://semver.org/spec/v2.0.0.html#spec-item-11)。
