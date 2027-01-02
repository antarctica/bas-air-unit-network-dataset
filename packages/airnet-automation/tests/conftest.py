from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import PropertyMock

import pytest

from airnet_automation.api import WorkflowApiConfig, create_app

if TYPE_CHECKING:
    from pathlib import Path

    from flask.testing import FlaskClient
    from pytest_mock import MockerFixture

    from airnet_automation.api import WorkflowApi


@pytest.fixture
def fx_workflow_api(mocker: MockerFixture, tmp_path: Path) -> WorkflowApi:
    """AirNet workflow API."""
    lock_path = tmp_path / "run.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    mocker.patch.object(WorkflowApiConfig, "API_LOCK_PATH", new_callable=PropertyMock, return_value=lock_path)

    app = create_app()
    app.config.update({"TESTING": True})
    return app


@pytest.fixture()
def fx_workflow_api_client(fx_workflow_api: WorkflowApi) -> FlaskClient:
    """AirNet workflow API test client."""
    return fx_workflow_api.test_client()
