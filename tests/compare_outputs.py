import json
import logging
import os
import subprocess
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from create_outputs import init_logging, run


def _sha256sum(path: Path) -> str:
    """Calculate checksum for file."""
    file_hash = sha256()
    with path.open("rb") as file:
        while True:
            chunk = file.read(file_hash.block_size)
            if not chunk:
                break
            file_hash.update(chunk)
    return file_hash.hexdigest()


def _make_paths(base_path: Path, date_: date) -> list[Path]:
    """
    Create list of expected file paths for instance of test network.

    As the contents of the test network is known and controlled.

    A fixed date is required as some output file names include the current date.
    """
    date_str = date_.isoformat().replace("-", "_")

    return [
        base_path.joinpath(f"./CSV/00_WAYPOINTS_DDM_{date_str}.csv"),
        base_path.joinpath(f"./CSV/00_WAYPOINTS_DD_{date_str}.csv"),
        base_path.joinpath(f"./FPL/00_WAYPOINTS_{date_str}.fpl"),
        base_path.joinpath("./FPL/01_BRAVO_TO_ALPHA.fpl"),
        base_path.joinpath("./FPL/02_BRAVO_TO_BRAVO.fpl"),
        base_path.joinpath("./FPL/03_BRAVO_TO_LIMA.fpl"),
        base_path.joinpath(f"./GPX/00_NETWORK_{date_str}.gpx"),
        base_path.joinpath(f"./PDF/00_WAYPOINTS_{date_str}.pdf"),
    ]


def _check_for_unexpected_paths(expected_paths: list[Path], search_path: Path) -> None:
    """
    Check whether a directory contains files other than a list of expected values.

    Ignore .DS_Store and names ending in `_ci`, including before the extension.

    Raise RuntimeError for any other unexpected path.
    """
    ignored_files = [".DS_Store"]

    for path in search_path.glob("**/*.*"):
        if path.name in ignored_files or path.name.endswith("_ci") or path.stem.endswith("_ci"):
            continue
        if path not in expected_paths:
            print(expected_paths)
            msg = f"Unexpected path {path.resolve()!r} found - aborting."
            raise RuntimeError(msg)


def _compare_outputs_with_reference(reference_paths: list[Path], comparison_paths: list[Path]) -> None:
    """
    Check the contents of a list of reference and candidate files are the same.

    File paths in reference and candidate lists must be in the same order. PDFs are compared visually, using a
    `_ci.pdf` reference in CI. Other files are compared by checksum. Differences raise a RuntimeError.
    """
    is_ci = "CI" in os.environ

    for ref, other in zip(reference_paths, comparison_paths, strict=True):
        if is_ci and ref.suffix == ".pdf":
            ref = ref.with_stem(f"{ref.stem}_ci")  # noqa: PLW2901

        print(f"Comparing '{ref.name}' with '{other.name}'")
        if ref.suffix == ".pdf":
            try:
                subprocess.run(["diff-pdf", str(ref), str(other)], check=True)  # noqa: S603
            except FileNotFoundError as exc:
                msg = "PDF comparison requires `diff-pdf` on $PATH."
                raise RuntimeError(msg) from exc
            except subprocess.CalledProcessError as exc:
                msg = f"diff-pdf comparison failed for {ref.name!r} (exit status {exc.returncode})."
                raise RuntimeError(msg) from exc
            continue

        ref_sha256 = _sha256sum(path=ref)
        other_sha256 = _sha256sum(path=other)

        print(f"Comparing '{ref_sha256}' with '{other_sha256}'")
        if ref_sha256 != other_sha256:
            msg = f"File {ref.name!r} with SHA256 [{ref_sha256}] != to {other.name!r} [{other_sha256}]."
            raise RuntimeError(msg)

    print("✅ All outputs match reference versions.")


def _generate_network(logger: logging.Logger, input_path: Path, output_path: Path, reference_date: date) -> None:
    """
    Generate outputs to compare against known references.

    A fixed date is used to ensure comparison between date based file names and where outputs contain references to
    the last update date.
    """
    run(logger=logger, input_path=input_path, output_path=output_path, updated_date=reference_date)


def _run(
    logger: logging.Logger, reference_path: Path, reference_date: date, input_path: Path, output_path: Path
) -> None:
    reference_paths = _make_paths(base_path=reference_path.resolve(), date_=reference_date)
    outputs_paths = _make_paths(base_path=output_path.resolve(), date_=reference_date)

    _generate_network(logger=logger, input_path=input_path, output_path=output_path, reference_date=reference_date)

    _check_for_unexpected_paths(expected_paths=reference_paths, search_path=reference_path.resolve())
    _check_for_unexpected_paths(expected_paths=outputs_paths, search_path=output_path.resolve())

    _compare_outputs_with_reference(reference_paths=reference_paths, comparison_paths=outputs_paths)


def _get_ref_date(path: Path) -> date:
    """Get reference date for test network."""
    with path.open() as f:
        data = json.load(f)
        return date.fromisoformat(data["meta"]["version"])


def main() -> None:
    """
    Entrypoint.

    Generates temporary set of outputs with the same updated date as known references to allow for comparisons.
    """
    logger = init_logging(logging.INFO)
    base_path = Path(__file__).parent
    input_path = base_path / "resources" / "test-network" / "test-network.geojson"
    test_network = base_path / "resources/test-network"
    reference_path = test_network / "reference-outputs"
    print(f"{reference_path.resolve() =}")
    print(f"{input_path.resolve() =}")

    reference_date = _get_ref_date(path=test_network / "test-network.json")
    print(f"{reference_date.isoformat() =}")

    with TemporaryDirectory() as tmp_dir:
        output_path = Path(tmp_dir)

        # If in CI, used a fixed output path to allow capturing of artefacts for failed jobs
        if "CI" in os.environ:
            output_path = Path("./tests/compare")

        print(f"{output_path.resolve() =}")

        _run(
            logger=logger,
            reference_path=reference_path,
            reference_date=reference_date,
            input_path=input_path,
            output_path=output_path,
        )


if __name__ == "__main__":
    main()
