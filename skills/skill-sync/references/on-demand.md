# On-demand refresh

Match the whole agent request before routing a shorter prefix. Scope these requests to
the named receiving checkout or the current repository when unambiguous. Read the
[distribution contract](distribution.md) and use a separate, verified stable Skill Sync
CLI with multi-lock `check` and offline `verify` support (0.1.14 supports both).
Keep the runner fixed through the operation, even when updating Skill Sync itself.

| Agent request | Action and stopping point |
| --- | --- |
| `get latest` | Leave this to the host's Git workflow. Fetch and fast-forward the checkout only when safe. Never refresh carried skills. |
| `check upstream` | Inspect all locked catalogs online, report results and stop without changing the receiver. |
| `get latest upstream` or `sync skills from upstream` | Check, preview, apply and validate the selected updates locally. Leave the changes unstaged and uncommitted. |
| `get latest upstream; push and merge` | Refresh on a task branch and deliver only that change through the host's protected PR process. |

Keep the receiving branch and sibling repositories in place. Do not adopt new roots,
schedule future runs, release or publish. Treat an explicit narrower request
as a scope limit. Never infer delivery from a standalone refresh.

## Check every lock

Run from the receiving root with `cli` pointing to the verified `scripts/skill_sync.py`.
Inspect the JSON and exit status even when the status is nonzero.

```sh
python3 "$cli" check --repository .
```

Report each catalog's publisher, installed and latest versions, selected packages with
changes, drift and any unavailable results. A newer tag with identical selected content
is current. Exit 0 ends all modes without writes or an empty PR. Exit 3 permits a refresh
only when requested. On error (1), undeclared drift (4), missing locks or an unverified
source, stop the entire refresh before writes. Identify the blocking catalog. Offline
verification alone cannot establish freshness.

## Refresh the selected packages

1. Preserve existing edits and private files. For delivery use a clean branch from the
   verified remote base in a separate worktree and repeat the check there. For a local
   refresh stay in the requested checkout. Stop on affected local changes or collisions.
2. Preview **all** catalogs reporting `update-available` before applying any. For each
   result take `publisher`, `version` and `sha` from its `upstream`, `target` and full
   `commit` fields. Run the preview below. Compare the preview with the check,
   including roots, dependency closure, changed paths and host inputs. Review upstream
   changes to declared adaptations and preserve their local bytes. Disclose dependencies,
   affected packages and host requirements. Check for overlapping claims across the previews.
   Stop on conflicts or changed inputs.

   ```sh
   python3 "$cli" update --repository . --upstream "$publisher" --to "$version" --expect-commit "$sha"
   ```

3. After reviewing every preview, apply each reviewed release as shown below.
   Never substitute a newer release or edit a lock by hand. Each catalog applies
   independently. On a failure stop, report any already-applied catalogs and leave the
   changes available for review. Do not deliver a partial result.

   ```sh
   python3 "$cli" update --repository . --upstream "$publisher" --to "$version" --expect-commit "$sha" --apply
   ```

4. Run `python3 "$cli" verify --repository .`, repeat the online check and compare the
   diff, installed versions and commits with the reviewed set. Report newer releases
   separately. Run the host's required tests and skill quality gates. Stop on failure.
   Report the local changes and checks, then finish unless delivery was requested.
5. For authorized delivery the agent handles Git outside the CLI. Review the scoped diff,
   run disclosure checks before pushing, and open a PR. Require the host's protections,
   checks, approvals and resolved threads on the exact reviewed head. Revalidate after a
   base or head change. Merge through the protected path and verify the remote merge,
   carried files and locks. Report the PR and merge commit separately from local checks.
