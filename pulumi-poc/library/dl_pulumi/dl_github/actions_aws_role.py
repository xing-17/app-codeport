import json
from collections.abc import Sequence

import pulumi
import pulumi_aws as aws

OIDC_URL = "https://token.actions.githubusercontent.com"
OIDC_HOST = "token.actions.githubusercontent.com"


def build_trust_policy(provider_arn: str, repo: str, subjects: Sequence[str]) -> str:
    """
    Trust policy that lets only the given GitHub repo assume the role.

    `subjects` are the part after `repo:<repo>:`, e.g. `ref:refs/heads/main`,
    `environment:prod` or `*`.

    """
    return json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": "sts:AssumeRoleWithWebIdentity",
                    "Principal": {"Federated": provider_arn},
                    "Condition": {
                        "StringEquals": {f"{OIDC_HOST}:aud": "sts.amazonaws.com"},
                        "StringLike": {
                            f"{OIDC_HOST}:sub": [f"repo:{repo}:{_s}" for _s in subjects]
                        },
                    },
                }
            ],
        }
    )


class GithubActionsAwsRole(pulumi.ComponentResource):
    """
    IAM role that GitHub Actions of one repo can assume through OIDC, with no stored AWS keys.

    Args:
    ----------
        name (str):
            Pulumi resource name
        repo (str):
            `owner/repo`
        subjects (Sequence[str]):
            Allowed OIDC subjects after `repo:<repo>:`; default any ref or environment
        policy_arns (Sequence[str]):
            Managed policies attached to the role
        provider_arn (str | None):
            Existing OIDC provider; an account can only have one, so reuse it if present.
            When `None`, the provider is created

    Attributes:
    ----------
        role (aws.iam.Role):
            The role; use `role.arn` as `role-to-assume` in the workflow

    Example:
    ----------
        ```python
        GithubActionsAwsRole(
            "deploy",
            repo="octo/hello",
            subjects=["environment:dev"],
            policy_arns=["arn:aws:iam::aws:policy/PowerUserAccess"],
        )
        ```

    """

    def __init__(
        self,
        name: str,
        repo: str,
        subjects: Sequence[str] = ("*",),
        policy_arns: Sequence[str] = (),
        provider_arn: str | None = None,
        opts: pulumi.ResourceOptions | None = None,
    ) -> None:
        super().__init__("dl:github:ActionsAwsRole", name, None, opts)
        _child = pulumi.ResourceOptions(parent=self)

        if provider_arn is None:
            _provider = aws.iam.OpenIdConnectProvider(
                f"{name}-oidc",
                url=OIDC_URL,
                client_id_lists=["sts.amazonaws.com"],
                opts=_child,
            )
            _arn = _provider.arn
        else:
            _arn = pulumi.Output.from_input(provider_arn)

        self.role = aws.iam.Role(
            f"{name}-role",
            assume_role_policy=_arn.apply(lambda a: build_trust_policy(a, repo, subjects)),
            opts=_child,
        )
        for _i, _policy_arn in enumerate(policy_arns):
            aws.iam.RolePolicyAttachment(
                f"{name}-policy-{_i}",
                role=self.role.name,
                policy_arn=_policy_arn,
                opts=_child,
            )

        self.register_outputs({"role_arn": self.role.arn})
