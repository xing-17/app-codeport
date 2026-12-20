"""Example stack. Keep the company's existing Stack wrapper when integrating."""

from aws_cdk import CfnOutput, Stack
from aws_cdk import aws_kms as kms
from aws_cdk import aws_s3 as s3
from constructs import Construct

import constants
from backend.malware_protection import MalwareProtection


class Backend(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        bucket = s3.Bucket.from_bucket_name(self, "SftpBucket", constants.SFTP_BUCKET_NAME)
        key_arns = list(constants.SFTP_BUCKET_KMS_KEY_ARNS)
        if key_arns:
            for arn in key_arns:
                if not arn.startswith("arn:") or ":kms:" not in arn or ":key/" not in arn:
                    raise ValueError("SFTP_BUCKET_KMS_KEY_ARNS must contain key ARNs, not aliases.")
        elif constants.SFTP_BUCKET_KMS_ALIAS:
            if not constants.SFTP_BUCKET_KMS_ALIAS.startswith("alias/"):
                raise ValueError("SFTP_BUCKET_KMS_ALIAS must start with alias/.")
            key = kms.Key.from_lookup(
                self, "BucketEncryptionKey", alias_name=constants.SFTP_BUCKET_KMS_ALIAS,
            )
            key_arns = [key.key_arn]

        self.protection = MalwareProtection(
            self, "MalwareProtection",
            bucket=bucket,
            notification_emails=constants.SCAN_NOTIFICATION_EMAILS,
            kms_key_arns=key_arns,
            enable_scan_tags=constants.ENABLE_SCAN_TAGS,
            enable_auto_delete=constants.ENABLE_AUTO_DELETE,
        )
        CfnOutput(self, "ProtectionPlanArn", value=self.protection.plan.attr_arn)
        CfnOutput(self, "ScanRoleArn", value=self.protection.scan_role.role_arn)
        CfnOutput(self, "NotificationTopicArn", value=self.protection.topic.topic_arn)
        CfnOutput(self, "DeliveryFailureQueueUrl", value=self.protection.delivery_dlq.queue_url)
        CfnOutput(self, "DeletionFunctionName", value=self.protection.delete_function.function_name)
        CfnOutput(self, "AutoDeleteEnabled", value=str(constants.ENABLE_AUTO_DELETE).lower())
