# Connecting and using ArchSonde agent skills

[User guide](user-guide.md) · [Installation](getting-started.md) · [Skill catalog](../../skills/catalog.json)

## 2. Connect skills to an agent host

Skills are instructions and references, not executable tools or models. The CLI is the local implementation; MCP is an optional read-only adapter over a selected saved graph. The agent needs an approved shell/CLI or configured MCP, not both. No automatic installation, cloud upload or model dependency.

1. Update the trusted ArchSonde dev checkout. Install the CLI in an isolated venv (see installation), and use its absolute executable path. Verify `archsonde --help` and `archsonde tools doctor`.
2. Read the license and catalog. Install or register the entire skill directories, including references, not just SKILL.md. Load architecture-analysis first; add task-specific skills. Avoid duplicate IDs and overwriting existing local modifications. For DreamTeam or other hosts with a skills manager/import, select the complete directories via the host's documented local import or register the repository skills directory; allow their instructions, not arbitrary installers or scripts. Use the host's discovery list to verify names. Host-specific setup and compatibility are not certified.
3. Example for OpenCode (official [skills](https://opencode.ai/docs/skills/) and [MCP](https://opencode.ai/docs/mcp-servers/) docs). Run from an approved target project. Replace the sample absolute paths. Prefer a local configuration kept out of the target repository, or deliberately approve project config changes. For current OpenCode v2, the relevant JSON/JSONC fields are:

```json
{
  "skills": ["/absolute/ArchSonde/skills"],
  "mcp": {
    "servers": {
      "archsonde": {
        "type": "local",
        "protocol": "legacy",
        "command": [
          "/absolute/ArchSonde/.venv/bin/python",
          "-m", "archsonde", "mcp", "serve",
          "/absolute/private/graph.json"
        ]
      }
    }
  }
}
```

Merge into the existing configuration, do not replace unrelated fields. Older OpenCode versions use server names directly under mcp (without servers or protocol); use your installed client's schema. Alternative for local discovery: copy selected skill directories into .opencode/skills or ~/.config/opencode/skills, after checking for conflicts. Keep files updated from the same ArchSonde revision. Do not register remote skill URLs. `opencode mcp list` checks the connection; in the session ask the agent to load architecture-analysis using its skill tool and discover graph_summary. In other clients adapt the same executable/args to the client's stdio MCP schema. Actual client acceptance remains open.

4. Prepare the input graph explicitly: Studio Save graph or CLI:

```sh
archsonde graph gradle /approved/project --output /absolute/private/graph.json
archsonde mcp serve /absolute/private/graph.json
```

The second command is normally started by the client (stdio, no HTTP port; a bare terminal waits for protocol messages). For clients supporting command/args configuration, legacy Tk → MCP serve → Generate configuration returns the interpreter and argument array. Optional startup flags: --report REPORT (matching graph hash), --runtime-snapshot OBS and --runtime-images SET (requires OBS). All selected files must be approved; restart/reconfigure when changed. Unsaved Qt, raw logs and source text, device and arbitrary files are not accessible via MCP. Only metadata from validated screenshot bundles is exposed.

## 3. How agents should use skills

| Task | Load |
|---|---|
| Entry / routing | architecture-analysis |
| Java/Kotlin/Gradle/JVM/DEX | semantic-source-analysis |
| Android Intent, Provider, Binder / IPC | android-contract-audit |
| Screen, XML, Fragment, screenshot metadata | android-screen-mapping |
| Dependencies and cycles | dependency-audit |
| Logs, crashes and diagnostics | runtime-diagnostics |
| Call chain and review | architecture-review |
| Changes and affected consumers | change-impact |
| Git history, diff and blame | git-history |

Example agent task: “Load architecture-analysis, then architecture-review. On the selected graph, investigate the call chain from playNextEpisode, including advertisement and network-related links. Do not run builds, devices or modify files. Report evidence, exact node IDs, paths/lines and unresolved transitions.”

Agent workflow:
1. Confirm scope and permission; discover tools/list, or CLI --help. Read specialist references. Start with graph_summary, record graph_sha256, revision, complete and diagnostics. Do not load unrelated skills.
2. Find nodes using find_nodes with query, e.g. playNextEpisode. Select actual IDs; inspect get_neighbors, call_hierarchy (direction/depth), audit_call_chain (scope=calls_and_interactions, sections nodes/edges/issues). Page with next_offset until required scope is covered. For CLI use graph neighbors/hierarchy/audit GRAPH NODE. Use get_source_location only on selected static IDs. Do not equate a candidate with a confirmed runtime call.
3. For screens: list_screen_nodes root discovery → exact root branch; list_runtime_screens for imported tree → get_runtime_source_candidates with exact instance → optional list_runtime_screenshots with the same instance and observation_sha256 → get_source_location with selected static candidate. Runtime IDs differ from graph IDs. Unknown or duplicate matches remain explicit. Screenshot metadata does not expose pixels.
4. For logs: select a saved matching report, list_errors, get_error and follow candidate edges; raw log contents are not MCP outputs. For changes select the proper revision delta and use list_revision_changes; for Git use the git-history specialist. Read only approved input.
5. Deliver concise evidence report: scope, graph and observation hashes (where used), paths and IDs, confirmed static facts, candidate paths, unresolved steps, diagnostics, limitations, and proposed checks. Separate proposal from execution. Never invent missing evidence, treat a log absence as unused code, or auto-apply changes. Obtain explicit approval for new source reads, builds, network, device or exports.

Example MCP tool arguments (send through the client's tool interface; not shell commands):

```json
{"query":"playNextEpisode","limit":10,"offset":0}
```

for find_nodes; substitute returned ID below for audit_call_chain:

```json
{"node":"ACTUAL_NODE_ID","direction":"outgoing","scope":"calls_and_interactions","section":"issues","limit":10,"offset":0}
```

For MCP absent/unsupported, use CLI if permitted; never invent tools. The current catalog has 9 skills (entry + 8 specialties) and 22 read-only MCP tools. Verify dynamically. Maintainer task: read AGENTS.md, active roadmap and testing ledger before edits; keep dev, docs and skills synchronized. No automatic GitHub Actions. See [acceptance](testing.md) AGENT-01-M01 and S04-M03.

S04.4c: approved local ASF can be inspected with `graph runtime-fragment FILE`; export observation and screenshot bundle separately, then select both at MCP startup. list_runtime_screenshots returns imported_sdk_fragment_view, verified=false. No MCP access to ASF, device or pixels; no automatic capture. See user guide and screen skill.
