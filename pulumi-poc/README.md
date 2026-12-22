# app-dlcloud (Pulumi POC)

## Overview

This project manages AWS resources with code, using **Pulumi** and **Python**.
AWS CDK is used today. This is a proof of concept (POC) to see if Pulumi can do the same job
with a cleaner structure and faster deploys.

**Goals of this POC**

- **A clear, clean structure.** Every part has one place and one job. `workspace` knows what exists, `engine` runs it, `platforms/` holds the settings and code, and `library/` holds shared code. To add a platform, an account or a module, add a folder. The other parts stay unchanged.
- **No manual deploy order.** A module lists the modules it needs once, in `upstream_modules` in its `module.yml`. The runner works out the order. Use `UPSTREAM=1` to deploy the needed modules first. Destroy runs in the reverse order.
- **Read upstream outputs directly.** In module code, one line gets an output of a module it needs, for example `self.upstream("network").require("vpc/main/id")`. No copying of IDs and no hand-written wiring between stacks.
- **Faster than CDK.** Pulumi talks to AWS directly. It does not go through CloudFormation. This has not been measured yet, so there are no numbers here. They will be added.
- **Easy to test.** More than 1,100 tests run in a few seconds. They need no AWS login.

**What is in it today**

| Item | Value |
|---|---|
| Platform | `datalake` (code: `dl`) |
| Accounts | `dev`, `uat`, `prod` |
| Module | `poc-pulumi-bucket`: one private S3 bucket |
| Module | `poc-pulumi-compute`: 2 pipelines. Each one is 1 Lambda function, 1 Glue job and 1 Step Functions state machine (dummy work) |
| Module | `poc-pulumi-dashboard`: one CloudWatch dashboard for the state machines of `poc-pulumi-compute` (no alarms yet) |
| Module | `poc-cdk-bucket`, `poc-cdk-compute`, `poc-cdk-dashboard`: the same three modules built with AWS CDK, to compare the deploy time of the two engines |

**Common commands**

Run them from this folder. `P` is the platform, `A` is the account, `M` is the module.

```bash
make env                                  # install Python packages
make test                                 # run all tests
make lint                                 # format and check the code

make bootstrap P=dl A=dev                 # one-time setup of an account (see Engine)
make preview   P=dl A=dev M=poc-pulumi-bucket    # show what would change
make diff      P=dl A=dev M=poc-pulumi-bucket    # show it in detail
make deploy    P=dl A=dev M=poc-pulumi-bucket    # make the change
make refresh   P=dl A=dev M=poc-pulumi-bucket    # read the real state from AWS (Pulumi only)
make outputs   P=dl A=dev M=poc-pulumi-bucket    # show the results (for example the bucket name)
make destroy   P=dl A=dev M=poc-pulumi-bucket    # remove everything in this stack

# the whole chain: poc-pulumi-bucket, then poc-pulumi-compute, then poc-pulumi-dashboard, in the right order
make deploy    P=dl A=dev M=poc-pulumi-dashboard UPSTREAM=1
```

Add `UPSTREAM=1` to also run the modules this one needs.
Add `DOWNSTREAM=1` to also run the modules that need this one.

The targets are the same for every engine. The engine of the module (`engine` in `module.yml`) turns them into its own commands:

| Target | `pulumi` engine | `cdk` engine |
|---|---|---|
| `deploy` | `pulumi up` | `cdk deploy` |
| `preview` | `pulumi preview` | `cdk diff` |
| `diff` | `pulumi preview --diff` | `cdk diff` |
| `destroy` | `pulumi destroy` | `cdk destroy` |
| `refresh` | `pulumi refresh` | not supported |
| `outputs` | `pulumi stack output` | read from CloudFormation |

If an engine does not support a target, the runner stops before it runs anything.

**Current status**

- Account IDs in `account.yml` are placeholders (`000000000000`). Put in the real ones before the first run.
- No module has been deployed to AWS yet. The tests use no AWS login, so they show that the code is consistent, not that AWS accepts it. Only `make preview` against a real account can check that.
- The `cdk` engine and the example module `poc-cdk-bucket` have not been tried against AWS either.
- `poc-pulumi-compute` and `poc-pulumi-dashboard` pass their unit tests. The IAM permissions of the Glue jobs and the Step Functions role are the most likely to need a small fix on the first real run.
- Bootstrap creates a "parent role", but deploys do not use it yet. The role can only read and write the state bucket.
- Pulumi runs with an empty config passphrase, because no stack has a secret. Change this before the first secret is added.
- There is no CI pipeline yet.
- `make preview` and `make deploy` of `poc-pulumi-compute` download the Lambda layer packages from PyPI, so they need internet access. Downloads are kept in `.store/`.

## Architecture

### The big picture

```
make preview P=dl A=dev M=poc-pulumi-bucket
                 |
                 v
        engine  (the driver)
          runner - finds the stack and picks the tool
          pulumi / cdk - run the Pulumi or the CDK command line
                 |
      +----------+------------------+
      | reads settings              | runs
      v                             v
 workspace                     module code
   platform                    platforms/datalake/modules/poc-pulumi-bucket
    -> account                   uses:     engine.pulumi.stack (cdk: engine.cdk.stack)
    -> module                    may use:  library/
                                     |
                                     | creates
                                     v
                                AWS account
                                (the resources + the state bucket)
```

In one sentence: **workspace knows what exists, engine knows how to run it, platform holds the real settings and code, and library holds shared code.**

**Four words that appear often**

| Word | Meaning | Example |
|---|---|---|
| Platform | A group of related things that are managed | `datalake` |
| Account | One AWS account of the platform | `dev`, `uat`, `prod` |
| Module | One piece of infrastructure | `poc-pulumi-bucket` |
| Stack | One module in one account | `dl-dev-poc-pulumi-bucket-stack` |

A stack name is always `<platform>-<account>-<module>-stack`.

**Folder layout**

```
pulumi-poc/
├── makefile              # the commands to run
├── workspace/            # reads and checks the settings
├── engine/               # runs Pulumi and CDK, sets up accounts
├── library/              # shared code
│   └── dl_pulumi/        # generic building blocks for Pulumi modules
│       ├── dl_aws/
│       │   └── dl_lambda/    # the part that is shipped into Lambda functions
│       └── dl_github/    # GitHub parts (not deployed yet)
└── platforms/
    └── datalake/                     # a platform
        ├── platform.yml              # platform settings
        ├── accounts/
        │   ├── datalake-dev/account.yml
        │   ├── datalake-uat/account.yml
        │   └── datalake-prod/account.yml
        └── modules/
            ├── poc-pulumi-bucket/           # a module
            │   ├── module.yml        # module settings
            │   ├── module.py         # builds the stack
            │   ├── components/       # groups of resources
            │   └── tests/
            ├── poc-pulumi-compute/          # a module: Lambda, Glue, Step Functions
            │   ├── spec.py           # the settings that are the same in every account
            │   ├── handlers/         # code that runs in the Lambda functions
            │   └── jobs/             # code that runs in the Glue jobs
            ├── poc-pulumi-dashboard/        # a module: CloudWatch dashboard
            ├── poc-cdk-bucket/              # a module with engine `cdk`: it has its own makefile
            ├── poc-cdk-compute/             # the same as poc-pulumi-compute, with CDK
            └── poc-cdk-dashboard/           # the same as poc-pulumi-dashboard, with CDK
```

### workspace

`workspace/` reads the `platforms/` folder and answers one question: **what exists?**

- It loads every platform, account and module.
- It checks the settings early and fails fast. For example: two modules with the same code, a module that needs a module that does not exist, or modules that need each other in a circle.
- It works out the order to deploy modules. Modules that others need come first. On destroy, the order is reversed.
- It builds the stack name in one place, so every tool uses the same name.
- It merges settings in layers: **platform, then account, then module**. If the same setting appears twice, the later layer wins. This applies to `resources`, `tags` and `.env` files.

`workspace/` also has a small package store (`PackageStore`). It downloads packages once and keeps them in `.store/`. `poc-pulumi-compute` uses it to get the wheels for its Lambda layer and Glue jobs.

### platform

`platforms/<name>/` holds the real settings and the infrastructure code. Today there is one: `datalake`.

**platform.yml** has the platform code, name and common tags.

**accounts/** has one folder per AWS account. Each `account.yml` has:

- the AWS account ID and region
- where Pulumi keeps its state (a state bucket) and the parent role name
- the settings for resources in that account

Example (dev):

```yaml
account:
  code: "dev"
  account: "000000000000"        # put the real account ID here
  region: "ap-southeast-2"
  bootstrap:
    state_bucket: "s3-stockland-sy-dl-d-pulumi-bootstrap"
    parent_role: "PulumiPocDeployParentRole"
  resources:
    bucket:
      poc-pulumi-bucket:
        name: "s3-stockland-sy-dl-d-poc-pulumi"
```

**modules/** has one folder per module. Each module has:

- `module.yml`: the module code, the engine (`pulumi` or `cdk`), and `upstream_modules` (modules it needs)
- `module.py`: the stack, which builds the resources
- `components/`: groups of related resources (for example `BucketUnit`)

**The `poc-pulumi-bucket` module** creates one S3 bucket. The security settings are fixed in code, so a settings change cannot make the bucket public:

- all public access is blocked
- data is encrypted (SSE-S3)
- only HTTPS requests are allowed

**To add a new module**

1. Create `platforms/datalake/modules/<name>/` with `module.yml`, `module.py`, `__main__.py` and `Pulumi.yaml` (copy `poc-pulumi-bucket`). For a CDK module, copy `poc-cdk-bucket` instead (see Engine).
2. Put the settings that differ per account in each `account.yml`. Things that are the same everywhere stay in code (see `poc-pulumi-compute`).
3. Write the resources in `components/`.
4. Add tests in `tests/`.
5. Run `make test`, then `make preview`.

**The `poc-pulumi-compute` and `poc-pulumi-dashboard` modules** are a demo of what Pulumi can do beyond one bucket. The work they do is dummy. The structure is the point:

- `poc-pulumi-compute` reads the bucket from `poc-pulumi-bucket`. `PIPELINES` in `spec.py` is `(1, 2)`. Each number creates one pipeline: a Lambda function, a Glue job (Glue 5.0, Spark ETL) and a Step Functions state machine that runs the function first and then the job.
- The Lambda layer holds the packages listed in `WHEELS` in `spec.py` (pandas, numpy and what they need). Each wheel is fetched through `PackageStore` for the Lambda CPU (arm64). The Glue jobs get the same packages for x86_64, because Glue workers use a different CPU. A package with version `None` takes the latest version, so that layer can change between two runs. Pin the version to avoid this.
- The Python runtime is the newest one the installed `pulumi-aws` knows. Upgrading `pulumi-aws` moves it, and the change shows in the pull request preview.
- IAM roles are built from what each piece uses. The state machine role may call exactly its own function and job. A test checks that no policy has a `*` action.
- `poc-pulumi-dashboard` reads the `states/list` output of `poc-pulumi-compute` and draws one block of widgets per state machine: execution counts and execution time. A new number in `PIPELINES` adds its widgets by itself. Alarms are not built yet.

Settings of these two modules are in code, not in `account.yml`, because every account gets the same functions and jobs. Only names and the account differ, and both come from the stack.

**The `poc-cdk-*` modules** build the same resources with AWS CDK, so the two engines can be timed on the same work. Names carry `poc-cdk` where the Pulumi ones carry `poc-pulumi`, so both sets can live in one account. Where CDK does it differently:

- `poc-cdk-compute` and `poc-cdk-dashboard` read the outputs of their upstream stack with `self.upstream(...)` while the app synthesizes, so the upstream stack must be deployed first (`UPSTREAM=1` does that).
- The Lambda layer and function code are CDK assets (uploaded to the CDK bootstrap bucket). The Glue script and wheels need their file names, so a `BucketDeployment` copies them into `poc-cdk-bucket`. The Pulumi module uploads every file as a bucket object.
- Step Functions and the dashboard use the CDK constructs (`LambdaInvoke`, `GlueStartJobRun`, `Dashboard`), which grant their own IAM permissions.
- The three modules share one conda environment, `dlcloud-poc-cdk`.

**Timing the two engines**

```bash
# once: make bootstrap P=dl A=dev (Pulumi), cdk bootstrap for the account (CDK)
make deploy P=dl A=dev M=poc-pulumi-dashboard UPSTREAM=1   # time it: bucket, compute, dashboard
make destroy P=dl A=dev M=poc-pulumi-bucket DOWNSTREAM=1

cd platforms/datalake/modules/poc-cdk-dashboard
make deploy A=dev UPSTREAM=1
make destroy A=dev DOWNSTREAM=1
```

Prefix a command with `time` to measure it. Run each one several times: the first Pulumi run and the first CDK run (asset upload) are slower than the next.

### library

`library/` is for code that **more than one module** needs, and for generic code that has no place in a single module.

```
library/
└── dl_pulumi/          # building blocks for Pulumi modules
    ├── dl_aws/
    │   └── dl_lambda/  # code for Lambda functions (today: the newest Python runtime)
    └── dl_github/      # GitHub parts (today: an IAM role for GitHub Actions, not deployed yet)
```

- `dl_pulumi` runs on the machine that deploys. It may import Pulumi.
- `dl_lambda` is meant to be copied into Lambda zips, so it must not import `engine` or `workspace`. `library/__init__.py` and `library/dl_pulumi/__init__.py` stay empty, because Lambda runs them before it reaches `dl_lambda`. Tests check this.
- A Lambda zip would keep the repository paths, so `from library.dl_pulumi.dl_aws.dl_lambda... import ...` is the same line on a laptop and in Lambda.

### engine

`engine/` does the work. It has three parts.

**runner** is what `make` calls.

- It takes the platform, account and module codes.
- It reads `module.yml` to choose the tool (`pulumi` or `cdk`).
- With `UPSTREAM=1` or `DOWNSTREAM=1`, it runs the related modules in the right order. It stops at the first error.

**pulumi** has three jobs.

- *command*: runs the Pulumi command line on one stack. It points Pulumi at the state bucket of that account.
- *bootstrap*: one-time setup for an account. It checks that the AWS login is for the right account, then creates the state bucket (private, versioned, encrypted) and the parent role. It is safe to run again.
- *stack*: the base classes that module code uses:

  | Class | Job |
  |---|---|
  | `StackFramework` | The base of a module's stack. It sets up the AWS provider for the right account and region, and adds the common tags. |
  | `StackComponent` | A group of resources inside a stack. |
  | `StackUpstream` | Reads the outputs of another module, for example a VPC id. |
  | `StackProgram` | The entry point. It builds the stack and exports its outputs. |
  | `StackContext` | Read-only settings for one stack. It lives in `workspace/stackcontext.py` and is shared with the `cdk` engine. |

  There are also test helpers, so a module can be tested without AWS.

**cdk** runs the `cdk` CLI on a module with `engine: cdk`, and reads `outputs` from CloudFormation. `engine/cdk/stack` has `StackFramework` and `StackProgram` for CDK modules, like the Pulumi side. A module may use them, but does not have to. The module decides how its app starts (`cdk.json`, or `app.py` without one). The CloudFormation stack name is `<platform>-<account>-<module>-stack`, or `cdk.stack_name` in `module.yml` to adopt a stack that already exists under another name. It refuses to run when the credentials belong to another account than `account.yml`.

A CDK module owns its environment, so it can pin its own versions: `environment.yml` (conda env `dlcloud-<folder>`: Python, Node and `uv`; the three `poc-cdk-*` modules share `dlcloud-poc-cdk`), `requirements.in` / `requirements.txt`, `package.json` for the `cdk` CLI, and a `makefile` of its own. Work from the module folder; `poc-cdk-bucket` is the template to copy:

```bash
cd platforms/datalake/modules/poc-cdk-bucket
make env                 # create or update the conda environment
make install             # Python packages with uv, the cdk CLI with npm
make test                # tests of this module, in its environment
make diff A=dev          # preview, deploy, destroy, outputs work the same way
make lock                # after changing requirements.in
```

The root `make test` skips every module that has an `environment.yml`.

**What happens on `make deploy P=dl A=dev M=poc-pulumi-bucket`**

1. `runner` reads the codes and finds the stack `dl-dev-poc-pulumi-bucket-stack`.
2. `workspace` loads the merged settings (platform, then account, then module).
3. `pulumi` points the Pulumi command line at the dev state bucket.
4. Pulumi runs `__main__.py`, which uses `StackProgram` to build the stack from `module.py`.
5. The AWS provider is locked to the dev account ID, so a wrong login fails instead of changing the wrong account.
6. The new state and the outputs are saved in the state bucket.

**One-time setup for a new account**

1. Put the real account ID and bucket names in `account.yml`.
2. Log in to AWS (for example `AWS_PROFILE=<profile>`).
3. Run `make bootstrap P=dl A=<account>`.
4. Run `make preview` and `make deploy`.
