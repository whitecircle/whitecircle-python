# Security Policy

## Reporting a vulnerability

Please report security issues **privately** — do not open a public issue.

- Use GitHub's private vulnerability reporting ("Report a vulnerability" under the repository's **Security** tab), or
- email **hello@whitecircle.com**.

We aim to acknowledge reports within a few business days and will coordinate a fix and disclosure timeline with you.

## Supported versions

Security fixes go into the latest release on the `main` branch.

## Keeping credentials safe

- Never commit API keys (`wceu-…`, `wcus-…`, `wc-…`) or webhook signing secrets. `.env` files are gitignored; use
  `.env.example` as a template.
- If a key was exposed, revoke it in the White Circle dashboard (Settings → API keys) right away. Removing it from git
  history is not enough.
- Verify every webhook with `whitecircle.Webhooks` before trusting its body.
