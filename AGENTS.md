# X910 iPadOS 27 integration

Read README.md, porting.toml, and docs/history/ipados27-progress.md before changes.
Keep this profile and all generated outputs separate from ci-worktree and the
installed iPadOS 17 configuration. Root agent coordinates tablet access.

Never use sheng's userdata selector, partition bounds, touch wiring or display
reservations as X910 values. Do not patch Apple executables or weaken their
validation. Mark source compilation, host qualification and device observations
separately. Preserve Android, Ubuntu, GPT and existing Data.
