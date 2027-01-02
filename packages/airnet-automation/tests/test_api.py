from __future__ import annotations

from base64 import b64encode
from http import HTTPStatus
from typing import TYPE_CHECKING

from airnet_automation.api import WorkflowApi, WorkflowBusyError

if TYPE_CHECKING:
    from flask.testing import FlaskClient
    from pytest_mock import MockerFixture


class TestWorkflowAPI:
    """Tests for AirNet workflow API."""

    def test_error(self, fx_workflow_api_client: FlaskClient):
        """API responds with JSON to generic errors (wrong method)."""
        response = fx_workflow_api_client.post("/")
        assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED
        assert response.content_type == "application/problem+json"
        assert response.json["type"] == "tag:magicdev@bas.ac.uk,2026-12-31:unknown-error"

    def test_index(self, fx_workflow_api_client: FlaskClient):
        """Test index route."""
        response = fx_workflow_api_client.get("/v1/")
        assert response.status_code == HTTPStatus.OK

    def test_index_no_version(self, fx_workflow_api_client: FlaskClient):
        """Test index without a version redirects to the current index version."""
        response = fx_workflow_api_client.get("/")
        assert response.status_code == HTTPStatus.FOUND
        assert response.headers["Location"] == "/v1/"

    def test_health(self, mocker: MockerFixture, fx_workflow_api_client: FlaskClient):
        """Test workflow does not run without any credentials."""
        mocker.patch.object(WorkflowApi, "_run_workflow", return_value=None)

        response = fx_workflow_api_client.get("/v1/-/health")
        assert response.status_code == HTTPStatus.OK
        assert response.content_type == "application/health+json"
        assert response.json["status"] == "pass"

    def test_run(self, mocker: MockerFixture, fx_workflow_api: WorkflowApi, fx_workflow_api_client: FlaskClient):
        """Test workflow runs with valid credentials and no lock."""
        mocker.patch.object(WorkflowApi, "_run_workflow", return_value=None)
        credentials = f"{fx_workflow_api.app_config.API_AUTH_USERNAME}:{fx_workflow_api.app_config.API_AUTH_PASSWORD}"
        headers = {"Authorization": "Basic " + b64encode(credentials.encode()).decode("utf-8")}

        response = fx_workflow_api_client.post("/v1/workflow/run", headers=headers)
        assert response.status_code == HTTPStatus.OK
        assert response.json["type"].split(":")[-1] == "workflow-successful"

    def test_run_no_auth(self, mocker: MockerFixture, fx_workflow_api_client: FlaskClient):
        """Test workflow does not run without any credentials."""
        mocker.patch.object(WorkflowApi, "_run_workflow", return_value=None)

        response = fx_workflow_api_client.post("/v1/workflow/run")
        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert response.content_type == "application/problem+json"
        assert response.json["type"].split(":")[-1] == "unauthorised"

    def test_run_invalid_auth(
        self, mocker: MockerFixture, fx_workflow_api: WorkflowApi, fx_workflow_api_client: FlaskClient
    ):
        """Test workflow does not run without valid credentials."""
        mocker.patch.object(WorkflowApi, "_run_workflow", return_value=None)
        credentials = "invalid:invalid"
        headers = {"Authorization": "Basic " + b64encode(credentials.encode()).decode("utf-8")}

        response = fx_workflow_api_client.post("/v1/workflow/run", headers=headers)
        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert response.content_type == "application/problem+json"
        assert response.json["type"].split(":")[-1] == "unauthorised"

    def test_run_locked(self, mocker: MockerFixture, fx_workflow_api: WorkflowApi, fx_workflow_api_client: FlaskClient):
        """Test workflow does not run when already running and locked."""
        mocker.patch.object(WorkflowApi, "_run_workflow", side_effect=WorkflowBusyError)
        credentials = f"{fx_workflow_api.app_config.API_AUTH_USERNAME}:{fx_workflow_api.app_config.API_AUTH_PASSWORD}"
        headers = {"Authorization": "Basic " + b64encode(credentials.encode()).decode("utf-8")}

        response = fx_workflow_api_client.post("/v1/workflow/run", headers=headers)
        assert response.status_code == HTTPStatus.LOCKED
        assert response.content_type == "application/problem+json"
        assert response.json["type"].split(":")[-1] == "workflow-locked"

    def test_run_error(self, mocker: MockerFixture, fx_workflow_api: WorkflowApi, fx_workflow_api_client: FlaskClient):
        """Test workflow does not run with an unhandled exception."""
        mocker.patch.dict(fx_workflow_api.config, {"PROPAGATE_EXCEPTIONS": False})  # to use handler
        mocker.patch.object(WorkflowApi, "_run_workflow", side_effect=RuntimeError)
        credentials = f"{fx_workflow_api.app_config.API_AUTH_USERNAME}:{fx_workflow_api.app_config.API_AUTH_PASSWORD}"
        headers = {"Authorization": "Basic " + b64encode(credentials.encode()).decode("utf-8")}

        response = fx_workflow_api_client.post("/v1/workflow/run", headers=headers)
        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert response.content_type == "application/problem+json"
        assert response.json["type"].split(":")[-1] == "workflow-failed"

    def test_check_unlocked(self, fx_workflow_api_client: FlaskClient):
        """Test whether workflow is locked (and is not)."""
        response = fx_workflow_api_client.head("/v1/workflow/check")
        assert response.status_code == HTTPStatus.OK

    def test_check_locked(self, fx_workflow_api: WorkflowApi, fx_workflow_api_client: FlaskClient):
        """Test whether workflow is locked (and is)."""
        fx_workflow_api.app_config.API_LOCK_PATH.touch()

        response = fx_workflow_api_client.head("/v1/workflow/check")
        assert response.status_code == HTTPStatus.LOCKED
