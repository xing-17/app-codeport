# S3 scanning and optional deletion

Python CDK example for one existing SFTP bucket. GuardDuty scans new uploads; EventBridge sends threat/scan-problem notifications to SNS. A deletion Lambda is included, but automatic deletion stays off by default.

## Change deployment settings in one place

Edit **`constants.py`** only:

| Setting | Meaning |
|---|---|
| `STACK_NAME` | CDK stack name; keep stable when updating an existing deployment |
| `DEV_ACCOUNT`, `DEV_REGION` | Actual deployment account and Region |
| `SFTP_BUCKET_NAME` | Existing bucket, not a new bucket to create |
| `SFTP_BUCKET_KMS_ALIAS` | KMS alias, e.g. `alias/s3-stockland-sy-dz-d-data` |
| `SFTP_BUCKET_KMS_KEY_ARNS` | Optional actual key ARNs; when populated, skip alias lookup |
| `SCAN_NOTIFICATION_EMAILS` | Team recipients; each SNS subscription needs confirmation |
| `ENABLE_SCAN_TAGS` | Add scan-result tags to objects |
| `ENABLE_AUTO_DELETE` | `False`: notify only; `True`: also delete confirmed malicious files |

There are no CDK context overrides for deployment settings. The app, Backend and tests use the same field names. The placeholder account must be replaced before synthesis. No VPC configuration is needed: Lambda calls S3 without VPC attachment.

For KMS encryption, use an alias **or** actual key ARN(s). ARNs take precedence; aliases are resolved with `Key.from_lookup()` and require AWS access during synthesis. Refresh `cdk.context.json` if an alias changes target. For an SSE-S3-only bucket, set the alias to an empty string and leave the ARN list empty. If uploads use several keys, list all required key ARNs.

## Files

```text
constants.py                           # All environment-specific settings
app.py                                 # Validate settings and create the stack
build_lambda.py                        # Package handler + pinned SDK
requirements-lambda.txt                # Fixed runtime SDK dependencies
backend/
  component.py                         # Import bucket, resolve key, wire construct
  malware_protection/
    infrastructure.py                  # GuardDuty, IAM, events, notifications, Lambda
    handlers/delete_infected.py        # Runtime deletion logic
tests/                                 # Configuration, CDK and Lambda checks
```

Paths used for the Lambda package are derived from these files, not hardcoded workspace paths. Keep this project layout when moving the folder. `cdk.json` should be run from the project root.

## Build and run

Use Python 3.10+ locally and a compatible CDK v2 CLI. The deployed Lambda runs Python 3.13 on x86_64.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python build_lambda.py
python -m pytest -q
cdk synth
cdk diff
```

The build installs pinned Linux-compatible SDK wheels into `.build/delete_infected`, alongside the handler. The SDK is included in the deployment asset; the function does not rely on Lambda's bundled SDK version. The first build needs package-index access (use your approved package mirror if required). Rebuild after changing the handler, dependency pins or build script. Changing environment constants does not require rebuilding. Synthesis rejects a missing or stale asset with a clear message.

`.build/` is generated and ignored by Git. The prepared asset is included in this local handoff; CI and fresh checkouts should run the build step. Use the normal company deployment pipeline after reviewing the diff. No AWS deployment has been performed.

## Resources and behaviour

- One existing bucket reference, one GuardDuty protection plan and its scan role. No full GuardDuty detector or additional data bucket.
- EventBridge rules, an SNS topic and email subscriptions for threats, failed/skipped scans, protection health and tagging failures. Clean files produce no notification.
- Notification delivery DLQ and CloudWatch alarm.
- Deletion Lambda, execution role, logs, separate failure queue and alarms. Both its EventBridge rule and runtime switch are disabled unless `ENABLE_AUTO_DELETE` is `True`. Threat notifications remain enabled.
- Concrete version IDs are deleted exactly. Unversioned or mutable `null` versions use the scan event's ETag as an atomic delete precondition. Missing ETags, wrong buckets/plans, clean or incomplete scans cannot cause an unconditional delete.
- ETags are not unique upload IDs; versioning gives stronger identity. Deleting the current version may expose an older version. Overwrite/retention/access failures surface through retries, logs, failure queue and alarms.

## Company integration

Keep your company's existing Stack wrapper and Core. Copy the construct, handler, build helper, pinned runtime requirements and constants into the service root with the same layout. If Core already provides the bucket/key, pass those references to `MalwareProtection` instead of importing them again; source the values and switches from the service's `constants.py`.

The construct intentionally accepts resource references and settings as arguments so it can be reused; only the standalone app/Backend read the environment configuration. No company-specific values are hardcoded inside the construct or handler.

## AWS checks still needed

- Bucket and stack must be in the same account/Region; check for an existing protection plan.
- GuardDuty enables S3 EventBridge notifications. Coordinate ownership with the bucket-owning stack so later deployments do not disable them. Existing upload triggers may see the validation-object upload.
- The scan role has key permissions, but the existing KMS key policy must also allow the role/delegate to IAM. This example does not rewrite existing bucket/key policies. Apply company permission boundaries and deployment `iam:PassRole` permissions.
- Notifications do not restrict downloads. Files follow existing read permissions until deleted. Failed/skipped files remain for manual handling. Existing objects are not automatically backfilled.
- Confirm SNS subscriptions before relying on alerts. DLQs detect target delivery failures, not email inbox receipt. Queues/logs are retained on stack removal and require cleanup.
- Local tests use patched constants, a mocked alias lookup and SDK stubs; they do not contact AWS. Verify actual scanning, email delivery and optional deletion in dev before production.

## References

- [GuardDuty CDK resource](https://docs.aws.amazon.com/cdk/api/v2/python/aws_cdk.aws_guardduty/CfnMalwareProtectionPlan.html)
- [Scanning IAM permissions](https://docs.aws.amazon.com/guardduty/latest/ug/malware-protection-s3-iam-policy-prerequisite.html)
- [Scan-result events](https://docs.aws.amazon.com/guardduty/latest/ug/monitor-with-eventbridge-s3-malware-protection.html)
- [Conditional deletion](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-deletes.html)
