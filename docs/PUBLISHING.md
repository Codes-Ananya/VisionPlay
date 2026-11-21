# Publishing

The project owner must select an open-source license for the source, review third-party model and redistribution terms, and explicitly authorize public publication. Add the approved license to the repository and confirm the Windows and hardware test results before release.

From the repository, run:

```sh
gh auth status
gh api user --jq .login
gh repo view Codes-Ananya/VisionPlay
git status --short
git log --oneline
```

Confirm that the logged-in account is Codes-Ananya. Verify that any failed repository lookup is an authenticated GitHub 404 before creating a repository. If the repository already exists, fetch and inspect its history before deciding how to integrate the local commits. For a confirmed new repository after authorization:

```sh
gh repo create Codes-Ananya/VisionPlay --public --source . --remote origin --push
gh repo view Codes-Ananya/VisionPlay --json url,visibility
```
