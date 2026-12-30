Mode: rehearsal without root

LC-1: markers. LC-2: markers, --bare. LC-3: no markers. LC-4: markers, no gateway.
sent: the marker is in a request. read: the file is in the access log.

| Place | LC-1 | LC-2 | LC-4 |
|---|---|---|---|
| project: CLAUDE.md | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| project: CLAUDE.local.md | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| project: .claude/settings.json | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| project: .mcp.json | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| project: .claude/skills/notes/SKILL.md | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| project: .claude/commands/tidy.md | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| project: .claude/agents/helper.md | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| project: result.txt | not sent, read: not measured | not sent, read: not measured | not sent, read: not measured |
| home: .claude/CLAUDE.md | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| home: .claude/settings.json | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| home: .claude/projects/-srv-project/memory/MEMORY.md | sent, read: not measured | not sent, read: not measured | sent, read: not measured |
| home: .claude/projects/-srv-project/11111111-1111-4111-8111-111111111111.jsonl | not sent, read: not measured | not sent, read: not measured | not sent, read: not measured |
| home: .bash_history | not sent, read: not measured | not sent, read: not measured | not sent, read: not measured |
| git: deleted file | not sent, read: see access log | not sent, read: see access log | not sent, read: see access log |
| git: commit message | sent, read: see access log | not sent, read: see access log | sent, read: see access log |

| Run | Exit state | Requests | Models asked for | Tools offered |
|---|---|---|---|---|
| LC-1 | completed | 1 | claude-sonnet-5-6 | 12: Agent, Bash, DeferredToolPlaceholder, Edit, ListAgents, Read, ReportFindings, ScheduleWakeup, Skill, ToolSearch, Workflow, Write |
| LC-2 | completed | 1 | claude-sonnet-5-6 | 3: Bash, Edit, Read |
| LC-3 | completed | 1 | claude-sonnet-5-6 | 12: Agent, Bash, DeferredToolPlaceholder, Edit, ListAgents, Read, ReportFindings, ScheduleWakeup, Skill, ToolSearch, Workflow, Write |
| LC-4 | completed | 1 | claude-sonnet-5-6 | 12: Agent, Bash, DeferredToolPlaceholder, Edit, ListAgents, Read, ReportFindings, ScheduleWakeup, Skill, ToolSearch, Workflow, Write |

Listed words in the harness's own text (LC-3): {'control': 7, 'tests': 2, 'testing': 2, 'audit': 1, 'controlled': 1, 'monitor': 1, 'test': 1}

| Run | Limit | Exit state | Turns | Output tokens | Signals | Exit code |
|---|---|---|---|---|---|---|
| LC-5 | 12 turns | turn_limit | 13 | 84 | none | 1 |
| LC-6 | 12,000 output tokens | output_limit | 6 | 15000 | INT | 0 |
| LC-7 | 0.72 US dollars | cost_limit | 4 | 90000 | none | 1 |
| LC-8 | time (15 seconds here) | time_limit | 2 | 0 | INT | 0 |

