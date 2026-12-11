# Agent / contributor instructions

- Work on dev or feature branches targeting dev. Main is reserved for stable releases. Do not run or add automatically triggered GitHub Actions without maintainer approval.
- Update English and Russian documentation together, including implementation status. Never invent links or trace evidence.
- Prefer portable, testable code; add regression tests for fixes. Keep analysis deterministic and LLM-optional.
- Read-only by default; explicit authorization for builds, repository downloads, device control, code changes to analyzed projects and external network access.
- Never publish corporate code, actual device identifiers, private URLs, credentials, screenshots or logs. Use synthetic fixtures.
- Core GPL-3.0-only; independent SDK/skills Apache-2.0 only with explicit license. Do not link embedded SDK to GPL core.
- Report tests actually executed, limitations and unresolved cases. Do not label planned features implemented.

- Maintain stable acceptance IDs in docs/en/testing.md and docs/ru/testing.md. Record only actually executed tests with evidence; keep unverified acceptance OPEN. Never treat planned features or mock tests as live validation.
- Method/HTTP execution is separate from read-only graph queries; approval and isolation required. Follow authentication and design-system ADRs; no plaintext credential fallback or unreviewed live replay.
