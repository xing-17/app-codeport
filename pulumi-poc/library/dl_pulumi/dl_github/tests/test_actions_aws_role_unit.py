import json

from library.dl_pulumi.dl_github.actions_aws_role import OIDC_HOST, build_trust_policy

_ARN = "arn:aws:iam::000000000000:oidc-provider/token.actions.githubusercontent.com"


def _statement(**kwargs) -> dict:
    kwargs.setdefault("provider_arn", _ARN)
    kwargs.setdefault("repo", "octo/hello")
    kwargs.setdefault("subjects", ["*"])
    return json.loads(build_trust_policy(**kwargs))["Statement"][0]


def test_principal_is_the_provider():
    assert _statement()["Principal"] == {"Federated": _ARN}


def test_audience_is_sts():
    assert _statement()["Condition"]["StringEquals"] == {f"{OIDC_HOST}:aud": "sts.amazonaws.com"}


def test_subjects_are_scoped_to_the_repo():
    _sub = _statement(subjects=["environment:prod", "ref:refs/heads/main"])["Condition"][
        "StringLike"
    ]
    assert _sub[f"{OIDC_HOST}:sub"] == [
        "repo:octo/hello:environment:prod",
        "repo:octo/hello:ref:refs/heads/main",
    ]
