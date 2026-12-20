# S3 Scanning and Notifications

Scan files uploaded to one existing S3 bucket with GuardDuty Malware Protection for S3. **Phase 1: notify the team when threats are found or scans fail/are skipped. Lambda and automatic deletion are optional additions for later.**

## Resource architecture

```mermaid
flowchart TD
    SFTP[SFTP upload] --> BUCKET[Existing S3 bucket]
    BUCKET -->|New upload| GD[GuardDuty Malware Protection for S3]
    SCANROLE[GuardDuty IAM role] -.-> GD
    GD -->|Optional scan-result tag| BUCKET
    GD -->|Scan result| BUS[Default EventBridge bus]
    BUS -->|NO_THREATS_FOUND| KEEP[Keep file: no action]
    BUS --> RULE[Rule: threats, failed or skipped scans for this bucket]
    RULE --> SNS[SNS topic]
    SNS --> TEAM[Team email subscribers]
    RULE -.->|Delivery failure after retries| DLQ[SQS dead-letter queue]
    DLQ --> ALARM[CloudWatch queue alarm]
    ALARM --> SNS

    BUS -.->|Optional later: THREATS_FOUND only| DELETE[Deletion rule]
    DELETE -.-> FN[Optional deletion Lambda and IAM role]
    FN -.->|Delete scanned object or version| BUCKET
```

- **Clean:** Leave the file in place; no notification needed.
- **Malicious:** Notify the team with the bucket, object key, version ID when available, and scan result. The team decides what to do in Phase 1.
- **Failed or unscannable:** Notify the team for investigation; do not treat these files as clean.
- **No Lambda required for Phase 1:** EventBridge sends results directly to SNS. Use an input transformer for a readable message; email subscribers must confirm their subscriptions.
- **Permissions:** Give GuardDuty the required scanning permissions, including KMS access if applicable. Allow EventBridge to publish to the SNS topic.
- **Failure handling:** Configure EventBridge delivery retries and a DLQ, with an alarm for queued failures.
- **Access:** Notifications do not block reads or remove files. Blocking downloads until a clean result is a separate bucket-policy change.

## Optional later: automatic deletion

- Add a separate EventBridge rule matching only this bucket's `THREATS_FOUND` results, plus a deletion Lambda with scoped permissions. Keep team notifications enabled.
- Lambda validates the bucket/result, deletes the matching object/version, and logs the outcome. Configure asynchronous retries, an on-failure destination and error alarms.
- **Versioning enabled:** Delete the exact `versionId` from the scan event using `s3:DeleteObjectVersion`. A normal delete may only add a delete marker. Removing the current version may expose an older version as current.
- **Versioning disabled:** Use conditional deletion with the event's ETag to reduce the risk of deleting a replacement file under the same key. ETags are not unique upload IDs; versioning is preferable for exact version identity.
- Handle repeated events safely. Report deletion failures, including Object Lock or retention restrictions. Failed/skipped scans must not trigger deletion.

## Suggested code structure

```text
backend/
├── component.py                      # Create MalwareProtection with bucket reference
├── core/
│   └── infrastructure.py             # Existing bucket reference, if kept here
└── malware_protection/
    ├── __init__.py
    ├── infrastructure.py             # Phase 1: plan, scanning role, EventBridge,
    │                                 # SNS subscriptions, delivery DLQ and alarm
    └── handlers/                     # Optional later; not needed for Phase 1
        └── delete_infected.py        # Validate event, delete matching file, log result

tests/
├── test_malware_protection.py         # Rules, permissions and notification wiring
└── test_delete_infected.py            # Optional later: deletion behaviour
```

**Existing bucket ownership:** The screenshots use `Bucket.from_bucket_name()`. Coordinate notification, bucket-policy and KMS changes with the stack that owns those resources; avoid managing the same configuration from multiple stacks. No additional data bucket is needed.

## Implementation order

1. Confirm the bucket, Region, encryption and team notification recipients.
2. Add `CfnMalwareProtectionPlan` and its scanning role; enable result tagging if useful.
3. Add EventBridge rules for threats and failed/skipped scans, targeting SNS directly. Configure subscriptions, delivery failure handling and alarms.
4. In dev, verify clean files stay, malware test files trigger notifications, and failed/skipped scans are reported. Verify email subscriptions and delivery.
5. Optionally add deletion later, after confirming versioning/retention settings and testing overwrites, duplicate events and deletion failures.

## References

- [GuardDuty CDK resource](https://docs.aws.amazon.com/cdk/api/v2/python/aws_cdk.aws_guardduty/CfnMalwareProtectionPlan.html)
- [GuardDuty IAM permissions](https://docs.aws.amazon.com/guardduty/latest/ug/malware-protection-s3-iam-policy-prerequisite.html)
- [Scan-result events](https://docs.aws.amazon.com/guardduty/latest/ug/monitor-with-eventbridge-s3-malware-protection.html)
- [EventBridge targets](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-targets.html)
- [S3 DeleteObject API](https://docs.aws.amazon.com/AmazonS3/latest/API/API_DeleteObject.html)
- [Deleting object versions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/DeletingObjectVersions.html)
