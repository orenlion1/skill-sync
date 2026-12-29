# Continuous Integration

How to put the ownership contract in a repository's CI: a gate that fails on audit
findings and suggests a correction for each, and an optional agent that applies them. Adopt
the gate under the target repository's own authorization and review path, after `check`
passes locally.

## Compare CI coverage

Before editing, inspect the target workflows and branch protection. Give the user a short
comparison covering each row below, even when the request mentions only the gate. Mark each
capability **already present**, **included**, **optional and deferred**, or **blocked**.
Cite the job or step for existing coverage. For a blocker, name the missing evidence or
prerequisite and the operation it prevents.

| Capability | What to verify |
| --- | --- |
| Contract check | The required job runs `ownership.py check` on pull requests. |
| Blocking audit | The job runs `audit --fail-on-findings` with `if: always()` and propagates failures. |
| Suggested corrections | Reviewers can see the job summary and file annotations even when the contract check fails. |
| Optional agent fix | Inspect the active workflow, opt-outs and secret names only. A bundled template alone does not enable fixes. |

A gate request alone leaves the optional agent deferred if absent. Explain that enabling it
requires `ANTHROPIC_API_KEY`, can incur model charges and grants permission to push commits
and comment on same-repository pull requests. Mention the [token choice and rerun behavior](#agent-fix).
Preserve existing automation. Continue with the gate without waiting for an optional decision.

## Adopt the gate

1. Confirm the repository carries this skill and `check` passes:
   `python3 skills/skill-ownership/scripts/ownership.py check --repository .`
2. Run `python3 skills/skill-ownership/scripts/ownership.py audit --repository . --fail-on-findings`.
   Clear every blocking finding first, following the [refactor workflow](refactor.md); a gate
   added while it fails blocks every pull request.
3. Find the workflow and job that branch protection already requires. Add the two steps from
   [the gate template](../templates/workflows/skill-ownership.yml) to that job, so the gate
   blocks merges without a new required check. Only when no such job exists, copy the
   template as `.github/workflows/skill-ownership.yml` and ask the repository's owner to
   require its `Skill Ownership` check.
4. Keep `if: always()` on the audit step. A broken routing table fails `check` too, and a
   skipped audit prints no corrections.
5. Follow the repository's conventions for the copied text: pin each action to a full
   commit SHA where its other workflows do, and match its runner and Python version.
6. Open a pull request and confirm the new steps ran and passed on it. Revisit the comparison
   in the handoff. Distinguish configured capabilities from observed results. A clean audit
   exercises neither failure annotations nor a live agent fix. Report skipped steps and any
   remaining setup without triggering a paid run for verification.

## What a failure shows

`audit --fail-on-findings` exits 1 on a blocking finding. It prints the audit, then
`## Suggested corrections`: one proposal per finding with its refactor-workflow step, and
for an unrouted skill the routing row to add. Under GitHub Actions it writes the same text
to the job summary and annotates each finding on its file and line in the pull request.
`--format json` adds `corrections` and `blocking_findings` for tools.

A naming advisory is suggested as a warning and never blocks; policy coverage advice
appears in the report only, without an annotation. The scripts report and never
rewrite prose: a suggestion is a proposal to review, and an agent or a person applies it.

## Reviewed exceptions

The section classes are a heuristic. When a reviewer finds that a section the audit calls
workflow only states limits, list its title under `audit_reviewed_sections` in
`policy/root-contract.json`, as [policy schemas](policy-schemas.md) describes. That is a
reviewable policy change; never use it to keep steps in a root file.

## Agent fix

[The fix template](../templates/workflows/skill-ownership-fix.yml) runs an agent on a
same-repository pull request whose audit has a blocking finding. The agent applies the
refactor workflow with file tools only; a second job pushes one commit to the pull request
branch only when the audit then passes, and comments on the pull request either way.

It runs by default once adopted. To adopt it:

1. Copy the template as `.github/workflows/skill-ownership-fix.yml` and pin its actions. Where
   the repository restricts which actions may run, also allow `anthropics/claude-code-action`
   and the `oven-sh/setup-bun` version it uses.
2. Ask the repository's owner to add the `ANTHROPIC_API_KEY` secret, from a workspace of its
   own with a spend limit. Without it the job reports that it was skipped and changes nothing.
3. Tell the owner how to opt out: set the repository variable
   `SKILL_OWNERSHIP_AGENT_FIX` to `off`, or add the label `no-agent-fix` to one pull request.
4. Tell the owner that a push made with the default token starts no workflows, so required
   checks do not rerun on the fix commit until the pull request is closed and reopened. A
   fine-grained token with contents write, stored as the secret `SKILL_OWNERSHIP_FIX_TOKEN`,
   makes them rerun.

Pull request text can carry instructions aimed at the agent, so the two jobs stay separate.
The agent's job has a read-only token and file tools scoped to the checkout; never give it a
write permission or a bare `Read`, `Edit` or `Write` rule, which also reach the runner's own
files. The push job never runs the agent and treats its patch as untrusted.

The [`workflow-copies` check](carrying.md#what-the-workflow-copies-check-enforces) fails while
the copy differs from the carried template, so later fixes reach it with each update.

Its limits are deliberate. It skips forks, which get no secrets. It audits with the base
branch's copy of the checks, so a pull request cannot weaken its own gate, and it does
nothing until the adoption is merged. It discards a fix that touches anything except the root
files, other skills and eval cases, or that adds a symlink, and it never fixes its own fix
commit twice. Review the pushed commit
like any other: the agent moved prose, and only a reader can judge that the meaning held.
