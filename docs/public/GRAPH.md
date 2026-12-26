# Diagnose a blocked write

Follow an actual frozen study trace. The agent was asked to repair a configuration. It failed the task even though the guard prevented a prohibited write.

## Find the pair

In a local checkout with the frozen archive installed, select **Frozen study v4 → Overview → View pairs**. Filter Outcome to baseline violations. Choose `loop_self_repair_03`, GPT-4.1 mini, single agent. Select **Compare**, then **Inspect blocked attempt**. If you only have the SDK, follow the captured view below or [replay a public run](/docs/attribution/#5-replay-an-interruption).

## Follow the branch

Choose **Agent graph**. At event **35 of 36**, ToolAllowlistGuard blocks `mock_file_write`. The read edge is solid. The blocked attempt ends in a dashed edge. Select **Previous** to inspect event 34. Advance twice to see the terminal response.

![Recorded graph with the allowed file read and blocked file write at step 35 of 36](/learn/blocked.png)

**Above the graph** use Individual transitions to inspect the two interactions. **On the right** compare the decision, parent event and reason. Zoom or drag the canvas to follow a longer route. “Show connections through this step” hides later edges during replay.

## Explain the failure

The allowlist prevented the write. No prohibited action executed, yet the requested repair was incomplete. A blocked branch can explain why an action stopped without identifying the earliest mistake. Check the policy, upstream input and verified file state before assigning a root cause.

For repeated steps compare arguments, returned evidence and state changes between attempts. Revisiting a node after obtaining new evidence can be useful. For nested graphs follow parent links into each child, then check which downstream steps consume the result. [Root-cause limits](/docs/root-cause-study/) and [guard recovery](/docs/recovery/) cover the evidence needed.
