# Contributing to MForce Enhanced Framework

We welcome reproducible bug fixes, Termux/Linux compatibility work, new
well-scoped modules, accessibility improvements, documentation, and privacy
reviews.

**Start here:** [Full contribution guide](social/how_to_contribute.md).

**First time here?** Follow [START_HERE.md](START_HERE.md) for a short visitor guide, a [filtered list of beginner-friendly issues](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22), and a six-step first-PR checklist.

## Good first issues

New to the project? Start with an open issue labeled
[`good first issue`](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).
These are small, well-scoped tasks that should not need deep knowledge of the
codebase. Other labels that help you choose:

- `up-for-grabs` — available for a contributor to pick up.
- `help wanted` — the maintainers welcome outside help on this issue.
- `difficulty:easy` and `size:small` — a simpler task or a small change.
- `type:docs` or `topic:docs` — a documentation change, often a good first
  contribution if you are still learning the project.

To pick your first issue:

1. Choose an issue that is not already assigned, and check that no open pull
   request already addresses it.
2. Read the issue, the files it mentions, and this guide before you start.
3. Leave a comment on the issue saying you would like to work on it, so two
   people do not duplicate the same work.
4. Keep the change focused on that one issue. If anything is unclear, ask on
   the issue instead of guessing — especially for anything security-related.

## Quick path

1. Review existing issues and the project's security and conduct policies.
2. Fork the repository and create a descriptive branch.
3. Make a focused change with tests and accurate documentation.
4. Run `python3 -m unittest discover -s tests -v`.
5. Submit a pull request using the [pull-request checklist](social/how_to_contribute.md#pull-request-checklist) and disclose material AI assistance.

Do not post secrets, private scan output, or vulnerability details publicly.
For sensitive findings, follow [SECURITY.md](SECURITY.md). For project data
handling, consult the [DSGVO data-handling notes](DSGVO/README.md).

- [Contributor credits](social/contributors.md)
- [AI usage policy](social/ai_usage.txt)
- [Code of Conduct](CODE_OF_CONDUCT.md)
- [MIT License](LICENSE)

## Third-party snippets and license headers

Before copying code, check the license at the revision you intend to use.
If permission or compatibility is unclear, ask a maintainer before opening
the pull request.

- Record the source URL, revision, file and author near the snippet. Note
  what you changed so the next contributor can compare it with the original.
- Preserve copyright notices, attribution and any required license text.
  Include the source and license in the pull request for review.
- If the license applies to the whole file, use its [SPDX identifier](https://spdx.dev/learn/handling-license-info/) in a
  comment near the top, in the language’s comment syntax. For example,
  a Python file covered entirely by MIT can use
  `# SPDX-License-Identifier: MIT`.
- For a snippet with different terms, mark its boundaries and keep its
  notices with it. The repository license alone does not establish which
  license covers copied code.
