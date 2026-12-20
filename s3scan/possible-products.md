# S3 Malware Scanning Options

Options for scanning files uploaded through SFTP into Amazon S3.

| Option | What is it? | Pros | Cons | Link |
|---|---|---|---|---|
| **Amazon GuardDuty Malware Protection for S3** | AWS-managed malware scanning for newly uploaded S3 objects. | Low operational effort; native AWS integration; scan-result tags and events. | Requires access controls to block files until scanned; limited customization; some files cannot be fully scanned. | [AWS documentation](https://docs.aws.amazon.com/guardduty/latest/ug/gdu-malware-protection-s3.html) |
| **ClamAV (self-managed)** | Open-source antivirus engine integrated with S3 using Lambda or container workers. | Flexible workflow; control over deployment and configuration; no engine licence fee. | Must build and maintain integration, signature updates, scaling and monitoring; infrastructure and engineering costs. | [ClamAV documentation](https://docs.clamav.net/manual/Usage/Scanning.html) |
| **Cloud Storage Security — Antivirus for Amazon S3** | Commercial scanning product deployed in your AWS environment. | Scans new and existing objects; management console; files stay within your AWS account(s). | Commercial licensing plus AWS resource costs; deployment and configuration to manage. | [Product documentation](https://help.cloudstoragesec.com/faq/getting-started) |
| **OPSWAT MetaDefender Storage Security** | Commercial storage security platform supporting S3, with multi-engine scanning and optional content disarm and reconstruction (CDR) and DLP. | Broader inspection capabilities; document sanitization; sensitive-data checks. | Licensing and deployment complexity; features depend on package; sanitization can alter files. | [Product overview](https://www.opswat.com/products/metadefender/storage-security) |

**Common requirement:** Keep uploads inaccessible to downstream consumers until scanning passes. Quarantine malicious files and hold failed or unscannable files for review. A clean scan does not guarantee that a file is safe.

**Scope:** Malware scanning. Business-format validation and content moderation require separate checks. AWS Transfer Family workflows can orchestrate processing but are not a scanning engine.

## GuardDuty — How it works

- **Upload first, scan afterwards:** Files must land in S3 before asynchronous scanning starts; GuardDuty does not block the SFTP upload.
- **Report results:** Scan results are published to EventBridge; optional object tags record the scan status.
- **Control access:** Configure a bucket policy to allow downstream reads only when the scan tag is `NO_THREATS_FOUND`. Pending, malicious, failed and unscannable files remain blocked; restrict who can change scan tags.
- **No automatic deletion by default:** Use additional automation, commonly EventBridge + Lambda, to delete malicious files or move them to a quarantine bucket.
- **Lambda is not required just to block reads:** Scan-result tags and a bucket policy can enforce access restrictions.
- **References:** [Scanning mechanism](https://docs.aws.amazon.com/guardduty/latest/ug/how-malware-protection-for-s3-gdu-works.html), [access control](https://docs.aws.amazon.com/guardduty/latest/ug/tag-based-access-s3-malware-protection.html), [Lambda routing example](https://www.repost.aws/articles/ARLZay8xvyRMeJaJZzrY3rPw/automate-file-sorting-after-amazon-guardduty-malware-protection-for-s3-scans).

## ClamAV — How it works

- **Build the S3 integration:** A typical setup scans after upload; S3 events trigger a Lambda or container worker to retrieve and scan the object.
- **Handle results yourself:** The worker must record results and implement S3 deletion or quarantine. ClamAV's local file move/delete options do not manage S3 objects.
- **Control access:** Keep uploads in a restricted staging area and release them only after scanning passes; hold skipped or failed scans for review.
- **Lambda is optional:** Workers can run on Lambda, ECS/Fargate or EC2, depending on file sizes and processing time.
- **Maintain the service:** Manage signature updates, scan limits, scaling, retries and monitoring.
- **References:** [Scanning and local file actions](https://docs.clamav.net/manual/Usage/Scanning.html), [signature updates](https://docs.clamav.net/manual/Usage/SignatureManagement.html).

## Cloud Storage Security — How it works

- **Upload first, scan afterwards:** In event-driven mode, S3 object creation events trigger scanning agents after files arrive.
- **Built-in infected-file actions:** Configure Move, Delete or Keep. The documented default, Move, copies infected files to a quarantine bucket and deletes the source.
- **No custom Lambda needed for built-in actions:** Configure the product's policies and required AWS permissions.
- **Control access:** Restrict downstream reads until files pass scanning; define handling for unscannable files and errors separately from infected files.
- **Manage the deployment:** Configure scanning agents, protected buckets, quarantine destinations and notifications; budget for licensing and AWS resources.
- **References:** [Event-driven scanning](https://help.cloudstoragesec.com/how-it-works/object-scanning/event-driven-scanning), [scan settings and infected-file actions](https://help.cloudstoragesec.com/console-overview/configuration/scan-settings).

## OPSWAT MetaDefender Storage Security — How it works

- **Upload first, scan afterwards:** S3 real-time processing reacts to object changes; it does not intercept the SFTP upload before storage.
- **Apply a scanning workflow:** Storage Security coordinates inspection with MetaDefender Core; available capabilities depend on the licensed package.
- **Built-in remediation:** Configure supported move/delete actions, destinations and permissions; custom Lambda code is generally unnecessary for these built-in actions.
- **Control access:** Keep pending files inaccessible to downstream consumers and release them only after the workflow passes; hold failures and unscannable files for review.
- **Optional document sanitization:** CDR can rebuild supported documents to remove potentially dangerous content, but may alter functionality or formatting.
- **References:** [Real-time scan triggers](https://www.opswat.com/docs/mdss/4.7.0/knowledge-base/which-file-operations-trigger-a-real-time-processing-scan-), [architecture](https://www.opswat.com/docs/mdss/installation/docker), [capabilities and remediation](https://static.opswat.com/cms/files/opswat-metadefender-storage-security-datasheet.pdf).


## Summary: GuardDuty Malware Protection for S3

GuardDuty looks like the best fit for us, mainly because of the cost.

**Rough cost:**

- About USD 0.09 per GB + USD 0.215 per 1,000 files.
- For 100 GB and 10,000 files a month, that's around **USD 11/month**, plus AWS extras like S3 requests and Lambda if we use it.
- These are N. Virginia prices; our region may be different. [AWS pricing](https://aws.amazon.com/guardduty/pricing/)

**Why this one:**

- **Cheap for our expected usage:** Pay for what we scan, with no extra software licence.
- **Less work to maintain:** AWS handles the scanner and updates. We just look after access rules and what happens to bad files.
- **Easy for the team to follow:** It uses AWS services we already know.
- **No extra SecOps approval needed:** Fits our current internal process.
- **Works with what we have:** We can keep the existing SFTP-to-S3 setup.

**One thing to keep in mind:** It scans after upload, so we need to block access until the scan passes. We can add EventBridge + Lambda to move or delete bad files.
