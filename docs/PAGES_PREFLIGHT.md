# Read-only Pages release preflight

WAHA's source is in `site/`. A Pages commit stores the contents of that directory at the root. A source commit, a Pages commit and a checked deployment are three different things.

From a local clone, pass the **full commit SHA** that was reviewed:

```text
python scripts/pages_preflight.py --source <full-reviewed-source-sha>
```

The check reads that commit's Git objects, not the working directory or whichever branch is open. It reports the exact tree that a Pages commit should contain and checks that the core pages, assets, voice notes and every dashboard time-lapse frame declared in the pinned summary exist as nonempty regular files. A tag, branch name, short hash, incomplete object store, missing/empty required file, symlink or submodule fails the check. The files it lists are not a secret scan or a browser test.

To compare with an **already available local** Pages or preview commit, pass its full SHA too:

```text
python scripts/pages_preflight.py --source <full-reviewed-source-sha> --pages-commit <full-local-pages-sha>
```

A match means that commit's root tree is byte-for-byte the reviewed projection, including file modes and paths. A mismatch returns a nonzero exit and reports the expected and actual tree hashes. This does **not** tell you what GitHub is currently serving: a locally cached commit or reference may be stale. The check does not fetch, create a commit or branch, change your files, or publish anything.

This preflight is intentionally separate from the existing publishing script. A passing check does not bind that script to the input SHA. Do not use it as evidence that anything was published.
