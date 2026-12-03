# BAS Air Unit Network Dataset - Development

## Local development environment

Requirements:

- [Git](https://git-scm.com)
- [UV](https://docs.astral.sh/uv)
- [Prek](https://prek.j178.dev)

Setup:

1. install tools (`brew install git uv prek libxml2`)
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

## Development tasks

[Taskipy](https://github.com/taskipy/taskipy?tab=readme-ov-file#general) is used to define development tasks, such as
running tests. These tasks are akin to NPM scripts or similar concepts.

Run `task --list` (or `uv run task --list`) for available commands.

Run `task [task]` (`uv run task [task]`) to run a specific task.

> [!TIP]
> If offline, use `uv run --offline task ...` to avoid lookup errors trying to the unconstrained build system
> requirements in `pyproject.toml`, which is a [Known Issue](https://github.com/astral-sh/uv/issues/5190) within UV.

## Contributing

All changes except minor tweaks (typos, comments, etc.) MUST:

- be included in the [Change Log](/CHANGELOG.md)
- comply with the [Linting](#linting) and [Testing](#testing) requirements as enforced in [CI](#continuous-integration)

## Python version

The minimum Python version is 3.12 for compatibility with BAS IT servers.

## Dependencies

### Vulnerability scanning

The [`uv audit`](https://docs.astral.sh/uv/reference/cli/#uv-audit) command checks for known vulnerabilities in
packages using a range of sources, including GitHub and the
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
Default options are used. Type checks are run automatically in [Continuous Integration](#continuous-integration) and
via [Prek](#prek).

> [!TIP]
> To check types manually run the `types` [Development Task](#development-tasks).

### Ruff

[Ruff](https://docs.astral.sh/ruff/) is used to lint and format Python files. Specific checks and config options are
set in [`pyproject.toml`](/pyproject.toml). Linting checks are run automatically in
[Continuous Integration](#continuous-integration) and via [Prek](#prek).

> [!TIP]
> To check linting manually run the `lint` [Development Task](#development-tasks), for formatting run the `format` task.

### Markdown

[PyMarkdown](https://pymarkdown.readthedocs.io/en/latest/) is used to lint Markdown files. Specific checks and config
options are set in [`pyproject.toml`](/pyproject.toml). Linting checks are run automatically in
[Continuous Integration](#continuous-integration) and via [Prek](#prek).

> [!TIP]
> To check linting manually run the `markdown` [Development Task](#development-tasks).

### Editorconfig

For consistency, it's strongly recommended to configure your IDE or other editor to use the
[EditorConfig](https://editorconfig.org/) settings defined in `.editorconfig`.

### Prek

A [Prek](https://prek.j178.dev) git pre-commit hook is configured in `prek.toml`.

To update configured hooks:

```shell
% prek update --cooldown-days 7
```

> [!TIP]
> To run Prek checks against all files manually, run the `prek` [Development Task](#development-tasks).

## Testing

Basic end-to-end tests are performed automatically in [Continuous Integration](#continuous-integration) to check a
[Test Network](#test-network) can be generated:

```text
% task test-outputs
```

> [!TIP]
> This command will display a command that needs to be run manually due to issues with subprocess used by `taskipy`
> and dependencies needed for generating PDF outputs.

Outputs can be verified against known good references held in `tests/resources/test-network/reference-outputs/`:

```text
% task test-compare
```

> [!NOTE]
> PDF reports are not checked by checksum as they include dynamic timestamps. Compare outputs manually.

### Test network

A network consisting of 12 waypoints and 3 routes is used to:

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

<!-- pyml disable md028 -->
> [!NOTE]
> Ensure `SOURCE_DATE_EPOCH=0` is set as a environment variable when running the `test-compare` task to accurately
> compare PDF outputs.

> [!NOTE]
> PDF files contain fonts that are sensitive to each platform. To account for this a separate reference file is
> compared against captured from a previous (and initially failing) CI run.
<!-- pyml disable md028 -->

If the reference PDF file changes:

- update the call to the `run()` method in `tests/create_outputs.py` script to temporarily set a fixed update date
- trigger CI which will initially fail (as its comparing against the old reference file)
- capture the artefacts from the failed job
- extract the PDF and save as an update reference file if correct
- reverse the changes to the `tests/create_outputs.py` script

### Continuous Integration

All commits will trigger a Continuous Integration process using GitLab's CI/CD platform, configured in `.gitlab-ci.yml`.
