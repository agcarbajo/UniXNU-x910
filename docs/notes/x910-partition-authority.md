# x910-partition-authority

> Which X910 partitions Claude may write without asking (owner, 2026-11-05): ESP 512 MB + ipadosroot yes; Android/Ubuntu never

Owner (2026-11-05 ~02:00, before sleeping): may replace iPadOS 17 by 27 whenever judged necessary, and may modify the 512 MB boot ESP (sda36) and the big `ipadosroot` partition (GPT 37) as needed, without asking. Never touch Android (userdata sda34 and other Android partitions) nor Ubuntu (linuxroot sda35). Running upstream `./unixnu fetch` is allowed. Do not ask for confirmation again.

**Why:** owner explicitly granted it so autonomous iPadOS 27 work is not blocked overnight.
**How to apply:** writes still go through verified project tools with preimage/readback checks; boot (sda21) only via flash_from_twrp.py when needed. Any 27 storage driver must be patched to select `ipadosroot`, never `userdata`. See [x910-overnight-goal](x910-overnight-goal.md), [no-confirmation](no-confirmation.md).
