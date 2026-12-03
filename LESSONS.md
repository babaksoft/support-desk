## AI-assisted coding with Codex: pitfalls and gotchas

1. When a new slice needs one or more Docker images you already have, **always** force Codex to use them; otherwise it may download an ah-hoc image you need to delete later.
2. Alternatively, you can ask Codex to check your installed images for serious vulnerability or incompatibility, before deciding on image tags.
3. Before starting a slice implementation, always ask Codex for open questions and decisions. It usually suggests good starting options, but it's much better if you see (and approve) them first.
4. When asking about an alternate design or implementation approach, **always** ask Codex to leave your reviewed diff intact; otherwise it may immediately start with coding and force you to review a new diff.
5. When a slice needs a new dependency, Codex may **not** install it in current environment (.venv). You should explicitly ask for it, to avoid IDE complaints and useless Intellisense caused by unresolved dependencies.
6. If you like to make harmless changes in current diff (e.g., adding blank lines for clarity, adding Markdown notes), **always** ask Codex to commit the full diff; otherwise, it will leave your changes uncommitted and force you a redundant commit with no meaningful context.
7. Because Black may have stalled during Codex checks, **always** run quality script and fix leftover formatting errors before asking Codex to commit and push.
