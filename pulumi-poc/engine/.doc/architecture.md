# engine: Architecture

## Overview

`engine/` is the part of app-dlcloud that **does the work**. It takes a stack (platform, account, module) and an action such as `deploy`, and it runs the right tool for it: the Pulumi command line or the CDK command line.

It does not know what exists. That is the job of `workspace/`. It does not hold the real settings or the cloud code. That is the job of `platforms/`. It only knows **how to run** things.

**What it does**

- Turns one `make deploy P=dl A=dev M=poc-bucket` into the right Pulumi or CDK command.
- Runs the modules around a module in the right order (`UPSTREAM=1`, `DOWNSTREAM=1`).
- Sets up a new AWS account once (**bootstrap**): the state bucket and the parent role.
- Gives module authors the base classes for a stack (`StackFramework`, `StackComponent`, `StackProgram` ...).
- Gives module authors test helpers, so a module can be tested without an AWS login.

**What it does not do**

- It does not read `platform.yml`, `account.yml` or `module.yml` itself. It asks `workspace/`.
- It does not import module code by itself. A module's `__main__.py` (Pulumi) or `app.py` (CDK) starts the engine, and the engine then imports the module.

**Four words that appear often** (the same words as in the main [README](../README.md))

| Word | Meaning | Example |
|---|---|---|
| Platform | A group of related things that are managed | `datalake` (code `dl`) |
| Account | One AWS account of the platform | `dev`, `uat`, `prod` |
| Module | One piece of infrastructure | `poc-bucket` |
| Stack | One module in one account | `dl-dev-poc-bucket-stack` |

Three more words, used only in this file:

| Word | Meaning |
|---|---|
| Engine | The tool that talks to AWS for a module: `pulumi` or `cdk`. Set by `engine` in `module.yml` (default `pulumi`). |
| Action | What to do with a stack, in words that belong to no engine: `deploy`, `preview`, `diff`, `destroy`, `refresh`, `outputs`. |
| State bucket | The S3 bucket in each account where Pulumi saves what it has built. |

## The big picture

```
make deploy P=dl A=dev M=poc-bucket UPSTREAM=1
          |
          v
 engine.runner  ----- asks ----->  workspace
   StackPlan                        which modules? what order? which engine?
          |
          | one runner per stack, in order
          v
 +--------------------+--------------------+
 | engine.pulumi      | engine.cdk         |
 |  PulumiCommand     |  CdkCommand        |
 |  runs `pulumi ...` |  runs `cdk ...`    |
 +---------+----------+---------+----------+
           |                    |
           v                    v
   module __main__.py      module app.py
   StackProgram.run()      StackProgram.run()
           |                    |
           v                    v
   module.py  class Stack(StackFramework)
           |
           v
        AWS account
```

In one sentence: **`runner` decides what to run and in which order, `pulumi` and `cdk` run it with their own tool, and `StackFramework` and friends are what a module's code is built on.**

## Folder layout

```
engine/
├── __init__.py          # re-exports every public class, e.g. `from engine import StackFramework`
├── runner/              # decides WHAT to run and in which order (engine-neutral)
│   ├── action.py        #   StackAction: deploy, preview, diff, destroy, refresh, outputs
│   ├── plan.py          #   StackPlan: one action over one or more stacks
│   ├── runner.py        #   StackRunner (the interface) and runner_for()
│   └── __main__.py      #   `python -m engine.runner`, what `make` calls
├── pulumi/              # the Pulumi engine
│   ├── command.py       #   PulumiCommand: the Pulumi command line on one stack
│   ├── bootstrap/       #   one-time setup of an account (state bucket, parent role)
│   └── stack/           #   base classes for a module's code, and test helpers
├── cdk/                 # the AWS CDK engine
│   ├── command.py       #   CdkCommand: the CDK command line on one stack
│   ├── naming.py        #   the CloudFormation stack name
│   ├── outputs.py       #   reads outputs from CloudFormation
│   └── stack/           #   optional base classes for a CDK module
└── _test/               # end-to-end tests that use several parts together
```

Each part also has its own `tests/` folder with unit tests next to the code.

**Who may import whom**

- `engine` imports `workspace`. `workspace` never imports `engine`.
- `runner` is engine-neutral. It loads `engine.pulumi` or `engine.cdk` only when a module needs it (inside `runner_for`), so there is no circular import.
- `aws_cdk` is imported only in `engine/cdk/stack/`. It is not imported from `engine/__init__.py`, so a Pulumi-only machine does not need it.
- `StackContext` lives in `workspace/stackcontext.py` because both engines use it. `engine/pulumi/stack/context.py` only re-exports it.

## runner

`runner/` is the front door. `make deploy`, `make preview` and the other targets all call `python -m engine.runner -P <platform> -A <account> -M <module> [--upstream] [--downstream] <action> [options]`.

| Piece | Job |
|---|---|
| `StackAction` | The list of actions. It also knows if an action is `scoped`: every action is, except `outputs`. Only scoped actions may run with `--upstream` or `--downstream`. |
| `StackRunner` | The **interface** that every engine must offer for one stack: `engine`, `actions` (what it supports), `coord`, `cwd` and `run(args)`. |
| `runner_for()` | Reads `engine` of the module in `module.yml` and gives back a `PulumiCommand` or a `CdkCommand`. An unknown engine raises `RunnerError`. |
| `StackPlan` | One action over one stack, or over a chain of stacks. Builds the list of runners, checks it, then runs it. |

**How `StackPlan` works**

1. It parses the action. An unknown word raises `RunnerError` and lists the valid ones.
2. If `--upstream` or `--downstream` is set, the action must be scoped.
3. It asks the module graph of the platform for the modules (`modules_graph.select(...)`). The result is in deploy order: modules that others need come first.
4. For `destroy` the list is reversed, so the modules that need others are removed first.
5. It builds one runner per module. Each module uses **its own engine**, so one plan may mix Pulumi and CDK modules.
6. It checks that every runner supports the action. This happens for **all** stacks **before the first one runs**. If one engine cannot do it (for example `refresh` with CDK), nothing runs at all.
7. It runs the stacks one by one and **stops at the first non-zero exit code**.

Status lines (`pulumi deploy dl-dev-poc-bucket-stack (...)`) go to stderr. Stdout carries only what the engine prints, so it is safe to pipe.

## pulumi

### command

`PulumiCommand` is the Pulumi command line aimed at one stack.

It turns an action into Pulumi words:

| Action | Pulumi command |
|---|---|
| `deploy` | `pulumi up` |
| `preview` | `pulumi preview` |
| `diff` | `pulumi preview --diff` |
| `destroy` | `pulumi destroy` |
| `refresh` | `pulumi refresh` |
| `outputs` | `pulumi stack output` |

The full command is:

```
pulumi --cwd <module folder> --stack <platform>-<account>-<module>-stack <pulumi words> <your options>
```

Options after the action are passed on as they are, for example `deploy --yes`.

Two environment variables are set for the Pulumi process:

- `PULUMI_BACKEND_URL` is the state bucket of the account. It decides where the state lives, not whatever `pulumi login` left behind on the laptop.
- `PULUMI_CONFIG_PASSPHRASE` is set to an empty string if it is not set already, because no stack has a secret yet.

If `pulumi` is not on `PATH`, it raises `PulumiError`.

### bootstrap

Pulumi needs somewhere to keep its state. In this project that is an S3 bucket in each account. **Bootstrap** creates it, and a role next to it. It runs once per account, before the first deploy.

```
make bootstrap P=dl A=dev
   |
   v
python -m engine.pulumi.bootstrap -P dl -A dev   -> creates things, prints the backend URL on stdout
   |
   v
pulumi login "<backend URL>"
```

| Piece | Job |
|---|---|
| `BootstrapContext` | Read-only facts for one account: account id, region, state bucket name, parent role name, ARN, backend URL. Names come from `account.yml` (`bootstrap.state_bucket`, `bootstrap.parent_role`); if they are not set, the defaults are `<platform>-<account>-pulumi-states` and `PulumiDeployParentRole`. A bucket name that is not valid for S3 raises `BootstrapError` **before** AWS is touched. |
| `Bootstrap` | Does the work with `boto3`. Method `ensure()`. |
| `BootstrapResult` | What happened: bucket name, backend URL, role ARN, and whether this run created the bucket and the role. |
| `parent-role-policy.yml` | Who may assume the role (`trust`) and what the role may do (`permissions`). Placeholders (`{{ state_bucket }}`, `{{ account_id }}`, `{{ region }}`) are filled in before use. |

**What `ensure()` does, in order**

1. **Account check.** It asks STS who you are. If the credentials belong to another account than the one in `account.yml`, it stops. This protects you from a stray AWS profile.
2. **State bucket.** If it is missing, it creates it. A "forbidden" answer means another account owns that name, so it stops. Then it makes sure the bucket is private (all public access blocked), encrypted (`AES256`) and versioned. Versioning is switched on **last**, so "versioning is not on" means a run died halfway and the bucket gets finished.
3. **Parent role.** It creates the role if it is missing. If the role exists but its trust policy differs from the file, it updates it. It then checks the attached policy `ParentRolePolicy` separately and sets it if it differs. So a run that died after creating the role is finished by the next run.

It is **safe to run again**. A bucket or role that is already complete is not changed, except that the trust and permissions are put back to what `parent-role-policy.yml` says.

Today the parent role may only list the state bucket and read, write and delete the objects in it. Deploys do not use it yet (see the main [README](../README.md), Current status).

You can print only the backend URL with `python -m engine.pulumi.bootstrap -P dl -A dev --url`. It makes no AWS call and creates nothing.

### stack

This is the code that **module authors use**. A module does not call Pulumi in a free-style way. It builds on these classes.

| Class | Job |
|---|---|
| `StackProgram` | The entry point. `from_module(path)` imports `<module name>.module`, and `run()` builds the stack and exports its outputs. |
| `StackFramework` | The base of a module's `Stack`. It makes the AWS provider and holds the outputs. |
| `StackComponent` | A group of resources inside a stack, for example `BucketUnit`. |
| `StackOutputs` | The outputs of a stack. Every write is checked. |
| `StackUpstream` | Reads the outputs of another module. |
| `StackContext` | Read-only settings of one stack. Lives in `workspace/`. |
| `StackTestCase` | Base class for module tests (in `stack/testing.py`). |

**How a stack is started**

A module has a tiny `__main__.py`, and `Pulumi.yaml` tells Pulumi to run it:

```python
from pathlib import Path

from engine.pulumi.stack import StackProgram

StackProgram.from_module(Path(__file__).parent).run()
```

Then:

1. `from_module` adds the folder **above** the module to `sys.path` and imports `<module name>.module`. So the module's code can use relative imports (`from .components...`). It takes the class `Stack` from `module.py`.
2. `run()` asks Pulumi for the selected stack and project, and builds a `StackContext` with `StackContext.from_stack`. The stack name must exist in the workspace, and the Pulumi project must be the module code. If not, it raises `NotFoundError`.
3. It loads the layered `.env` files into the process (`inject_dotenv`).
4. It builds `Stack(context)`.
5. It exports the outputs.

**`StackFramework`**

When it is created, it makes one AWS provider that is **locked** to the account and region of the stack:

- `allowed_account_ids=[account id]`. If the login is for another account, the run fails instead of changing the wrong account.
- `default_tags` are the layered tags (platform, then account, then module). So a resource does not repeat them. A resource only adds tags about itself.

It gives the module three tools:

- `self.opts(...)`: resource options with this provider. Pass it to every resource, for example `Bucket("bucket/data", opts=self.opts())`.
- `self.upstream("network")`: a reference to a module this one needs. Only modules listed in `upstream_modules` are allowed. Otherwise it raises `NotFoundError`.
- `self.outputs`: the outputs of the stack.

**`StackComponent`**

A component is a Pulumi `ComponentResource`. The resources made inside it belong to it, which keeps the resource tree tidy.

- `self.opts(...)` gives options for a child: parent is the component, and the stack's provider is passed on.
- Its Pulumi type name is `<platform>:<module>:<ClassName>` unless you give a token.
- Call `self.done()` **last**. It registers the component outputs and merges them into the stack outputs. If a key is already in the stack outputs, it raises `StackOutputError`.

**`StackOutputs` and `StackUpstream`**

An output key is lowercase words joined by `_`, `-` or `/`, and the convention is `<resource name>/<attribute>`, for example `vpc/main/id` or `bucket/general/arn`. Empty values, `None` and whole resource objects are rejected. Secrets must be passed as `Output.secret(...)`.

`StackUpstream` reads the outputs of another stack with a Pulumi `StackReference`. The stack name it uses is `organization/<module>/<platform>-<account>-<module>-stack`, in the **same account**.

- `require("key")` fails the update if the output is missing. Secrets stay secret.
- `get("key")` gives nothing if the output is missing.

So this one line replaces copying IDs by hand:

```python
self.outputs["vpc/main/id"] = self.upstream("network").require("vpc/main/id")
```

**Testing a module**

`StackTestCase` runs a module's `Stack` against a **mocked** Pulumi engine. No AWS login is needed. It records every resource that was registered, so a test can check its type, its name and its inputs:

```python
class TestStorageStack(StackTestCase):
    module = "storage"
    resources = {"bucket": {"data": {"name": "prod-data"}}}

    def test_creates_data_bucket(self):
        self.build(Stack)
        _bucket = self.resource("bucket/data", "aws:s3/bucket:Bucket")
        assert _bucket.inputs["bucket"] == "prod-data"
```

Fake outputs of upstream stacks are given in `stack_references`. A test sees only the type, name and inputs of a resource. Options such as `protect` are not visible there.

## cdk

The `cdk` engine lets a module with `engine: cdk` use the **same** `make` targets as a Pulumi module.

### command

`CdkCommand` is the CDK command line aimed at one stack. It offers every action except `refresh`, because CDK has no command for it. `StackPlan` refuses `refresh` for a CDK module before anything runs.

| Action | What runs |
|---|---|
| `deploy` | `cdk deploy <stack name>` |
| `preview`, `diff` | `cdk diff <stack name> --no-fail` (a diff that finds changes is not a failure) |
| `destroy` | `cdk destroy <stack name>` |
| `outputs` | Not a CLI call. It reads the outputs of the CloudFormation stack with `boto3` and prints them as JSON. It takes no options except `--show-secrets`, which does nothing because CloudFormation outputs hold no secrets. |

**How it finds the app and the tool**

- If the module has a `cdk.json`, `cdk` reads the app command from it. If not, `--app "<python> app.py"` is added.
- The `cdk` program is the one in the nearest `node_modules/.bin/cdk` above the module folder. If there is none, it uses `cdk` on `PATH`. If it finds neither, it raises `CdkError`.
- The module must have a `cdk.json` or an `app.py`.

**What it checks before it runs**

- If the module has an `environment.yml`, the active conda environment must have the same name. If not, it stops and asks you to run it from the module folder with `make`. A CDK module owns its environment, see the main [README](../README.md).
- The AWS credentials must belong to the account in `account.yml` (checked with STS), for the actions that touch AWS and for `outputs`. It never changes the wrong account.

**What it gives to the app**

The environment of the `cdk` process has the codes of the stack, so the app knows what to build:

| Variable | Value |
|---|---|
| `DL_PLATFORM`, `DL_ACCOUNT`, `DL_MODULE` | The codes of the stack |
| `CDK_DEFAULT_ACCOUNT`, `CDK_DEFAULT_REGION` | The account and region of the stack |
| `AWS_REGION`, `AWS_DEFAULT_REGION` | The region of the stack |

These are set **over** whatever the shell has, so the account in `account.yml` wins.

### naming

`resolve_stack_name()` gives the CloudFormation stack name.

- By default it is `<platform>-<account>-<module>-stack`, the same as the Pulumi stack name.
- A module can set `cdk.stack_name` in `module.yml` to **adopt a stack that already exists** under another name, so its resources are not replaced. The text may use `{platform}`, `{account}`, `{module}`, `{account_id}` and `{region}`.
- The result must be a valid CloudFormation name: letters, digits and `-`, starting with a letter, at most 128 characters. Any other placeholder or an invalid result raises `CdkError`.

### stack

`engine/cdk/stack` is a convenience, not a rule. A module may build its own `cdk.Stack`, as long as the stack name is `resolve_stack_name(...)`, because `cdk` picks the stack by name.

| Class | Job |
|---|---|
| `StackFramework` | A `cdk.Stack` whose name, account, region and tags come from the `StackContext`. It uses `CliCredentialsStackSynthesizer` by default, so a migrated stack keeps its assets. |
| `StackProgram` | The entry point. Same idea as the Pulumi one: `from_module(...)` then `run()`. |

`app.py` of a CDK module looks like the Pulumi `__main__.py`:

```python
from pathlib import Path

from engine.cdk.stack import StackProgram

StackProgram.from_module(Path(__file__).parent).run()
```

`run()` reads the three codes from the environment (`DL_PLATFORM` ...), builds the `StackContext`, loads the `.env` files, creates `cdk.App`, builds `Stack(app, context)` and calls `synth()`. If the codes are missing (the app was started by hand), it raises `CdkError` and asks you to use `make`.

`engine/cdk/PLAN.md` is the old planning note of this engine, written in Chinese. The engine is built, and parts of the note are out of date.

## What happens on `make deploy P=dl A=dev M=poc-bucket`

1. `make` runs `python -m engine.runner -P dl -A dev -M poc-bucket deploy`.
2. `StackPlan` loads the workspace and picks the module list (just `poc-bucket`, or the chain with `UPSTREAM=1`).
3. `runner_for` reads `engine: pulumi` in `module.yml` and creates a `PulumiCommand`. It also checks that the engine supports `deploy`.
4. `PulumiCommand` works out the state bucket of the dev account and runs `pulumi --cwd <poc-bucket folder> --stack dl-dev-poc-bucket-stack up`.
5. Pulumi runs `__main__.py` of the module. `StackProgram` finds the stack, builds the `StackContext`, and builds `Stack` from `module.py`.
6. `StackFramework` makes the AWS provider locked to the dev account. The resources are made with it.
7. Pulumi creates what is missing and saves the state in the state bucket. The outputs are exported.
8. The exit code goes back up. If it is not zero, `StackPlan` stops.

With `engine: cdk` in step 3, the runner creates a `CdkCommand` instead. Step 4 becomes `cdk deploy <stack name>` in the module folder, and steps 5 and 6 are done by the module's `app.py` and the CDK `StackFramework`.

## Errors

| Error | Raised when |
|---|---|
| `RunnerError` | Unknown action, unknown engine, an action the engine does not support, or `--upstream` with `outputs`. |
| `PulumiError` | `pulumi` is not on `PATH`. It is a `RunnerError`. |
| `BootstrapError` | An invalid state bucket name, wrong AWS account, a bucket name taken by someone else, or an AWS call that failed. |
| `CdkError` | Invalid stack name, wrong conda environment, `cdk` not found, no `cdk.json` or `app.py`, wrong AWS account, or CloudFormation cannot be read. It is a `RunnerError`. |
| `StackError`, `StackOutputError` | A module gave an invalid output key or value, or two outputs have the same key. |

Errors from `workspace` pass through. The command line entry points catch `NodeError` (`NotFoundError`, `DuplicateError` ...), `RunnerError` and `BootstrapError`. They print `run failed: ...` or `bootstrap failed: ...` to stderr and exit with 1, with no stack trace. Other errors, such as `ProfileError` and `StackError`, are not caught there and show the full trace.

## Tests

- **Unit tests** are in the `tests/` folder next to each part (`test_*_unit.py`). They need no AWS login.
- **End-to-end tests** are in `engine/_test/`. `AppTree` builds a small app root on disk in a temp folder (platforms, accounts, modules). `PulumiHarness` mocks the Pulumi engine. `FakeAws` is a fake `boto3` for bootstrap. They test things like: bootstrap is safe to run twice, modules deploy in order and pass outputs downstream, and every public class is exported.
- Run them with `make test` from the root. To run one folder: `make test T=engine/runner`.
