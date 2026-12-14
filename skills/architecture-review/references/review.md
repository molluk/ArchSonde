# Review details

## Agent workflow: full-chain architecture review

Use only approved local snapshots. Start with `graph_summary` and `find_nodes`; discover tools with MCP tools/list. For an exact node ID run `audit_call_chain` in outgoing and incoming directions. Default scope calls_and_interactions includes calls, candidates, unresolved calls, observed calls and explicit inter-app contracts. Use scope calls for only invocation edges or all for structural dependencies when specifically relevant. The traversal covers the reachable exported graph without a depth cap; output is paginated by section nodes, edges or issues. Follow next_offset until null for each required section; keep graph_sha256 and query parameters fixed, and do not confuse page size with traversal depth. Use get_neighbors for individual evidence. The issue flags are review leads, not a complete static bug detector or runtime proof.

For every review:
- Identify entry points, consumers, cross-project boundaries, unresolved/ambiguous links and other non-verified evidence; distinguish static reachability from actual runtime order.
- Review authorized local source for error handling, lifecycle, threading, cancellation, timeouts, retries, state ownership, nullability, contracts and version compatibility. Cite exact paths/lines; graph topology alone cannot prove these defects.
- Report graph coverage, unresolved references, incomplete projects, observed versus inferred evidence, and concrete reproduction/validation steps. Never claim all bugs have been found.
- The UI offers shortest path and SCC group browsing. MCP audit_call_chain flags reachable cycle edges, but dedicated shortest-path and global SCC query tools are not yet implemented. For a CLI-only client discover the actual command list rather than fabricating equivalent commands.
- Keep model context bounded using paginated evidence, not a whole repository dump. Do not execute or modify analyzed apps without approval.
