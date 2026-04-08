import pytest
import random
import sys
from unittest import mock
from click.testing import CliRunner
from fastapi.testclient import TestClient

import error_injector

# Fixtures

@pytest.fixture(autouse=True)
def reset_module_state():
    """
    Ensures the module state is reset before each test to prevent cross-test contamination.
    Restores the manager and state to initial uninitialized/empty configurations.
    """
    # Reset the manager's internal state to ensure get_state raises ValueError if not initialized
    error_injector._manager._state = None
    # Reset the global _state variable
    error_injector._state = error_injector.ErrorInjectorState()
    yield
    # Teardown
    error_injector._manager._state = None

@pytest.fixture
def initialized_client(reset_module_state):
    """
    Provides a TestClient for the app with the application state properly initialized.
    """
    error_injector.initialize_application()
    with TestClient(error_injector.app) as client:
        yield client

@pytest.fixture
def mock_random_true():
    """
    Mocks random.random to return True (conceptually > 0.0 to trigger error) 
    to ensure error paths can be tested.
    """
    with mock.patch('error_injector.random.random', return_value=0.0):
        yield

@pytest.fixture
def mock_random_false():
    """
    Mocks random.random to return a value greater than any probability 
    to ensure happy paths (no error) can be tested.
    """
    with mock.patch('error_injector.random.random', return_value=1.0):
        yield

@pytest.fixture
def mock_uvicorn_server():
    """
    Mocks the uvicorn server startup to prevent actual server binding during tests.
    """
    with mock.patch('error_injector.uvicorn.Server') as mock_server:
        mock_server_instance = mock.MagicMock()
        mock_server.return_value = mock_server_instance
        yield mock_server_instance

@pytest.fixture
def runner():
    """
    Provides a CliRunner for testing click commands.
    """
    return CliRunner()

# Tests for initialize_application

class TestInitializeApplication:
    def test_initialize_application_success(self):
        """
        Tests that initialize_application successfully creates state and configures the manager.
        """
        error_injector._manager._state = None
        result = error_injector.initialize_application()
        
        assert error_injector._manager._state is not None
        assert isinstance(error_injector._manager._state, error_injector.ErrorInjectorState)
        assert error_injector._manager._state.enabled is False

    def test_initialize_application_updates_state_variable(self):
        """
        Tests that initialize_application updates the module-level _state variable.
        """
        error_injector._manager._state = None
        error_injector.initialize_application()
        
        assert error_injector._state is not None
        assert error_injector._manager._state is error_injector._state

    def test_initialize_application_exception_handling(self):
        """
        Tests that initialize_application handles exceptions during state creation gracefully.
        Simulating an exception during initialization.
        """
        with mock.patch('error_injector.ErrorInjectorState', side_effect=Exception("Simulated Error")):
            try:
                error_injector.initialize_application()
                pytest.fail("Expected an exception to be raised.")
            except Exception as e:
                assert "Simulated Error" in str(e)

# Tests for get_data endpoint

class TestGetDataEndpoint:
    def test_get_data_happy_path(self, initialized_client, mock_random_false):
        """
        Tests successful data retrieval when error injection is disabled.
        """
        # Ensure injection is disabled
        error_injector._manager.set_state(error_injector.ErrorInjectorState(enabled=False))
        
        response = initialized_client.get("/data")
        
        assert response.status_code == 200
        assert response.json()["message"] == "Mock data retrieved successfully"

    def test_get_data_error_500_injected(self, initialized_client, mock_random_true):
        """
        Tests that a 500 error is returned when injection is enabled and specific type is 500.
        """
        error_injector._manager.set_state(
            error_injector.ErrorInjectorState(enabled=True, error_probability=1.0, error_type="500")
        )
        
        response = initialized_client.get("/data")
        
        assert response.status_code == 500
        assert "Internal Server Error" in response.json()["detail"]

    def test_get_data_error_400_injected(self, initialized_client, mock_random_true):
        """
        Tests that a 400 error is returned when injection is enabled and specific type is 400.
        """
        error_injector._manager.set_state(
            error_injector.ErrorInjectorState(enabled=True, error_probability=1.0, error_type="400")
        )
        
        response = initialized_client.get("/data")
        
        assert response.status_code == 400
        assert "Bad Request Error" in response.json()["detail"]

# Tests for health_check endpoint

class TestHealthCheckEndpoint:
    def test_health_check_status(self, initialized_client):
        """
        Tests that the health check returns a healthy status.
        """
        response = initialized_client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    def test_health_check_response_format(self, initialized_client):
        """
        Tests that the health check returns a dictionary as expected.
        """
        response = initialized_client.get("/health")
        assert isinstance(response.json(), dict)
        assert "status" in response.json()

    def test_health_check_no_injection(self, initialized_client, mock_random_true):
        """
        Tests that health check endpoint is unaffected by error injection settings.
        """
        error_injector._manager.set_state(
            error_injector.ErrorInjectorState(enabled=True, error_probability=1.0)
        )
        
        response = initialized_client.get("/health")
        
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

# Tests for CLI Command: init

class TestCliInit:
    def test_cli_init_success(self, runner, reset_module_state):
        """
        Tests successful execution of the init CLI command.
        """
        error_injector._manager._state = None
        result = runner.invoke(error_injector.cli, ["init"])
        
        assert result.exit_code == 0
        assert "Application state initialized successfully." in result.output

    def test_cli_init_error_handling(self, runner):
        """
        Tests error handling in the init CLI command.
        """
        with mock.patch('error_injector.initialize_application', side_effect=Exception("Init Failed")):
            result = runner.invoke(error_injector.cli, ["init"])
        
        assert result.exit_code == 1
        assert "Error during initialization" in result.output

    def test_cli_init_output_content(self, runner, reset_module_state):
        """
        Tests that the init CLI command output contains expected content.
        """
        error_injector._manager._state = None
        result = runner.invoke(error_injector.cli, ["init"])
        
        assert "Application state initialized successfully." in result.output
        assert "Error during initialization" not in result.output

# Tests for CLI Command: inject_errors

class TestCliInjectErrors:
    def test_cli_inject_update_enabled(self, runner):
        """
        Tests updating the state to enable error injection via CLI.
        """
        result = runner.invoke(error_injector.cli, ["inject-errors", "--enable", "--probability", "0.5"])
        
        assert result.exit_code == 0
        assert "Error injection updated: Enabled=True" in result.output

    def test_cli_inject_update_disabled(self, runner):
        """
        Tests updating the state to disable error injection via CLI.
        """
        result = runner.invoke(error_injector.cli, ["inject-errors", "--disable"])
        
        assert result.exit_code == 0
        assert "Error injection updated: Enabled=False" in result.output

    def test_cli_inject_update_types(self, runner):
        """
        Tests updating the error type via CLI.
        """
        result = runner.invoke(error_injector.cli, ["inject-errors", "--error-type", "500"])
        
        assert result.exit_code == 0
        assert "Type=500" in result.output

# Tests for CLI Command: start_server

class TestCliStartServer:
    def test_cli_start_config_creation(self, runner, mock_uvicorn_server):
        """
        Tests that start_server command creates the uvicorn config correctly.
        """
        error_injector._manager._state = None
        result = runner.invoke(error_injector.cli, ["start-server", "--host", "127.0.0.1", "--port", "8080"])
        
        # Server.run() is called automatically by the fixture mock logic usually, 
        # but we need to check the config instantiation.
        # The mock uvicorn.Server is returned, verify it was instantiated.
        assert mock_uvicorn_server.called
        assert "Starting mock server on 127.0.0.1:8080" in result.output

    def test_cli_start_keyboard_interrupt(self, runner, mock_uvicorn_server):
        """
        Tests handling of KeyboardInterrupt in start_server.
        """
        error_injector._manager._state = None
        # Mock the server.run() to raise KeyboardInterrupt
        mock_server_instance = mock_uvicorn_server
        mock_server_instance.run = mock.MagicMock(side_effect=KeyboardInterrupt)
        
        result = runner.invoke(error_injector.cli, ["start-server"])
        
        assert result.exit_code == 0
        assert "Server stopped by user." in result.output

    def test_cli_start_exception_handling(self, runner, mock_uvicorn_server):
        """
        Tests exception handling in start_server for server errors.
        """
        error_injector._manager._state = None
        # Mock the server instantiation or run to raise an exception
        mock_server_instance = mock_uvicorn_server
        mock_server_instance.run = mock.MagicMock(side_effect=Exception("Server Error"))
        
        result = runner.invoke(error_injector.cli, ["start-server"])
        
        assert result.exit_code == 1
        assert "Server encountered an error" in result.output
        assert "Server Error" in result.output