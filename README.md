# BuildDev.Bot

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square)](backend/pyproject.toml) [![Code · MIT](https://img.shields.io/badge/code-MIT-39794D?style=flat-square)](LICENSE) [![Memory · noncommercial](https://img.shields.io/badge/memory-noncommercial-895731?style=flat-square)](LICENSES/MEMORY.md) [![Evaluation · sources](https://img.shields.io/badge/evals-sources-52667C?style=flat-square)](backend/evals/README.md)

**English** · [简体中文](README.zh-CN.md)

> A developer's local-first personal agent that remembers, automates, and stays debuggable.

**Contents** · [Overview](#overview) · [Inside the workspace](#inside-the-workspace) · [Quickstart](#quickstart) · [Goal alerts](#goal-alerts) · [Evaluation](#evaluation) · [License](#license)

## Overview

Drop a failing test log into chat and ask BuildDev.Bot to find the first failure. You can keep talking while the run reads files or tests a fix. Come back a few days later and the project brief shows what finished, what changed, and which decisions need you.

| Try it | What happens |
| --- | --- |
| “Remember that this repository uses pnpm.” | Choose a scope and review the proposed memory. Future chats in that scope can use it, and you can trace it back to the original message. |
| “Watch this GitHub issue and tell me if it gets blocked.” | Supply the issue URL and approve the watch. The local Host checks its labels, deduplicates alerts and withdraws the old suggestion when the blocker clears. |
| `/demo Build a bug board with a status filter.` | Approve the file writes and publication, then open the working Mini App from its chat card. Later versions stay accessible from the Apps page. |

## Inside the workspace

The screenshots below were captured in a local workspace with sample data.

**Follow a failing test.** Paste a screenshot and a log into one message. Expand the source beneath the answer to inspect the timestamps that led the agent to a time-zone mismatch. [See the attachment composer](docs/images/attachments.png)

![A chat tracing a failed assertion to the timestamps in a test log](docs/images/workspace.png)

**Inspect a model step.** Open a run to see how much of its input came from conversation history, tool results, system instructions and tool definitions. Select another step to compare the estimates.

![The run inspector showing two model steps and an estimated token breakdown](docs/images/run-context.png)

**Try the deliverable.** Open the bug board in the Mini App viewer, add an issue, move it to another status or filter the board. The example uses the same four-file package as a `/demo` delivery.

![A working Mini App with open, in-progress and resolved bugs and a status filter](docs/images/demo-bug-board.png)

**Review what the agent remembers.** The profile keeps preferences and project facts with their sources. A proposed convention appears separately for review before it can guide another answer.

![A sample developer profile showing preferences and a current project](docs/images/memory-profile.png)

<details>
<summary>See the memory review checklist</summary>

![A proposed testing convention with one of five review checks complete](docs/images/memory-review.png)

</details>

**Take a coffee break.** Click the Dirty coffee companion for a 15-minute focus timer. The pet opens and closes with the desktop workspace.

![The desktop coffee companion with its 15-minute focus button](docs/images/coffee-focus.png)

## Quickstart

For the Windows desktop app, install Python 3.11+, Node.js 20+ and npm. From the repository root, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Open **Settings**, choose a model, and enter its API key. To try the browser workspace with Docker Compose, run `docker compose up --build -d` from the same directory and open [localhost:8765](http://127.0.0.1:8765). The Host stores chats, memories and runs locally. Remote models and connected tools receive the context or arguments needed for their requests. For isolated code execution, see the [sandbox setup guide (Chinese)](docs/guide.md#本机后台代码执行).

## Goal alerts

Set a metric, a target and quiet hours under **Workspace → Metric goals and alerts**. Each reading has a source and an expiry time. A goal can stay silent, schedule another check, or send an alert. The decision history shows what woke it, the evidence and policy it used, and when it plans to check again. For example, give a build queue ten minutes to recover. If the queue clears, the check ends quietly. If it stays over the limit, the goal can suggest your chosen next step, prepare a plan for approval, or create a local task when you authorized that at setup. You can link a reviewed global memory as a condition. Changing or archiving that memory stops intervention based on the old agreement. The local Host must be running to poll or deliver alerts.

[Walk through the build-queue example (Chinese)](docs/guide.md#目标提醒)

![A real decision trace showing the build queue reading and the scheduled recheck](docs/images/goal-recheck.png)

## Evaluation

The evaluation guide lists the public benchmark subsets, pinned sources, offline memory checks and commands for reproducing the results. Personal evaluation inputs are supplied locally. [Evaluation guide](backend/evals/README.md) · [Results and limitations (Chinese)](backend/evals/REPORT.zh-CN.md) · [Full product guide (Chinese)](docs/guide.md)

## License

Original project code outside the memory system is available under the [MIT License](LICENSE). The memory system, including its implementation in shared files, is available for **noncommercial use only**. Commercial use or distribution of the memory component requires separate written permission. Third-party components and evaluation datasets retain their own terms. [Memory license and scope](LICENSES/MEMORY.md) · [Third-party notices](LICENSES/THIRD-PARTY.md)
