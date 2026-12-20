# dl_github

Seed for GitHub-related Pulumi components. Only one so far.

## GithubActionsAwsRole

IAM role that one GitHub repo can assume from Actions through OIDC, so CI needs no stored AWS keys.

```python
from library.dl_pulumi.dl_github.actions_aws_role import GithubActionsAwsRole

_ci = GithubActionsAwsRole(
    "deploy",
    repo="octo/hello",
    subjects=["environment:dev"],  # or "ref:refs/heads/main"; default "*"
    policy_arns=["arn:aws:iam::aws:policy/PowerUserAccess"],  # POC; tighten later
)
pulumi.export("role_arn", _ci.role.arn)
```

Workflow side:

```yaml
permissions: { id-token: write, contents: read }
steps:
  - uses: aws-actions/configure-aws-credentials@v4
    with: { role-to-assume: <role_arn>, aws-region: ap-southeast-2 }
```

Notes:

- An account can have only one GitHub OIDC provider. If it already exists, pass `provider_arn=...`.
- Not deployed yet; only the trust policy is unit-tested.

## Ideas for later

- `github.RepositoryEnvironment` per account (`dev`/`uat`/`prod`), with reviewers on `prod`, and the role ARN as an environment variable. Needs `pulumi-github`.
- `github.Repository` plus `RepositoryRuleset` for branch protection.
- `github.RepositoryFile` to push a standard workflow (`make test` / `preview` / `deploy`).
