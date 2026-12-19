# Contributing to Gnosis

Gnosis is licensed under GPL-3.0 (see `LICENSE`) and is distributed from one
original repository: <https://github.com/VakhoTse/Gnosis>.

## How to contribute

1. Fork the repository on GitHub. A fork keeps its link to the original
   repository and must keep the license and the notice.
2. Create a branch in your fork, one per task:
   - `feature/short-name` for new behavior
   - `fix/short-name` for bug fixes
   - `docs/short-name` for documentation only
3. Keep commits small: one task per commit, present-tense summary.
4. Open a pull request from your fork to `main` of the original repository.
5. Write what you changed and which tests you ran in the pull request.

## Rules for every pull request

- `main` is protected: no direct pushes, no force pushes, one approval needed.
- The author never approves their own pull request.
- Run the tests for what you changed before you open the pull request.
- A schema change also needs its migration and a passing migration test.
- Never commit secrets: keys, tokens, passwords, or settings files with real
  values. If a key leaks, revoke it; deleting the commit is not enough.
- Released migrations are never edited. Add a new one.

## By submitting a pull request

You agree that your contribution is licensed under GPL-3.0 and that you have
the right to submit it. No other code, text, or design may be copied in from
another product.

## Decisions

A significant decision gets a short record in `docs/decisions` in the same
pull request. Do not silently change an accepted decision; mark it replaced.
