# Waystone releases

<!-- release linux/0.3.0-preview.4 -->
## Waystone 0.3.0 preview 4

`linux/0.3.0-preview.4` · released 2026-12-17T04:28:03Z · commit `aadc70c27b4a4df644408159633f8c0fe61cb2b8` · waystone 0.3.0

`waystone-skill-linux-0.3.0-preview.4.tar.gz` sha256 `b35ea0855dc49b8ffb69dbec1a93fc066d3e76fb767ed369670e5bcacec3eb7e`

### What's new

- Agent changes take effect at once. `waystone agent add`, `agent grant` and `agent revoke` apply to the running service when the command succeeds. You no longer restart it.
- A removed agent loses access right away, on connections it already has open too.
- `waystone service status --json` shows what the running service applies to each principal: `applied_generation`, `applied_revision` and `applied_carries`.
- If a change is saved but not confirmed, the command exits 1 with `not_applied`, and `error.acceptance_state` is `unknown`. [Check live enrollment](https://getwaystone.dev/docs/features/principals/#check-live-enrollment) before you act.

### If you are upgrading

- Replace the command and the service together, then restart the service. A store from preview 2 or preview 3 opens as it is, and agent changes you had not applied yet take effect at that start.
- Stop the old service before you change agents with the new command. The command refuses while an older service may still be running.
- A new Project still needs one restart. You can set up its agents before that, and the commands say `applies at next listener start`.
- If you edit `enrollment.json` by hand, the service does not start until you approve the change. Its message gives the command to run.

### Known issues

- If an agent's credential file is damaged and a change to agents is unconfirmed or was cut off, the service may not start. [Remove the damaged agent, or put its credential file back from a backup](https://getwaystone.dev/docs/features/principals/#revoke-a-worker-with-a-damaged-credential).
- A backup [cannot restore a whole store yet](https://getwaystone.dev/docs/server/files/#what-a-backup-can-restore). A copy in a new folder does not work, so never delete or replace a store folder you need. Preview 3 has the same limit.
<!-- /release linux/0.3.0-preview.4 -->

<!-- release linux/0.3.0-preview.3 -->
## Waystone 0.3.0 preview 3

`linux/0.3.0-preview.3` · released 2026-12-16T13:39:40Z · commit `db100bfdd8049f49750833766504a514c7640a5e` · waystone 0.3.0

`waystone-skill-linux-0.3.0-preview.3.tar.gz` sha256 `1eeee20915ba9cd33910386ab119f7ac7d5949a57ea835bfea40caba948ebc1e`

### What's new

- A close records how the Task ended: `waystone task close ID --file PATH --result succeeded` or `--result failed`.
- A Task can wait for other Tasks: `waystone task add ID --after OTHER`.
- The owner or the Job's coordinator can stop a Task and start it again, with a revised brief if needed: `waystone task pause` and `waystone task resume`.
- An Outcome names a result with a check fixed before the work starts: `waystone outcome add`, `outcome show` and `outcome verify`.
- The person who owns the work has their own class, `owner`. The owner reads everything, answers decisions, pauses Tasks and checks Outcomes.

### If you are upgrading

- Replace the command and the service together, then restart the service. Your existing store opens as it is.
- An owner enrolled by preview 2 still has the class `reader`. [Give the owner its class](https://getwaystone.dev/docs/features/principals/#the-owner-of-an-older-listener).
- If a Task closed by an older build has no result yet, [finish it](https://getwaystone.dev/docs/server/running/#finish-tasks-closed-by-an-older-build).

Start with the [Quickstart](https://getwaystone.dev/docs/quickstart/).
<!-- /release linux/0.3.0-preview.3 -->

<!-- release linux/0.3.0-preview.2 -->
## Waystone 0.3.0 preview 2

`linux/0.3.0-preview.2` · released 2026-12-01T14:06:49Z · commit `3bc8ccb02475ed634c0c6a2bd1168359a9234d40` · waystone 0.3.0

`waystone-skill-linux-0.3.0-preview.2.tar.gz` sha256 `8bc2ed8e321d05937beac1d27d7746c5f1046be5f41d4988753ee250111e3017`

Changes since `linux/0.3.0-preview.1` (2 of 4 merges reach the CLI, service or skill):

- Without login variables, the owner is the account's name. (3bc8ccb02)
- The docs flow works with the bare CLI, and every error says what to do next. (3005c4771)
<!-- /release linux/0.3.0-preview.2 -->

<!-- release linux/0.3.0-preview.1 -->
## Waystone 0.3.0 preview 1

`linux/0.3.0-preview.1` · released 2026-11-30T12:20:50Z · commit `d7247c3993e7921b6a084810e88fe5ea50e9e475` · waystone 0.3.0

`waystone-skill-linux-0.3.0-preview.1.tar.gz` sha256 `6085a1cdc58d33a323919adfa7368e3d5fc7dbd3cdb409c10245aa85587fa8f7`

Changes since `cbfc17dc4` (29 of 418 merges reach the CLI, service or skill):

- Tagged Linux releases, a checksummed skill installer, and the release script. (d7247c399)
- Waystone onboarding: install prompt, waystone skill, and a verified first Outcome. (2575cdd71)
- Every Task write is admitted by the same measure its reads use. (6fd0dd40b)
- Add-task to a busy Job: the service warns, and only it judges the confirmation. (f245ffa90)
- Settlement identifiers: one principal cannot occupy another's settlement step. (86c916452)
- Budget admission: a budget hold is never left Held without a way to recover it. (7171366ff)
- Job limits and the 100-Task Job: a Job holds 100 Tasks and refuses the 101st. (73d595888)
- Trace fix: a ticket or credential no longer reaches a client trace. (1b06320cd)
- Settlement Hosting slice: a restricted connection lets one principal's requests overlap. (39ebab7f2)
- Main becomes the service and its CLI, and the legacy tree moves to archive tags. (06cb2b496)
- Release artifacts, staged binaries, simulated SSH, secret scan, second reader and the command matrix. (33add8a40)
- "land" becomes "close"; the claim holder may close; task-closed carries its reference. (99f0ff186)
- Webhooks and the notifier. (9839f5c73)
- Decisions, messages, attribution and the answer rules. (76c1b0406)
- Binding routes and bind. (c461f725a)
- Status fold, named events, activity and pull subscriptions. (a07931ae2)
- Client boundary, Project tickets, and the job and task commands. (bc2047fe9)
- Listener mode, client enrollment and setup commands. (e0e093837)
- The waystone CLI's client foundation for the service. (e57b77f32)
- Claim leases, execution and decision waits, principal-attributed subscriptions, scoped loopback service. (ff737b760)
- Retention-4 S5 refusal oracle successor on current main. (7d36dbe26)
- Receipt-retention slice 3. (6eb73804e)
- S4-judgment-hooks core (1a, 1b, 1c): Decider/Answerer ports, typed Decisions, Reread, SDK contract fixtures for history-reading deciders; reread host deferred per owner; extension-boundary check takes an explicit base. (0be6e9f60)
- Fold kit agent-tree cost rollup. (cea6f9936)
- Fold kit cost per PR. (8951f1c2f)
- Fold kit usage import. (e1f3242d0)
- Fold kit prices: recipe-supplied rates, no defaults. (9be307196)
- Shared cap repair + trusted provisioning. (baa95e6e9)
- Shared authenticated L0/L1 seam and L0L1-PROVIDERS-R2 local bindings. (6d093a905)
<!-- /release linux/0.3.0-preview.1 -->
