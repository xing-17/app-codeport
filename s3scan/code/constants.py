"""Edit deployment differences here. No CDK context overrides are used."""

STACK_NAME = "S3ScanNotifications"
DEV_ACCOUNT = "xxxxxxx"  # Replace with the real 12-digit deployment account.
DEV_REGION = "ap-southeast-2"

SFTP_BUCKET_NAME = "s3-stockland-sy-dz-d-data"
SFTP_BUCKET_KMS_ALIAS = "alias/s3-stockland-sy-dz-d-data"
# Optional: actual key ARN(s) instead of an alias lookup. ARNs take precedence.
# Include every key used by uploaded objects and the bucket default encryption.
SFTP_BUCKET_KMS_KEY_ARNS: list[str] = []

SCAN_NOTIFICATION_EMAILS = ["Xing.Xing@stockland.com.au"]
ENABLE_SCAN_TAGS = True
ENABLE_AUTO_DELETE = False  # Phase 1: notifications only.
