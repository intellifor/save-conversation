# Non-Authoritative Conversation Note Template

Use for discussions that have not yet become formal project specifications or when the active task lacks write permission for authoritative documents.

```markdown
# <Title>

- Status: NON-AUTHORITATIVE
- Date: YYYY-MM-DD
- Source: Sanitized distillation of reviewed `<harness-slug>` visible turns; raw transcripts are excluded from Git
- Dialogue Record: <relative Markdown link(s) to generated dialogue file or all split volumes>
- Authoritative Document: <relative link or TBD>

> This note preserves exploratory context and does not alter project scope, stage status, architectural decisions, or authoritative specifications.

## Context

<Why this topic was discussed; retain only context needed to understand the conclusions later.>

## Confirmed Decisions

- <Only items explicitly confirmed by the user that have not yet been merged into authoritative docs; write "None" if none.>

## Candidate Options & Rationale

- <Evaluated approaches and key trade-offs.>

## Rejected or Deferred Options

- <Options not chosen, why, and whether rejected or deferred.>

## Open Questions

- <Decisions still awaiting confirmation and who/what gate owns them.>

## Follow-Up Actions

- [ ] <Action item, target document, or verification step.>
```

Keep the `- Status: NON-AUTHORITATIVE` line and the six `##` headings exactly as written above (the body may use the repository's working language); `export_dialogue.py --verify` fails when any of them or a dialogue volume link is missing. Replace all placeholders, link every generated dialogue volume using relative links, and sanitize any sensitive references with `[REDACTED: <category>]` without citing local transcript paths or session IDs.
