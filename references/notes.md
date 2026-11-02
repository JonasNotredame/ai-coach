# Optional, exactly approved activity comments

The only external write is appending one comment to a readable completed
activity owned by the authenticated athlete. This is not permission to
publish plans, upload workouts, change descriptions, edit/delete comments
or write wellness/settings. Old connector permissions do not apply.

Most subjective/life context belongs in the private profile/dated record.
An activity comment is useful for short session-specific feedback such as
"Felt weak during 3x10." Preserve the athlete's meaning; do not invent
exercise names, loads, RPE, causes or medical explanations. Activity comments
may be visible to others according to Intervals sharing/coaching settings;
do not include sensitive life details by default.

## Propose, approve, append

1. Identify one readable activity, not a Strava stub or a guessed match by time.
   If identity/ownership is unverified, keep feedback private instead. This
   feature deliberately does not support Strava targets; it is not a workaround
   for source restrictions.
2. Write only the proposed text into a private `.txt` draft inside
   `AI_COACH_DATA_DIR`, then prepare the proposal:

   ```bash
   "$PYTHON" scripts/notes.py propose ACTIVITY_ID --input "$DATA_DIR/note-input.txt"
   ```

   Here `DATA_DIR="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}"`; use the private
   runtime from [local setup](onboarding.md#local-python-setup).
   Existing unresolved attempts block new proposals.
3. Show the user the **exact text**, **activity ID**, **local date/time** and
   **sport**, plus the visibility warning. Ask for explicit approval of that
   particular comment/target using the agent's question tool. General feature
   approval, memory permission, feedback alone, or a hash is not human approval.
   A changed target/text needs a new proposal and approval.
4. Only after approval, use the returned exact proposal revision:

   ```bash
   "$PYTHON" scripts/notes.py post --approved-sha SHA
   ```

   Approval expires after 24 hours and is invalidated by changed credentials
   or target metadata. The script binds the approval to the proposal; it cannot
   independently prove that a human approved it. Agent compliance is required.
5. Report `verified` as "matching comment verified in Intervals", with the
   message ID. `already_present` means no new POST was made. Do not claim any
   other state is a successful save. Remove only your specific temporary draft.
   This remote append cannot be undone by restoring a local version.

## Uncertain sends: never retry blindly

The private proposal and transitions are versioned. Before the single POST,
the script records an uncertain attempt using a revision-guarded save, so
concurrent invocations or a crash cannot silently reuse the same approval.
Only `content` is posted; returned chat/account metadata is discarded.
Read-back must match the message ID, exact text and authenticated author.

After a timeout, invalid response or failed read-back, inspect and reconcile:

```bash
"$PYTHON" scripts/notes.py show
"$PYTHON" scripts/notes.py reconcile
```

Reconciliation uses GET only. If a timeout yielded no message ID, a unique
matching athlete comment establishes that the text exists, **not** which
request created it. No match is not proof of failure; keep it uncertain,
inspect Intervals manually and do not resend or reset the private state to
bypass the safeguard. Unresolved uncertainty intentionally blocks later
proposals. More than 100 returned comments or ambiguous matches require
manual review, not a claim that the history was fully searched.

The API shape is documented; actual writes are tested with mocks, not a
real athlete comment. Do not post a test comment without separate exact
target/text approval. Reads and ordinary reports never trigger this workflow.
