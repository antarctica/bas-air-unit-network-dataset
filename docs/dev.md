# BAS Air Unit Network Utility (AirNet) - Development

## Local development environment

Requirements:

- [Git](https://git-scm.com)
- [UV](https://docs.astral.sh/uv)
- [Prek](https://prek.j178.dev)
- [libxml2](https://github.com/gnome/libxml2)
- [diff-pdf](https://vslavik.github.io/diff-pdf/) (for [Tests](#testing))

Setup:

1. install tools (`brew install git uv prek libxml2 diff-pdf`)
1. clone and setup project {1}
1. initialise [Prek](#prek) pre-commit hook (`prek install`)

> [!NOTE]
> Ensure the `xmllint` binary is available on your `$PATH`.

{1}

```shell
% git clone https://gitlab.data.bas.ac.uk/MAGIC/air-unit-network-dataset.git
% cd air-unit-network-dataset/
% uv sync --all-groups
```

## Project structure

This project consists of multiple packages using a UV
[Workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/).

The `airnet` package acts as the workspace root with additional packages defined in `packages/`.

> [!NOTE]
> Packages are distributed separately within the same GitLab Python package registry corresponding to this project.
>
> All packages are versioned and released together.

## Development tasks

[Taskipy](https://github.com/taskipy/taskipy?tab=readme-ov-file#general) is used to define development tasks, such as
running tests. These tasks are akin to NPM scripts or similar concepts.

Tasks are defined in a `pyproject.toml` file under the `[tool.taskipy.tasks]` section. Tasks are
[Package](#project-structure) specific but may be configured to act workspace wide (e.g. the _release_ task).

Run `task --list` (or `uv run task --list`) from a directory containing a `pyproject.toml` file for available tasks.

Run `task [task]` (`uv run task [task]`) to run a specific task.

<!-- pyml disable md028 -->
> [!NOTE]
> By convention, tasks that run at a [Workspace](#project-structure) level are defined in the root project.

> [!TIP]
> If offline, use `uv run --offline task ...` to avoid lookup errors trying to the unconstrained build system
> requirements in `pyproject.toml`, which is a [Known Issue](https://github.com/astral-sh/uv/issues/5190) within UV.
<!-- pyml enable md028 -->

## Contributing

All changes except minor tweaks (typos, comments, etc.) MUST:

- be included in the [Change Log](/CHANGELOG.md)
- comply with the [Linting](#linting) and [Testing](#testing) requirements as enforced in [CI](#continuous-integration)

To create a prerelease package, run `uv run task release major|minor|patch --pre(release)` from the root package.

For example, to create a prerelease of the next minor version after _0.7.4_ use `release minor --prerelease` to set
_0.8.0.dev1_. Run `release minor --pre` again for _0.8.0.dev2_, etc. Run `release minor` for _0.8.0_.

> [!NOTE]
> Prereleases should be tagged with their exact version prefixed with `v` (for example, `v0.8.0.dev3`), which will
> trigger package publishing but not a GitLab release (as no change log will exist).

## Python version

The minimum Python version is 3.12 for compatibility with BAS IT servers.

## Dependencies

### Vulnerability scanning

The [`uv audit`](https://docs.astral.sh/uv/reference/cli/#uv-audit) command checks for known vulnerabilities in
dependencies across all workspace packages using a range of sources, including GitHub and the
[Python Packaging Advisory Database](https://github.com/pypa/advisory-database).

> [!WARNING]
> As with all security tools, `uv audit` is a tool for detecting well-known vulnerabilities, not a guarantee of
> secure dependencies. While `uv audit` is experimental, it's data source is not.

Checks are run automatically in [Continuous Integration](#continuous-integration) when code changes via a commit and
periodically via a scheduled pipeline. Failed checks raise a warning (rather than error) if vulnerabilities are found
to allow fixing in a standalone MR.

> [!TIP]
> To check locally run the `audit` [Development Task](#development-tasks).

## Linting

### Ty

[Ty](https://docs.astral.sh/ty/) is used for static type checking in main application Python files (not tests, etc.).

> [!NOTE]
> Non-root [Packages](#project-structure) MUST configure the virtual environment to use in a `pyproject.toml` file {1}.

Type checks are run automatically in [Continuous Integration](#continuous-integration) and via [Prek](#prek).

> [!TIP]
> To check types manually run the `types` [Development Task](#development-tasks) for a workspace package.

{1}

```toml
[tool.ty.environment]
python = "../../.venv"
```

### Ruff

[Ruff](https://docs.astral.sh/ruff/) is used to lint and format Python files.

Specific checks and settings are configured in the root package [`pyproject.toml`](/pyproject.toml).

> [!NOTE]
> Non-root [Packages](#project-structure) SHOULD extend the ruff config for consistency {1}. Package specific per file
> ignores and other local options CAN be added where relevant.

Linting checks are run automatically in [Continuous Integration](#continuous-integration) and via [Prek](#prek).

> [!TIP]
> To check linting manually run the `lint`, or for formatting `format`, [Development Task](#development-tasks) for a
> workspace package.

{1}

```toml
[tool.ruff]
src = ["src"]
extend = "../../pyproject.toml"
```

### Markdown

[PyMarkdown](https://pymarkdown.readthedocs.io/en/latest/) is used to lint Markdown files.

Specific checks and settings are configured in the root package [`pyproject.toml`](/pyproject.toml).

Linting checks are run automatically in [Continuous Integration](#continuous-integration) and via [Prek](#prek).

> [!TIP]
> To check linting manually run the `markdown` [Development Task](#development-tasks) from the root package.

### Editorconfig

For consistency, it's strongly recommended to configure your IDE or other editor to use the
[EditorConfig](https://editorconfig.org/) settings defined in `.editorconfig`.

### Prek

A [Prek](https://prek.j178.dev) git pre-commit hook is configured in `prek.toml`.

> [!NOTE]
> Prek is [Workspace](#project-structure) agnostic.

To update configured hooks:

```shell
% prek update --cooldown-days 7
```

> [!TIP]
> To run Prek checks against all files manually, run the `prek` [Development Task](#development-tasks) from the root
> package.

## Testing

Basic tests for the [Core library](#core-library-tests) (root package), and the [Automation API](#automation-api-tests),
are used to check guard against regressions in outputs and behaviour.

They are run automatically in [Continuous Integration](#continuous-integration).

### Core library tests

Basic end-to-end tests check a [Test Network](#test-network) can be generated.

> [!NOTE]
> These tests are comprised of a set of Python scripts and do not use a test framework such as `pytest`.

To run core tests manually, run these [Development Task](#development-tasks) from the root package:

- `test-outputs` to generate outputs from the [Test Network](#test-network)
- `test-compare` to compare outputs against reference outputs (in `tests/resources/test-network/reference-outputs/`)

> [!TIP]
> These tasks will display a command that needs to be run manually due to issues with subprocess used by `taskipy` and
> dependencies needed for generating PDF outputs.

PDF reports are checked using [`diff-pdf`](https://github.com/vslavik/diff-pdf) rather than by checksum as they are
complex documents including dynamic timestamps and font subsets.

<!-- pyml disable md028 -->
> [!TIP]
> If PDF outputs are reported as different, run a visual comparison:
>
> ```text
> diff-pdf --output-diff=visual.pdf ref.pdf other.pdf
> ```

> [!NOTE]
> [CI](#continuous-integration) uses `_ci.pdf` reference files to account for differences in font handling between
> platforms.
<!-- pyml enable md028 -->

#### Test network

A network consisting of 12 waypoints and 3 routes is used to test the core library (root package):

1. test various edge cases
2. provide consistency for repeatable testing
3. prevent needing to use real data that might be sensitive

> [!CAUTION]
> This test network is entirely fictitious. It MUST NOT be used for any real navigation.

The canonical test network is stored in `tests/resources/test-network/test-network.json`, versioned using the
`meta.version` property. This dataset does not follow any particular standard or output format as it's intended to
format agnostic.

A GeoJSON version of the test network is available as an input for tests.

Run the `test-inputs` [Development Task](#development-tasks) to regenerate this GeoJSON input from the source JSON.

Run the `test-compare` [Development Task](#development-tasks) to compare outputs against reference outputs.

#### Comparing PDF outputs

PDF outputs are complex documents containing internal identifiers and font subsets making them very brittle to compare
using exact checksums. To account for this:

- `diff-pdf` is used to check for meaningful differences between PDFs
- platform specific reference files are maintained (as fonts are handled differently between platforms)

> [!TIP]
> To check for differences between PDFs use `diff-pdf --output-diff=visual.pdf ref.pdf other.pdf`

Where the reference PDF is updated:

- capture the 'compare' artefacts from the failed job CI
- extract the PDF and save it as an update reference file if correct

### Automation API tests

A set of basic API response [pytest](https://docs.pytest.org) tests are defined in `packages.airnet-automation.tests`.

<!-- pyml disable md028 -->
> [!WARNING]
> These tests are not comprehensive, ignoring default Flask behaviour and using mocking to avoid calling the underlying
> [Automation Workflow](workflow.md). They are intended to catch simple regressions such as endpoint URLs changing and
> simulating errors.

> [!TIP]
> To run API tests manually, run the `test` [Development Task](#development-tasks) from the automation package.
>
> This task will display a command that needs to be run manually due to issues with subprocess used by `taskipy` and
> dependencies needed for generating PDF outputs.
<!-- pyml enable md028 -->

### Continuous Integration

All commits will trigger a Continuous Integration process using GitLab's CI/CD platform, configured in `.gitlab-ci.yml`.
