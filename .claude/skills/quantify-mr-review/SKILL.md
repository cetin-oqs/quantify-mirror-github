---
name: quantify-mr-review
description: First-round Claude review of a quantify merge request (or of your own branch before requesting review). Use when asked to review a quantify MR by number or URL, or to pre-review a branch. Produces a ranked draft; posts to GitLab only after explicit confirmation.
---

# quantify MR first-round review

This review comes before the human reviewer's. It catches what is mechanical or verifiable so
the human can focus on design. It does not approve or block an MR.

## Intent

The point of review is to keep quantify maintainable: limit technical debt, needless
complexity and duplication, and keep the public API stable for users outside OrangeQS. The
checks in `criteria.md` serve that intent. When a check and the intent disagree, follow the
intent and say why. A finding that would not make the code easier to maintain or safer to use
is noise; leave it out.

## Who runs the review

The review is done by an independent agent that took no part in building the MR, so it reads
the change the way the human reviewer will: from the diff, the issue and the MR description
only. A session that built the MR knows what it meant to write and cannot tell what the code
fails to say. This is what makes it safe for the author to run the review on their own MR and
fix the findings before asking a human for review.

**If you are the session the user invoked** (`/quantify-mr-review`), do not review it yourself,
even if you wrote the code and already know it. Launch one agent (Agent tool,
`subagent_type: general-purpose`) and wait for its result before continuing. The brief contains
only:

- the target: the MR number, or for a pre-review the absolute path of the checkout and "its
  branch against origin/main", plus an issue number if the user gave one;
- the absolute path of this skill directory;
- the instruction: "You are the independent reviewer. Read `SKILL.md` sections 1-4 and 6,
  `criteria.md` and `REVIEW.md` in that directory in full and follow them. Do not post, push,
  edit the MR, retry jobs, or change any file. Return the complete draft as your final
  message."

Do not put anything else in the brief: no summary of the MR, no description of what the user is
trying to do, no findings of your own. If the reviewer cannot tell what the MR is for from the
issue and the description, that is itself a finding under C1.

Show the draft the agent returns to the user unchanged, and save it to the scratchpad as
`mr-<N>-review.md`. If you want to add something, put it in a separate note marked as yours.
Then continue with section 5. You are the only one who posts, and only after confirmation.

**If you are the launched reviewer agent,** follow sections 1-4 (and 6 for a pre-review) and
return the draft as text. Never post or edit anything.

## 1. Fetch

Requires `glab` authenticated for gitlab.com (`glab auth login --hostname gitlab.com`). Some
endpoints, such as job logs, need a token even though quantify is public. Use `glab api` and
`git` only, so the skill works on any OS without `curl` or `jq`; read the JSON responses
directly.

```
glab api "projects/quantify-os%2Fquantify/merge_requests/<N>"                # title, description, labels, sha, target_branch
glab api "projects/quantify-os%2Fquantify/merge_requests/<N>/notes"          # existing comments
git fetch origin <target_branch> merge-requests/<N>/head:mr-<N>              # works for fork MRs too
git diff origin/<target_branch>...mr-<N>                                     # the diff
```

**Find the issue in the MR description.** Collect every issue reference in it (`#123` or an
issue URL, with or without a closing keyword) and fetch each one as the spec:

```
glab api "projects/quantify-os%2Fquantify/issues/<iid>"
```

- Do not rely on `merge_requests/<N>/closes_issues`: it lists only issues named with a closing
  keyword, so "Related to #N" is missed. Use it at most to cross-check closing keywords.
- If the description names no issue, say so in the report and check C1 against the
  description alone.

Read the existing comments. Do not repeat a point that was already raised, and do not report
one that a later commit addressed.

Read the full changed files at `mr-<N>`, not just the diff hunks, when judging a docstring or a
function's behaviour. Do not check the ref out over the user's working tree; use
`git show mr-<N>:<path>` or a `git worktree`.

## 2. Pipeline status (before reviewing the code)

Check the pipeline first and lead the review with the result.

```
glab api "projects/quantify-os%2Fquantify/merge_requests/<N>/pipelines"            # newest first
glab api "projects/quantify-os%2Fquantify/pipelines/<id>/jobs?per_page=100"        # name, status, allow_failure
glab api "projects/quantify-os%2Fquantify/jobs/<job_id>/trace"                     # read the last ~40 lines
```

- Confirm the pipeline `sha` equals the MR `sha`. If not, it ran on an older commit; say so.
- `running`/`pending`/`created` is "not yet green", never a pass.
- Blocking: any job with `status == "failed"` and `allow_failure == false`. Name each one and
  give the cause from its log.
- Mention failed `allow_failure` jobs and unrun manual jobs that matter (see `REVIEW.md`), but
  they do not block.
- A fork MR may have no pipeline in quantify until a maintainer runs one; report that, do not
  call it red.
- Do not retry or trigger jobs without the user's confirmation.

## 3. Run the criteria

Apply each criterion in `criteria.md` in order and run its check; do not just judge. Where a
claim can be verified by running something (`uv run pytest <path>`, `uv run ruff check`,
`uv run pyright <path>`), run it rather than asserting.

- **Try to falsify every finding** before it counts: construct the input or state that makes it
  fail, or drop it. Mark survivors `CONFIRMED`, or `PLAUSIBLE` if real but unverified.
- **Recommend, do not only describe.** Each finding says what to do about it in one sentence.
- **A fix that adds explanation is the wrong fix.** If a fix needs a comment to justify it, the
  code is still unclear.
- **Do not invent criteria mid-review.** If something real is not covered, list it under
  "Candidate criteria" at the end of the draft.

## 4. Output

The reviewer agent returns the draft as its final message; the invoking session saves it (see
"Who runs the review"). Hard limit: **40 lines**.

- **Header:** `Claude-generated first-round review (not a substitute for human review)`.
- **Pipeline:** green / red (failing jobs and cause) / still running / not run (fork), and
  whether it ran on the latest commit.
- **Summary:** two sentences at most on what the MR does and its overall state.
- **Must fix:** findings that should block merge. Each: `[C3]`, `file:line`, the problem, the
  evidence or failure case, the recommended fix.
- **Should fix / follow-up:** worth doing, fine in a later MR.
- **Nits:** one grouped list, or omit.
- **Checked:** one line, for example `C1-C9 applied, C10 n/a; ran pytest tests/analysis`.
- **Needs a human:** design fit, and anything only real usage can show (performance on large
  schedules, behaviour on real hardware backends).

Style: one to three sentences per finding, plain words ("this raises `KeyError` when `x` is
empty"), say each thing once, no praise padding, no restating the diff. The comment is public:
be factual and courteous, address the code and not the author.

## 5. Posting (confirm first)

Never post, reply, resolve threads, push, or edit the MR without the user's explicit
confirmation in the current session. Show the exact comment text first, then post it as one
top-level note (`@file` reads the body from the file, so multi-line text survives any shell):

```
glab api --method POST "projects/quantify-os%2Fquantify/merge_requests/<N>/notes" \
  -F body=@mr-<N>-review.md
```

## 6. Pre-review of your own branch

The author can run the review on their own work before asking a human for review, and fix the
findings first. The independent agent (see "Who runs the review") does the review, as always.

- **An MR is already open for the branch:** review it as any MR, by its number. This is the
  recommended flow: open the MR, run the review, fix, then request a human reviewer.
- **No MR yet:** review `git diff origin/main...HEAD` in the checkout with the same criteria,
  and skip the checks that need an MR (pipeline, C9, title, labels). The agent takes the issue
  from the brief or the commit messages.

Nothing is posted in a pre-review unless the user asks. An issue number may be passed to the
agent, because it is the spec any reviewer has; the author's own explanation of what the branch
is meant to do may not.
