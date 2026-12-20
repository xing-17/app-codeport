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
| Module | `poc-bucket`: one private S3 bucket |
| Module | `poc-compute`: 2 Lambda functions, 2 Glue jobs and 1 Step Functions state machine (dummy work) |
| Module | `poc-dashboard`: one CloudWatch dashboard and alarms for `poc-compute` |

**Common commands**

Run them from this folder. `P` is the platform, `A` is the account, `M` is the module.

```bash
make env                                  # install Python packages
make test                                 # run all tests
make lint                                 # format and check the code

make bootstrap P=dl A=dev                 # one-time setup of an account (see Engine)
make preview   P=dl A=dev M=poc-bucket    # show what would change
make deploy    P=dl A=dev M=poc-bucket    # make the change
make outputs   P=dl A=dev M=poc-bucket    # show the results (for example the bucket name)
make destroy   P=dl A=dev M=poc-bucket    # remove everything in this stack

# the whole chain: poc-bucket, then poc-compute, then poc-dashboard, in the right order
make deploy    P=dl A=dev M=poc-dashboard UPSTREAM=1
```

Add `UPSTREAM=1` to also run the modules this one needs.
Add `DOWNSTREAM=1` to also run the modules that need this one.

**Current status**

- Account IDs in `account.yml` are placeholders (`000000000000`). Put in the real ones before the first run.
- The CDK engine is only a placeholder. Only Pulumi works today.
- Bootstrap creates a "parent role", but deploys do not use it yet.
- There is no CI pipeline yet.
- `poc-compute` and `poc-dashboard` pass their unit tests, but have not been deployed. The account IDs are placeholders, so only `make preview` against a real account can check them. The IAM permissions of the Glue jobs and the Step Functions role are the most likely to need a small fix on the first real run.
- `make preview` and `make deploy` of `poc-compute` download the Lambda layer packages from PyPI, so they need internet access. Downloads are kept in `.store/`.

## Architecture

### The big picture

```
make preview P=dl A=dev M=poc-bucket
                 |
                 v
        engine  (the driver)
          runner - finds the stack and picks the tool
          pulumi - runs the Pulumi command line
                 |
      +----------+------------------+
      | reads settings              | runs
      v                             v
 workspace                     module code
   platform                    platforms/datalake/modules/poc-bucket
    -> account                   uses:     engine.pulumi.stack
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
| Module | One piece of infrastructure | `poc-bucket` |
| Stack | One module in one account | `dl-dev-poc-bucket-stack` |

A stack name is always `<platform>-<account>-<module>-stack`.

**Folder layout**

```
pulumi-poc/
├── makefile              # the commands to run
├── workspace/            # reads and checks the settings
├── engine/               # runs Pulumi and sets up accounts
├── library/              # shared code
│   └── dl_pulumi/        # generic building blocks for Pulumi modules
│       └── dl_lambda/    # the part that is shipped into Lambda functions
└── platforms/
    └── datalake/                     # a platform
        ├── platform.yml              # platform settings
        ├── accounts/
        │   ├── datalake-dev/account.yml
        │   ├── datalake-uat/account.yml
        │   └── datalake-prod/account.yml
        └── modules/
            ├── poc-bucket/           # a module
            │   ├── module.yml        # module settings
            │   ├── module.py         # builds the stack
            │   ├── components/       # groups of resources
            │   └── tests/
            ├── poc-compute/          # a module: Lambda, Glue, Step Functions
            │   ├── contract.py       # what it promises to the modules after it
            │   ├── handlers/         # code that runs in the Lambda functions
            │   └── jobs/             # code that runs in the Glue jobs
            └── poc-dashboard/        # a module: dashboard and alarms
```

### workspace

`workspace/` reads the `platforms/` folder and answers one question: **what exists?**

- It loads every platform, account and module.
- It checks the settings early and fails fast. For example: two modules with the same code, a module that needs a module that does not exist, or modules that need each other in a circle.
- It works out the order to deploy modules. Modules that others need come first. On destroy, the order is reversed.
- It builds the stack name in one place, so every tool uses the same name.
- It merges settings in layers: **platform, then account, then module**. If the same setting appears twice, the later layer wins. This applies to `resources`, `tags` and `.env` files.

`workspace/` has a small package store. No module uses it yet.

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
      poc-bucket:
        name: "s3-stockland-sy-dl-d-pulumi-poc"
```

**modules/** has one folder per module. Each module has:

- `module.yml`: the module code, the engine (`pulumi`), and `upstream_modules` (modules it needs)
- `module.py`: the stack, which builds the resources
- `components/`: groups of related resources (for example `BucketUnit`)

**The `poc-bucket` module** creates one S3 bucket. The security settings are fixed in code, so a settings change cannot make the bucket public:

- all public access is blocked
- data is encrypted (SSE-S3)
- only HTTPS requests are allowed

**To add a new module**

1. Create `platforms/datalake/modules/<name>/` with `module.yml`, `module.py`, `__main__.py` and `Pulumi.yaml` (copy `poc-bucket`).
2. Put the settings that differ per account in each `account.yml`. Things that are the same everywhere stay in code (see `poc-compute`).
3. Write the resources in `components/`.
4. Add tests in `tests/`.
5. Run `make test`, then `make preview`.

**The `poc-compute` and `poc-dashboard` modules** are a demo of what Pulumi can do beyond one bucket. The work they do is dummy. The structure is the point:

- `poc-compute` reads the bucket from `poc-bucket` and creates 2 Lambda functions, 2 Glue jobs (Glue 5.1, Spark ETL) and a Step Functions state machine that runs them: validate, then both Glue jobs side by side, then summarize.
- The Lambda layer is built from **`uv.lock`**. The packages and versions come from the dependency group `lambda` in `pyproject.toml`. Each wheel is fetched through `PackageStore` for the Lambda CPU (arm64) and checked against the sha256 in `uv.lock`. No second requirements file exists.
- The Python runtime is the newest one the installed `pulumi-aws` knows. Upgrading `pulumi-aws` moves it, and the change shows in the pull request preview.
- IAM roles are built from what each piece uses. The state machine role may call exactly the functions and jobs in the state machine definition. A rule in code rejects `*` actions, and `*` resources without a condition.
- `poc-dashboard` reads `contract.py` of `poc-compute` and draws one block of widgets and alarms per function and job. A new function in the contract adds its widgets and alarms by itself.
- Dashboard and handlers share one metric list (`library/dl_pulumi/dl_lambda/metrics.py`), so a metric cannot be written under one name and drawn under another.

Settings of these two modules are in code, not in `account.yml`, because every account gets the same functions and jobs. Only names and the account differ, and both come from the stack.

### library

`library/` is for code that **more than one module** needs, and for generic code that has no place in a single module.

```
library/
└── dl_pulumi/          # building blocks for Pulumi modules (naming, IAM, Lambda, Glue, Step Functions, dashboards)
    └── dl_lambda/      # code that runs inside Lambda functions
```

- `dl_pulumi` runs on the machine that deploys. It may import Pulumi.
- `dl_lambda` is copied into every Lambda zip, so it must not import Pulumi, `engine` or `workspace`, and must not import from `dl_pulumi`. `library/__init__.py` and `library/dl_pulumi/__init__.py` stay empty, because Lambda runs them before it reaches `dl_lambda`. Tests check all of this.
- The zip keeps the repository paths, so `from library.dl_pulumi.dl_lambda... import ...` is the same line on a laptop and in Lambda.

### engine

`engine/` does the work. It has four parts.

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
  | `StackContext` | Read-only settings for one stack. |

  There are also test helpers, so a module can be tested without AWS.

**cdk** is a placeholder. It finds the stack but cannot run it yet.

**What happens on `make deploy P=dl A=dev M=poc-bucket`**

1. `runner` reads the codes and finds the stack `dl-dev-poc-bucket-stack`.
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
