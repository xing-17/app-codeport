# workspace: Architecture

## Overview

`workspace/` is the part of app-dlcloud that **knows what exists**. It reads the `platforms/` folder and answers questions like these:

- Which platforms, accounts and modules are there?
- Which stacks do they make? What is the name of each one?
- What are the settings of a stack, after the layers are merged?
- Which modules does a module need? In what order must they run?
- Where are the packages (for example Lambda layer wheels) that were downloaded once and kept?

It only **reads and checks**. It never talks to AWS, and it never runs Pulumi or CDK. That is the job of `engine/`. `workspace/` does not import `engine/`. The engine imports `workspace/`.

**What it does**

- Loads every platform, account and module, and checks them early. A mistake fails at load time, not in the middle of a deploy.
- Builds the stack name in one place, so every tool uses the same name.
- Merges settings in layers: **platform, then account, then module**.
- Builds the module graph, and works out the deploy order and the destroy order.
- Keeps a small store of downloaded packages.

**Four words that appear often** (the same words as in the main [README](../README.md))

| Word | Meaning | Example |
|---|---|---|
| Platform | A group of related things that are managed | `datalake` (code `dl`) |
| Account | One AWS account of the platform | `dev`, `uat`, `prod` |
| Module | One piece of infrastructure | `poc-pulumi-bucket` |
| Stack | One module in one account | `dl-dev-poc-pulumi-bucket-stack` |

Two more words, used only in this file:

| Word | Meaning |
|---|---|
| Node | A folder with a settings file in it: a platform, an account or a module. |
| Profile | The settings that were read from one `<kind>.yml` file, checked and read-only. |

## The big picture

```
platforms/                                     workspace/
  datalake/
    platform.yml  (+ platform.env)  --reads-->   Workspace
    accounts/                                      └─ Platform ("dl")
      datalake-dev/account.yml  ------reads-->          ├─ Account  dev, uat, prod
    modules/                                            ├─ Module   poc-pulumi-bucket, poc-pulumi-compute ...
      poc-pulumi-bucket/module.yml     ------reads-->          ├─ ModulesGraph   who needs whom
                                                        └─ StackCoord     account x module = stack

                                                StackContext = platform + account + module, merged
                                                (this is what a module's code reads)
```

In one sentence: **a `Workspace` has `Platform`s, a `Platform` has `Account`s and `Module`s, and every account and module pair is a stack.**

## Folder layout

```
workspace/
├── __init__.py       # re-exports every public class, e.g. `from workspace import Workspace`
├── workspace.py      # Workspace: the root, finds all platforms
├── platform.py       # Platform: its accounts, modules, module graph and stacks
├── account.py        # Account
├── module.py         # Module
├── _base.py          # BaseNode: what Platform, Account and Module have in common
├── modulesgraph.py   # ModulesGraph: dependencies and order
├── stackcoord.py     # StackCoord: where a stack lives, and its name
├── stackcontext.py   # StackContext: the merged settings of one stack
├── _errors.py        # NodeError and its children
├── profile/          # the settings files, one class per kind
├── package/          # the package store (downloaded packages kept on disk)
└── util/             # small helpers for paths, env files, env vars, pip and time
```

Each part has a `tests/` folder next to the code.

## Nodes: Workspace, Platform, Account, Module

All three kinds of node work the same way, in `BaseNode` (`_base.py`):

- A node is **a folder** that holds `<kind>.yml`. It is required.
- It may also hold `<kind>.env`. It is optional and reads as empty if missing.
- `BaseNode.collect(path)` loads every child folder as a node, and keys them by `code`. Folders that start with `.` or `_` are skipped. Two nodes with the same code raise `DuplicateError`.

```
<app root>/platforms/<platform>/platform.yml          platform.env
<app root>/platforms/<platform>/accounts/<account>/account.yml   account.env
<app root>/platforms/<platform>/modules/<module>/module.yml      module.env   module.py
```

| Class | Job |
|---|---|
| `Workspace` | The root. The app root is two levels above its own file, which is the `pulumi-poc` folder. It loads all platforms in `platforms/`. `Workspace.load()` gives one cached copy for the whole process. It also keeps the table of all stacks. |
| `Platform` | One platform. It loads its own `accounts/` and `modules/` (it creates the folders if they are missing), builds the `ModulesGraph`, and lists all stacks. |
| `Account` | One AWS account. Its profile has the account id and the region. |
| `Module` | One module. Its profile has the engine and the modules it needs. `endpoint` is the path of `module.py`. |

Accounts and modules belong to **one platform only**. The dependencies of a module are checked inside its platform. An account and a module may have the same code.

**What is checked at load time**

| Mistake | Error |
|---|---|
| A `<kind>.yml` is missing, unreadable, or has wrong content | `ProfileError` |
| Two accounts, or two modules, with the same code | `DuplicateError` |
| Two stacks with the same name (codes may contain `-`, so this can happen) | `DuplicateError` |
| `upstream_modules` names a module that does not exist | `NotFoundError` |
| Modules need each other in a circle | `DependencyCycleError` |
| `get_platform`, `get_account`, `get_module` with an unknown code | `NotFoundError` |

All of them, except `ProfileError`, are children of `NodeError`.

## Profile: the settings files

`profile/` has one class for each file kind. They use **pydantic**, so a wrong field name or a wrong value fails with a clear message. They are read-only after loading. Unknown fields are not allowed.

**Common fields** (every kind, in `BaseProfile`)

| Field | Meaning |
|---|---|
| `code` | Required. The unique id, used for lookup. |
| `name`, `alias`, `description` | Optional text. |
| `resources` | Free-form settings of the resources. Default is empty. |
| `tags` | AWS tags. Default is empty. |

**Fields of each kind**

| Kind | File | Extra fields |
|---|---|---|
| `PlatformProfile` | `platform.yml` | None. |
| `AccountProfile` | `account.yml` | `account` (12 digits), `region` (for example `ap-southeast-2`), `bootstrap` (optional: `state_bucket`, `parent_role`). |
| `ModuleProfile` | `module.yml` | `engine` (`pulumi` or `cdk`, default `pulumi`), `upstream_modules` (list of codes), `cdk` (optional: `stack_name`). |

`ModuleProfile` also checks these: no duplicates in `upstream_modules`, a module does not need itself, and `cdk` settings are allowed only when `engine` is `cdk`.

**How a file is read**

1. The YAML file is read. The file has one top-level key with the name of the kind, for example `module:`. If it is missing, it raises `ProfileError`.
2. `{{ ... }}` in the file is filled in **once**, using the top-level keys of the same file, for example `"{{ account.name }}-data"`. This runs in a sandbox. A name that does not exist is an error. A value that itself contains `{{ ... }}` is **not** filled in again.
3. The content is checked against the pydantic class.

## StackCoord: the name of a stack

`StackCoord` is where a stack lives: the codes of a platform, an account and a module. It holds only codes. It is the **one place** where names are made.

| Property | Value | Example |
|---|---|---|
| `stackname` | `<platform>-<account>-<module>-stack` | `dl-dev-poc-pulumi-bucket-stack` |
| `project` | The module code. It is the Pulumi project name. | `poc-pulumi-bucket` |
| `qualified_stackname` | `organization/<project>/<stackname>` | `organization/poc-pulumi-bucket/dl-dev-poc-pulumi-bucket-stack` |

Do **not** split a stack name by `-`, because codes may contain `-`. Use `StackCoord` instead. `organization` is always the same word, because a Pulumi bucket-based backend has no real organizations.

`with_module("other")` gives the same account in the same platform with another module. It is how a stack finds its upstream stacks.

## ModulesGraph: who needs whom

Each module lists the modules it needs in `upstream_modules` of its `module.yml`. `ModulesGraph` builds the graph from them, and checks it when it is created. If a module needs a module that does not exist, or there is a circle, it fails right away.

It gives every module a rank (a topological sort), so a module always comes after all that it needs.

| Method | Gives |
|---|---|
| `get(code)` | One module. |
| `upstreams(code, transitive=False)` | The modules it needs. With `transitive=True`, also the ones they need. |
| `downstreams(code, transitive=False)` | The modules that need it. |
| `select(code, upstream=False, downstream=False)` | The module and, if asked, everything it needs and everything that needs it, **in deploy order**. `engine.runner` uses this. |
| `order(codes, reverse=False, expand=True)` | A list of modules in deploy order, or in destroy order if `reverse=True`. `expand=True` also pulls in the related modules. |

Example (`poc-pulumi-bucket` <- `poc-pulumi-compute` <- `poc-pulumi-dashboard`):

```
select("poc-pulumi-dashboard", upstream=True)    -> poc-pulumi-bucket, poc-pulumi-compute, poc-pulumi-dashboard   (deploy order)
select("poc-pulumi-bucket", downstream=True)     -> poc-pulumi-bucket, poc-pulumi-compute, poc-pulumi-dashboard
the engine reverses this for destroy      -> poc-pulumi-dashboard, poc-pulumi-compute, poc-pulumi-bucket
```

Sorting by the global rank keeps even indirect order right. If A needs B and B needs C, and you pick only A and C, C still comes first.

## StackContext: the settings of one stack

`StackContext` is **what module code reads**. It joins one platform, one account and one module into a read-only view.

**Layers.** The later layer wins when the same key appears twice:

```
platform  ->  account  ->  module
(weakest)                 (strongest)
```

| Part | How it is merged |
|---|---|
| `resources` | Deep merge of the `resources` of the three layers (OmegaConf). Read-only. |
| `tags` | Same, for `tags`. |
| env | The `.env` files of the three layers, joined. `inject_dotenv()` puts them into `os.environ`. It overwrites by default; pass `overwrite=False` to keep existing values. |

**What it offers**

| Member | Gives |
|---|---|
| `stackcoord`, `stackname`, `project`, `qualified_stackname` | The names, from `StackCoord`. |
| `account_id`, `region` | From the account. |
| `homepath` | The module folder. |
| `get_resources(["bucket", "data"])` | `resources["bucket"]["data"]` as a plain dict. An unknown path raises `NotFoundError`. |
| `get_tags()` | The merged tags as a dict. The engine sets them as the default tags of the AWS provider. |
| `upstream_stackcoord("network")` | The stack of that module in the same account. The module must be listed in `upstream_modules`, otherwise `NotFoundError`. |

**How to make one**

| Method | Use when you have |
|---|---|
| `from_stackcoord(coord)` | A `StackCoord`. |
| `from_workspace(platform, account, module)` | The three codes. The CDK `app.py` does this. |
| `from_stack(stack, project)` | The stack name and the project that Pulumi selected. The Pulumi `StackProgram` does this. The project must be the module code of that stack, otherwise `NotFoundError`. |

They all look the nodes up in `Workspace.load()` unless you pass another workspace.

## package: the package store

Some modules need files from outside the repository. `poc-pulumi-compute`, for example, needs Python wheels for its Lambda layer and Glue jobs. The **package store** downloads them once and keeps them on disk, so the next run does not download them again.

```
.store/package/<kind>/<name>/
    .metafile.json      # what was asked for, what was really fetched, and when
    .package/           # the fetched files
```

The store is at `<app root>/.store/package` and is the same for the whole project: `PackageStore.load()`.

### Items: what can be fetched

An **item** is a description of one thing to fetch. It is identified by a **key**: `<kind>/<name>` (also written `<kind>:<name>`), for example `pypi_wheel/numpy-py311-linux`.

| Kind | Class | What it fetches |
|---|---|---|
| `pypi_wheel` | `PYPIWheel` | One wheel (`.whl` file) of a PyPI package, for one target. The target is explicit: `py_version` (for example `3.11`) and `platform` (for example `manylinux2014_x86_64`). So the result never depends on the machine that fetches it. |
| `pypi_code` | `PYPICode` | The source distribution of a PyPI package, unpacked. |
| `github_repo` | `GithubRepo` | The source of a GitHub repository at one commit, a shallow checkout **without** `.git`. Only `https://github.com/<owner>/<repo>` and `git@github.com:<owner>/<repo>` are allowed. Login comes from your local git and ssh settings. |

Notes:

- `version` is optional for PyPI items. Without it, the **latest** version is fetched. The version that was really fetched is saved in the metafile. Pin the version to get the same files every time. `ref` of a GitHub item defaults to `HEAD`, and the exact commit is saved as `sha`.
- A wheel is fetched with `pip download --no-deps`, so dependencies are **not** included. List each one you need as its own item.
- After the download, the item checks that the file is really the package that was asked for, and the version if one was asked for.
- The **name** of a wheel item should include its target (`numpy-py311-linux`), because the same package is a different item for another Python or platform.
- Package names, versions and refs are checked with strict patterns. A value can never be read as a pip or git option.
- `PackageItemFactory.from_mapping({...})` builds the right item class from a dict. `kind` decides which class.

### PackageStore

| Method | Does |
|---|---|
| `add(item, overwrite=False)` | Fetches an item into the store. The same item already there is returned and **not fetched again**. A different item under the same key raises `ValueError`, unless `overwrite=True`. |
| `has(key)` | Whether it was fetched. |
| `get(key)` | The description it was added with. `KeyError` if missing. |
| `metadata(key)` | The description plus what the fetch found (`resolved`) and `fetched_at`. |
| `resolve(key)` | The folder that holds the fetched files. No network. |
| `list(kind=None)` | The fetched items, optionally of one kind. A damaged item does not hide the others. |
| `remove(key)` | Deletes an item. `KeyError` if missing. |

**It is safe against failures.** A fetch is built in a temporary folder (`.tmp-...`) next to the target. Only when it is complete and its metafile is written, it is moved into place. When `overwrite=True` replaces an old item, the old one is parked and put back if the move fails. So a failed fetch never leaves a half-made folder behind, and an item exists in the store **only when its metafile exists**.

## util: small helpers

Small classes with static methods. They are used by the parts above.

| Class | Job |
|---|---|
| `IPath` | Expand `~`, resolve to an absolute path, check, list and create folders. |
| `IEnvfile` | Read a `.env` file into a dict. A missing file gives an empty dict. `${VAR}` is not expanded. |
| `IEnviron` | Thin wrapper around `os.environ`: `get`, `require`, `set`, `to_mapping`. |
| `IPip` | Check a package name or a version, and `pip download` it without dependencies. It uses the Python of the current environment, which is why `make env` also installs `pip` in the `.venv`. |
| `ITime` | Timezone-aware "now". |

## Errors

| Error | Meaning |
|---|---|
| `NodeError` | The base of the errors below. |
| `DuplicateError` | Two nodes or two stacks are the same. |
| `NotFoundError` | An unknown code, a stack name, a resource path, or an upstream module that was not declared. |
| `DependencyCycleError` | Modules need each other in a circle. |
| `ProfileError` | A settings file is missing, unreadable or invalid. It is **not** a `NodeError`; it is its own error, in `profile/`. |

The command line entry points of `engine` catch `NodeError` and print a short message without a stack trace. A `ProfileError` is not caught there, so it shows the full trace.

## Typical use

```python
from workspace import Workspace, StackContext

_workspace = Workspace.load()
_platform = _workspace.get_platform("dl")

_platform.account_codes  # ["dev", "uat", "prod"] (the codes in account.yml)
_platform.modules_graph.select("poc-pulumi-dashboard", upstream=True)  # the chain, in deploy order
_platform.stacknames  # every stack name of the platform

_context = StackContext.from_workspace("dl", "dev", "poc-pulumi-bucket")
_context.get_resources(["bucket", "poc-pulumi-bucket"])  # {"name": "..."}
_context.get_tags()  # platform + account + module tags
```

## Tests

- Unit tests are in the `tests/` folder next to each part (`test_*_unit.py`). They need no AWS login and no network.
- The end-to-end tests that load a whole fake app tree (platforms, accounts, modules) are in `engine/_test/test_workspace_e2e.py` and `test_package_e2e.py`.
- Run them with `make test` from the root. To run one folder: `make test T=workspace`.
