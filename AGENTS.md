# Turning-CAM agent protocol

## Starting work

1. Read [AGENT_SYNC.md](AGENT_SYNC.md), check the working tree and confirm the requested base branch. Development currently targets `build/core`.
2. Fetch the base and check open pull requests for overlapping changes. Use a separate worktree or branch for independent tasks. Preserve uncommitted work.
3. For shared work, record the branch, owner, scope and affected files in the sync file. Coordinate overlapping edits through the existing pull request or with the operator. Local entries become visible to others only after sharing the branch.

## Testing and handoff

- Follow [BUILD.md](BUILD.md) and [QUALIFICATION.md](QUALIFICATION.md). Keep CAM dependencies isolated and use temporary files for write tests. Keep offline checks disconnected from HAL, LinuxCNC and machine hardware.
- Before handing off, update the branch entry with the code commit, checks run, failures or limitations and next action. Include a pull request link when available. Keep credentials, private paths and machine data out of shared notes.
- Verify branch and pull request status on GitHub before resuming. When work is merged or superseded, retire the entry on the next update. Preserve other active entries.
