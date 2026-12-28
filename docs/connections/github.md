# GitHub workflow

[All connections](README.md) · **Existing repository**

A **commit** saves a snapshot locally. A **push** sends committed changes to GitHub. **Deploy** runs a version on a host. Once a host is linked, pushing to a tracked branch can start a deployment.

## Connect and inspect

Use Git with an account that has write access. On a fresh laptop, clone the [repository](https://github.com/Akash-reach99/imageRecognition) using [Quick start](../../README.md#quick-start). In an existing checkout, keep the existing history and remote.

```powershell
git status -sb
git remote
git log -1 --oneline
git check-ignore .env .env.supabase instance/supabase-ca.crt
```

Expect `origin` and all three private paths to be ignored. Stop and check [.gitignore](../../.gitignore) if a path is missing. Never paste a token into a remote URL.

## Save one improvement

Example for a real edit to this guide on `main`. Review the diff before committing. Substitute your own reviewed paths and a message describing the actual change.

```powershell
git add -- docs/connections/github.md
git diff --cached --check
git diff --cached
```

If the diff contains secrets, personal media or unrelated files, unstage those paths first with `git restore --staged -- PATH`. When ready, run the commands below.

```powershell
git commit -m "docs: explain how to verify GitHub updates"
git push origin main
git rev-parse HEAD
git ls-remote origin refs/heads/main
git status -sb
```

The two commit IDs should match. If the remote has advanced, fetch and review its changes before continuing. Avoid force-pushing over someone else's work.

[Git push reference](https://git-scm.com/docs/git-push) · [Vercel connection](vercel.md)
