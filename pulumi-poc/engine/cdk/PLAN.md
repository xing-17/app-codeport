# CDK 引擎实现与迁移计划

状态: 引擎已实现 (`CdkCommand`、`naming.py`、`outputs.py`、`stack/`), 示例 module 是 `platforms/datalake/modules/poc-cdk`。

策略调整 (以此为准, 下文有些细节已过时): CDK module 自治, 每个 module 自带 `environment.yml` (conda 环境 `dlcloud-<文件夹>`)、`requirements.in/.txt` (uv)、`package.json`、`cdk.json`、自己的 makefile, 不共享 makefile。`CdkCommand` 优先用 module 的 `cdk.json`, 没有才传 `--app`, 不再传 `--output`; 根 makefile 不管 CDK; 根目录 `pytest` 跳过有 `environment.yml` 的 module。`StackFramework` 只是可选便利。

目标:

1. `make preview|deploy|destroy|outputs` 对 `engine: cdk` 的 module 与 Pulumi 用同一套 `P/A/M`。
2. 旧 CDK 栈原地接管: 沿用 CloudFormation 栈名 (支持自定义 stack name), 资源不被替换。
3. 旧的 `constants.py` 变成 `platform.yml / account.yml / module.yml`, 然后在这个平台直接迁移。

---

## 1. 从照片提取的旧代码 (cdk-monorepo/services/appflows 与 dw-man-ing)

`...` 表示照片里被截断或没拍到。

### 1.1 目录

```
cdk-monorepo/services/<svc>/
├── Makefile  README.md  app.py  cdk.json  constants.py  environment.yml
├── github-actions-role.yaml
├── package.json  package-lock.json
├── requirements.in  requirements.txt  requirements-dev.in  requirements-dev.txt
├── backend/
│   ├── __init__.py
│   ├── component.py            # class Backend(Stack)
│   └── <unit>/infrastructure.py  # appflows: appflow core custom glue orchestration queue storage
│                                 # dw-man-ing: core rds_auto_load rds_file_sync rss_auto_load rss_file_sync
├── tests/  (appflows)  tests/test_backend_logical_unit_1_infrastructure.py  (dw-man-ing)
├── docs/  cdk.out/  node_modules/
```

monorepo 里还有 `libs/`、`guard_rules/`、其它 service: azure-identity-federation, bedrock-kb, daily-orch, dataprep, datashare, dbt-logs-analyser, dbt-python-model, dbt-redshift-infra, dl-metrics, dw-man-ing。
CI: `ci-diff-preview.yml`, `ci-diff-preview-dmz.yml`。开发环境: EC2 上的 conda env `cdk-monorepo-dl-metrics`。

### 1.2 `appflows/app.py` (L14-83)

```python
app = cdk.App(default_stack_synthesizer=cdk.CliCredentialsStackSynthesizer())
cdk.Aspects.of(app).add(cdk_nag.AwsSolutionsChecks())

account_id = app.node.try_get_context("account_id")
region = app.node.try_get_context("region")
branch = app.node.try_get_context("branch")
env = cdk.Environment(
    account=account_id,
    region=region,
)

app_name = constants.APP_NAME

github_actions_role = GitHubActionsRoleStack(
    app,
    id=f"GitHubActionsRole-{app_name}-{branch}",
    yaml_file_path=pathlib.Path(__file__).parent.joinpath("github-actions-role.yaml").resolve(),
    app_name=app_name,
    branch=branch,
    env=env,
)
cdk_nag.NagSuppressions.add_stack_suppressions(
    github_actions_role,
    [
        Ignore.IGNORES["AwsSolutions-L1"],
        Ignore.IGNORES["AwsSolutions-S1"],
        Ignore.IGNORES["AwsSolutions-KMS5"],
        Ignore.IGNORES["AwsSolutions-IAM4"],
        Ignore.IGNORES["AwsSolutions-IAM5"],
        Ignore.IGNORES["AwsSolutions-CB4"],
        Ignore.IGNORES["AwsSolutions-SQS3"],
        Ignore.IGNORES["AwsSolutions-SQS4"],
    ],
)

# Custom resource stacks start here
my_app = Backend(
    app,
    id=f"{app_name}-{branch}-app-stack",
    app_name=app_name,
    props=constants.D_ENV[account_id],
    env=env,
    stack_name=f"{app_name}-app-stack",
    synthesizer=cdk.CliCredentialsStackSynthesizer(),
)
cdk_nag.NagSuppressions.add_stack_suppressions(
    my_app,
    [  # same 8 ignores as above
        Ignore.IGNORES["AwsSolutions-L1"],
        Ignore.IGNORES["AwsSolutions-S1"],
        Ignore.IGNORES["AwsSolutions-KMS5"],
        Ignore.IGNORES["AwsSolutions-IAM4"],
        Ignore.IGNORES["AwsSolutions-IAM5"],
        Ignore.IGNORES["AwsSolutions-CB4"],
        Ignore.IGNORES["AwsSolutions-SQS3"],
        Ignore.IGNORES["AwsSolutions-SQS4"],
    ],
)
###

app.synth()
```

要点:

- 上下文靠 `-c account_id= -c region= -c branch=` 传入 (CLI 部分没拍到, 推断)。
- `GitHubActionsRole` 栈没有 `stack_name`, CFN 栈名 = construct id = `GitHubActionsRole-{app_name}-{branch}`。
- `Backend` 栈的 construct id 带 `{branch}`, 但 CFN 栈名是 `{app_name}-app-stack`, 不带 branch。
  所以旧系统里 "construct id" 和 "CFN 栈名" 是两个不同的值。

### 1.3 `appflows/backend/component.py` (L1-37)

```python
import os

import aws_cdk as cdk
from aws_cdk import Tags
from constructs import Construct
from dl_cdk.constant.monorepo import Monorepo
from dl_utils.os.linux import Linux

from backend.appflow import AppFlowUnit
from backend.core import CoreUnit
from backend.custom import CustomUnit
from backend.glue import GlueUnit
from backend.orchestration import OrchestrationUnit
from backend.queue import QueueUnit
from backend.storage import StorageUnit


class Backend(cdk.Stack):
    def __init__(
        self,
        scope: Construct,
        id: str,
        app_name: str,
        props: dict,
        **kwargs,
    ):
        super().__init__(scope, id, **kwargs)
        for tag_key, tag_value in props["app_tags"].items():
            Tags.of(self).add(tag_key, tag_value)

        # [Build common libraries]
        linux_obj = Linux()
        monorepo = Monorepo()
        for lib_name in monorepo.lib_names:
            lib_path = os.path.join("../../libs", lib_name)
            linux_obj.run(
                "make build",
                ...  # cut off, something with lib_path
```

(各 Unit 的实例化部分没拍到。)

### 1.4 `appflows/constants.py` (L63-100)

```python
IAM = {
    "sfn": f"{APP_ID}-sfn-role",
    "lambda": f"{APP_ID}-lambda-role",
    "glue": f"{APP_ID}-glue-role",
}

# Environment S3 Buckets settings
S3 = {
    DEV_ENV_ACCOUNT: {
        "project_bucket": {"name": f"{DEV_BUCKET_EDL}", "prefix": f"data/{APP_ID}/"},
        "script_bucket": {"name": f"{DEV_BUCKET_SCRIPT}", "prefix": f"infrastructure/{APP_ID}/"},
    },
    UAT_ENV_ACCOUNT: {...},  # same shape with UAT_* constants
    PROD_ENV_ACCOUNT: {...},  # same shape with PROD_* constants
}
```

另外有 `APP_NAME`, `APP_ID`, `D_ENV[account_id]` (含 `app_tags`)。以 account id 为 key 的 dict。

### 1.5 `appflows/github-actions-role.yaml` (L1-37)

```yaml
# CloudFormation intrinsic functions in short or long form are not suppo...   (cut off)
# The only supported variables from parameters.yaml are:
# - {app_name}
# - {branch}
# Additionally, the supported CDK pseudo parameters are:
# - {account_id} = Aws.ACCOUNT_ID
# - {region} = Aws.REGION
# - {partition} = Aws.PARTITION
# - {stack_id} = Aws.STACK_ID
# - {stack_name} = Aws.STACK_NAME
# Note: do not include a preceding '$' in the variable name like ${app_nam...   (cut off)
# These are passed on to format() as keyword arguments, which are then use...   (cut off)
# E.g. {branch} will be replaced with the branch name of the corresponding ...   (cut off)

- Effect: Allow
  Action:
    - s3:Abort*
    - s3:DeleteObject*
    - s3:GetBucket*
    - s3:GetEncryptionConfiguration
    - s3:GetObject*
    - s3:List*
    - s3:PutObject*
  Resource:
    - arn:{partition}:s3:::cdk-hnb659fds-assets-{account_id}-{region}
    - arn:{partition}:s3:::cdk-hnb659fds-assets-{account_id}-{region}/*
  Condition:
    StringEquals:
      aws:ResourceAccount: '{account_id}'
- Effect: Allow
  Action:
    - cloudformation:CreateChangeSet
    - cloudformation:CreateStack
    - cloudformation:DeleteChangeSet
    - cloudformation:DeleteStack
    - cloudformation:DescribeChangeSet
    - cloudformation:DescribeStackEvents
    - cloudformation:DescribeStacks   # (partly cut off)
    ...                               # rest not photographed
```

要点: 默认 bootstrap qualifier `hnb659fds`; 这个 role 是 CI (GitHub Actions) 部署用的 IAM。

### 1.6 `dw-man-ing/backend/core/infrastructure.py`

```python
from aws_cdk import (
    Duration,
    RemovalPolicy,
    aws_iam,
    aws_logs,
    aws_s3,
    aws_stepfunctions,
    aws_stepfunctions_tasks,
)
from constructs import Construct
from dl_cdk import dl_lambda


class Core(Construct):
    def __init__(self, scope: Construct, construct_id: str, app_name: str, props: dict):
        super().__init__(scope, construct_id)
        self.source_s3_bucket = aws_s3.Bucket.from_bucket_name(
            self, "DataContributorsS3Bucket", bucket_name=props["DATA_CONTRIBUTORS_BUCKET"]
        )
        self.target_rds_s3_bucket = aws_s3.Bucket.from_bucket_name(
            self, "GeospatialS3Bucket", bucket_name=props["GEOSPATIAL_BUCKET"]
        )
        self.target_rss_s3_bucket = aws_s3.Bucket.from_bucket_name(
            self, "EnterpriseS3Bucket", ...
        )  # cut off
```

(import 行靠照片还原, 具体括号分组可能不同。)

### 1.7 `dw-man-ing/backend/component.py` (L1-36)

```python
from aws_cdk import aws_s3
from aws_cdk import aws_s3_notifications
from constructs import Construct
from dl_cdk.stack import Stack

from backend.core.infrastructure import Core
from backend.rds_auto_load.infrastructure import RdsAutoLoad
from backend.rds_file_sync.infrastructure import RdsFileSync
from backend.rss_auto_load.infrastructure import RssAutoLoad
from backend.rss_file_sync.infrastructure import RssFileSync


class Backend(Stack):
    def __init__(self, scope: Construct, id: str, app_name: str, props: dict, **kwargs):
        super().__init__(scope, id, **kwargs)

        # The code that defines your stack goes here

        core = Core(self, "Core", app_name=app_name, props=props)

        rss_file_sync = RssFileSync(self, "RssFileSync", app_name=app_name, ...)   # cut off
```

两种风格: appflows 用 `cdk.Stack` + `*Unit`; dw-man-ing 用公司库 `dl_cdk.stack.Stack` + 直接类名。

### 1.8 没拍到, 但迁移一定要用的

- `cdk.json` (特别是 `context` 里的 feature flags, 它们直接改变合成出的模板)
- `requirements.txt` / `package.json` (`aws-cdk-lib`、`aws-cdk` CLI、`cdk-nag` 版本; 版本不同 `cdk diff` 会有噪音)
- `Makefile` (旧的 deploy 命令, `-c` 参数怎么传)
- `ci-diff-preview.yml`
- `dl_cdk` 库: `Stack` 基类, `dl_lambda`, `constant.monorepo.Monorepo`, 以及 `GitHubActionsRoleStack`、`Ignore.IGNORES`
- 至少一个真实 `*/infrastructure.py` (Lambda / Glue / SFN 那种) 和 `D_ENV` 的完整样子

---

## 2. 现有代码里已经有的对接点

| 点 | 位置 | 对 CDK 的意义 |
|---|---|---|
| `module.yml` 的 `engine: pulumi\|cdk` | `workspace/profile/module.py` | 已经支持, 只需新增 cdk 专属设置 |
| `runner_for()` 已按 engine 分发 | `engine/runner/runner.py` | 不用改 |
| `StackRunner` 协议 (`engine/coord/cwd/run`) | 同上 | `CdkCommand` 已满足, 补 `run` 即可 |
| `StackPlan` 对 `up/destroy/preview/refresh` 做 upstream 排序 | `engine/runner/plan.py` | 直接复用; 同一 plan 不能混 engine |
| `StackContext`: platform→account→module 分层的 `resources/tags/.env` | `engine/pulumi/stack/context.py` | 就是 "wire constants" 的落点; 它本身不依赖 pulumi, 但放在 pulumi 包下 |
| `AccountBootstrap` | `workspace/profile/account.py` | 加 `cdk_qualifier`, 默认 `hnb659fds` |
| `StackCoord.stackname` | `workspace/stackcoord.py` | 保持 Pulumi/默认名, 不改; CDK 自定义名另算 |
| `GithubActionsAwsRole` (OIDC) | `library/dl_pulumi/dl_github` | 旧 CFN 的 GitHubActionsRole 栈迁完之后的替代方向 |
| `makefile` 的 `bootstrap` | `makefile` | 只做 Pulumi state bucket + login, CDK 不走这个 |

---

## 3. 设计

### 3.1 自定义 stack name

两个值要分开:

| | 含义 | 默认 | 旧 appflows 例子 |
|---|---|---|---|
| `stack_name` | CloudFormation 栈名, 接管旧栈必须一致 | `StackCoord.stackname` (`<p>-<a>-<m>-stack`) | `{app_name}-app-stack` |
| construct id | CDK 内部 id, 只用于选择栈 | 同 `stack_name` | `{app_name}-{branch}-app-stack` |

决定: 新引擎一个 app 只合成一个栈, CLI 不再靠 id 选栈, 所以 construct id 直接等于 `stack_name`, 不再暴露 `{branch}` 那套。
栈内部 construct id (`Core`, `RssFileSync` ...) 决定 logical ID, 迁移时必须原样保留。栈自己的 id 不影响 logical ID。

配置 (只在 `engine: cdk` 时允许):

```yaml
# modules/appflows/module.yml
module:
  code: "appflows"
  engine: "cdk"
  cdk:
    stack_name: "appflows-app-stack"      # 省略则用默认名
```

- 模板变量: `{platform} {account} {module} {account_id} {region}` (用 `str.format`, 与旧 yaml 的写法一致)。
- 需要按账号不同时, 在 `account.yml` 里放 `cdk.stack_names: {<module code>: <name>}` 覆盖。(只在真有账号差异时再加)
- 校验放 workspace 层, 启动即失败: 同 `account_id + region` 下 CFN 栈名不能重复; 超过 128 字符或非法字符报错。
- 解析函数放 `engine/cdk/naming.py`, 不进 `StackCoord`, `StackCoord` 继续是 engine 无关的。

### 3.2 constants → yml

| 旧 | 新 |
|---|---|
| `DEV/UAT/PROD_ENV_ACCOUNT` 以及按 account id 分 key 的 dict | `accounts/<code>/account.yml` 的 `account:`, 取消按 id 分支 |
| `APP_NAME` | module `code` / `name` |
| `APP_ID` 及派生的 `IAM` 名 | module `resources.iam`, 或由 code 在 module 里推导 |
| `D_ENV[acct]["app_tags"]` | `tags` (platform→account→module 合并), 框架统一 `Tags.of(stack)` |
| `D_ENV[acct]` 其余键 (`DATA_CONTRIBUTORS_BUCKET` ...) | `account.yml` `resources.props` (保留大写键) |
| `S3[acct]` | `account.yml` `resources.s3` |
| `-c account_id / region / branch` | 取自 `account.yml`; `branch` 见 §6 待确认 |

兼容层: 框架把 `context.get_resources("props")` 作为 `self.props` 交给栈, 旧 Unit 里的 `props["X"]` 无需改。

### 3.3 目录布局 (与 Pulumi module 对齐)

```
engine/cdk/
├── __init__.py  _errors.py
├── command.py        # CdkCommand: 动词映射、argv、env、预检
├── naming.py         # stack name 解析与校验
├── outputs.py        # `stack output`: boto3 describe_stacks
└── stack/
    ├── framework.py  # StackFramework(cdk.Stack): env、stack_name、synthesizer、tags、props
    ├── program.py    # StackProgram: 建 cdk.App、加载 <module>.module.Stack、synth
    └── nag.py        # cdk-nag 开关与 suppression
library/dl_cdk/        # 重建旧公司库里实际用到的那一小部分 (Stack, dl_lambda, GithubActionsRoleStack)
platforms/datalake/modules/<module>/
├── module.yml  module.py  app.py        # app.py 只有 StackProgram.from_module(...).run()
└── components/<unit>/infra.py            # 旧 backend/<unit>/infrastructure.py 搬过来
```

`StackContext` 先从 `engine/pulumi/stack/context.py` 挪到 `workspace/`, 原位置 re-export, 这样 CDK 不用 import pulumi 包。纯重构, 现有测试不应变化。

### 3.4 `CdkCommand`

- `argv`: `cdk <verb> --app "<venv python> <module>/app.py" --output <app root>/.cdk.out/<stack> ...`
  不依赖每个 module 的 `cdk.json`; 需要的 feature flags 放框架里统一设置 (见风险)。
- 进程环境: `CDK_DEFAULT_ACCOUNT/REGION` 与 `DL_PLATFORM/ACCOUNT/MODULE`, 程序侧用 coord 直接构造 `StackContext`, 不靠栈名反查。
- 动作映射 (runner 传的是与引擎无关的 `StackAction`, 见 `engine/runner/action.py`; `CdkCommand.actions` 已声明不含 `refresh`):

| 动作 | CDK | 备注 |
|---|---|---|
| `deploy` | `deploy` | `--yes` 原样传给 cdk (cdk 自己的 `--yes` 会回答所有确认) |
| `preview` | `diff` | 退出码: 有差异时 `cdk diff` 返回 1, 需要用 `--fail` 控制, 不能让 preview 当失败 |
| `diff` | `diff` | 详细输出 |
| `destroy` | `destroy` | `--yes` 原样传给 cdk |
| `refresh` | 不支持 | plan 构造时就拒绝; 以后可接 `cdk drift` |
| `outputs` | 本地调用 boto3 `describe_stacks` 打印 JSON | `--show-secrets` 忽略 |

- 预检 (`run` 之前): `cdk`/`npx` 可执行; `sts get-caller-identity` 的账号必须等于 `account.yml` (对应 Pulumi 的 `allowed_account_ids`); region 一致。
- 没有 aws-cdk CLI 时给出安装提示。CLI 版本在应用根的 `package.json` 里固定, `make env` 里加 `npm ci`。
- 依赖: `pyproject.toml` 加 dependency group `cdk`: `aws-cdk-lib`, `constructs`, `cdk-nag` (默认装, 测试用)。

### 3.5 `StackFramework` / `StackProgram`

```python
# module.py
class Stack(StackFramework):
    def __init__(self, scope, context: StackContext) -> None:
        super().__init__(scope, context)  # env, stack_name, synthesizer, tags, self.props
        core = CoreUnit(self, "Core", props=self.props)  # 旧的 id 原样保留
```

- 基类固定: `env=Environment(account, region)`, `stack_name` (§3.1), `CliCredentialsStackSynthesizer(qualifier=...)` (与旧一致), `Tags.of(self).add(...)` 来自合并后的 tags。
- cdk-nag: `Aspects.of(app).add(AwsSolutionsChecks())` 保留; 旧的 8 条 ignore (L1, S1, KMS5, IAM4, IAM5, CB4, SQS3, SQS4) 变成 `module.yml` 里 `cdk.nag_ignores` 的默认值, 而不是每个 app.py 复制粘贴。(这条要先确认旧 `Ignore.IGNORES` 里是否带 reason 文本)
- "Build common libraries" 这种合成期副作用不搬进 stack 构造函数。换成显式前置步骤: 依赖进 `library/` 或 `pyproject.toml`, 不在 synth 时 `make build`。
- 栈间引用 (旧代码里没拍到跨栈引用): 先不做 `StackUpstream`, 等有需要用 CloudFormation Export + `Fn.import_value`。

---

## 4. 分阶段计划

每阶段都有单元测试, 且都不需要 AWS 账号 (沿用现在 1100+ 测试的风格; CDK 侧用 `aws_cdk.assertions.Template`)。

| 阶段 | 内容 | 验收 |
|---|---|---|
| A. 拿全素材 | 补拍 §1.8 的文件 | 能确认版本、feature flags、`dl_cdk` 的 API |
| B. 配置与命名 | `ModuleProfile.cdk`, `AccountBootstrap.cdk_qualifier`, `naming.py`, workspace 唯一性校验 | `engine: pulumi` 的 module 写 `cdk:` 被拒绝; 默认名与自定义名测试 |
| C. 共享 context | `StackContext` 挪到 `workspace/`, re-export | 现有测试全部原样通过 |
| D. `CdkCommand` | 动词映射、argv、env、预检、`stack output`, 去掉 "not implemented" | 对 fake subprocess 断言完整 argv; 替换 `test_run_is_not_implemented` |
| E. 栈框架 | `StackFramework`, `StackProgram`, nag | 合成出的模板里栈名、env、tags、synthesizer 与旧 app.py 一致 |
| F. 示例 module | `poc-cdk` (一个 bucket) + 把 `GitHubActionsRoleStack` 重建为 `library/dl_cdk` 并读 `github-actions-role.yaml` | `make preview P=dl A=dev M=poc-cdk` 能出 `cdk diff` |
| G. 迁移首个真实 service | appflows (或 dw-man-ing, 更小): constants 转 yml, Unit 搬进 `components/` | 对现有栈 `cdk diff` 无资源变化 (只允许 metadata 变化), 然后再 deploy |
| H. 之后再做 | CI 替换 `ci-diff-preview*.yml`; `cdk bootstrap` 的 account 级命令; `refresh`/drift; 跨栈引用; plan 混 engine | |

迁移某个 service 的步骤 (G):

1. 新建 module, 栈名与线上栈名逐字一致。
2. 栈内 construct id 一字不改; 库的 import 换成 `library.dl_cdk`。
3. `make preview` 对线上栈做 diff。资源出现 `replace`、IAM/SG 变化、Lambda 代码资产变化都先停下查原因。
4. diff 干净后 `make deploy`; 栈是原地更新, 不会新建。
5. 拿不准的有状态资源 (S3, DDB, RDS ...) 确认 `RemovalPolicy` 与旧版一致。

---

## 5. 风险

| 风险 | 后果 | 对策 |
|---|---|---|
| 栈名与线上不一致 | 新建一个并行栈, 物理名冲突或重复资源 | 命名唯一性校验 + 首次必须先 `preview` |
| 内部 construct id 改了 | 资源被替换 | 搬代码时只改 import; diff 门禁 |
| `aws-cdk-lib` / CLI 版本不同 | diff 噪音或模板改变 | 固定成旧版本, 之后单独升级 |
| `cdk.json` 的 feature flags 丢失 | 合成结果变化 (这类标志会改资源定义) | 阶段 A 必须拿到 `cdk.json`; 框架里设置相同的 context |
| 账号 id 还是 `000000000000` 占位 | 部署到错误账号 / 预检失败 | 迁移前在 `account.yml` 写真实 id; 预检比对 sts |
| Bootstrap 版本/qualifier 不一致 | 找不到 assets bucket | `cdk_qualifier` 默认 `hnb659fds`; 先在目标账号确认 `CDKToolkit` 栈 |
| `StackPlan` 不能混 engine | `UPSTREAM=1` 链上有 Pulumi 和 CDK 混合时报错 | 迁移期保持同一条依赖链同一个 engine, 或先去掉跨 engine 的 upstream |
| 公司库 `dl_cdk`, `dl_utils`, `dl_lambda` 带不过来 | 旧 Unit 无法原样运行 | 按实际用到的 API 在 `library/dl_cdk` 里重建最小实现 |

---

## 6. 需要你确认的点

1. `branch` 的取值: 旧系统里 `-c branch=` 传什么 (例如 `dev`/`uat`/`main`)? 是否与账号一一对应? 这决定 `GitHubActionsRole-{app_name}-{branch}` 这个栈名怎么表达。
2. 旧 `GitHubActionsRole` 栈和 `Backend` 栈拆成两个 module (`appflows-cicd`, `appflows`), 还是一个 module 内允许多个栈? 推荐拆开, 与 "一个 module 在一个账号里 = 一个栈" 的模型一致。
3. 先迁哪个 service 做样板? 推荐 `dw-man-ing` (5 个 Unit, 已拍到 Core 与 component)。
4. 旧栈线上是否有 termination protection 或 stack policy?
