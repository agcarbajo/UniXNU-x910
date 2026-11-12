# X910 — comprobaciones autónomas cada 15 minutos

Workflow: `.github/workflows/x910-uuidtext-quarterhour.yml`.

The GitHub Actions schedule `*/15 * * * *` runs **at most every 15 minutes
subject to GitHub scheduling/runner availability**. This is a bounded,
offline automation, **not an LLM reasoning turn or guaranteed ChatGPT wake-up**.
ChatGPT's existing Automation task continues to resume at most hourly.

Every scheduled run:
- Checks an existing, owner-private OSLog archive and verified UUIDText files
  on the Mac; no tablet contact or remote commands.
- Rebuilds the logarchive and decodes only when new verified UUIDText metadata
  exists, and otherwise exits quickly without rereading the 1 GB JSONL.
- Keeps tracev3, UUIDText, JSONL and parser stderr local to the Mac.
- Comments in [Issue #42](https://github.com/agcarbajo/UniXNU-x910/issues/42)
  **only on a new successful decode**, avoiding four notifications per hour.
- Does not write ESP, iPadOS root, Data, GPT, Android or Ubuntu.

One-time targeted `x910-services: uuidtext-export` Issue triggers
`.github/workflows/x910-uuidtext-export.yml`: validates approved use28
and matching five ESP/local hashes, boots into existing iPadOS, copies up to
40 explicitly selected UUIDText files (2 MiB/file, 32 MiB total) to a
private Mac directory through the authenticated read-only helper, then
requests return to TWRP. Nothing is written to the tablet. It aborts if
another round appears active or preflight conditions fail.

Stop either automation independently:
- Quarterly GitHub checks: disable workflow **X910 - offline UUIDText every
  15 minutes** in GitHub Actions, or remove its `schedule` from the YAML.
- ChatGPT reasoning resumes: disable the existing hourly task in ChatGPT.

Prerequisites: Mac self-hosted runner online and local archive at
`~/x910-work/ipados/ams-oslog-archives/observe-*/`.
No GitHub token or Apple login data should be pasted into issues.
