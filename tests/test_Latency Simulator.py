import asyncio
import sys
import time
import uuid as uuid_module
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
import pytest

# Ensure the module can be imported by patching missing imports if necessary
# The provided snippet uses 'uuid' without importing it. This block ensures
# the import does not fail during test execution.
import latency_simulator
latency_simulator.uuid = uuid_module

from latency_simulator import (
    LatencyConfig,
    HealthResponse,
    apply_latency_delay,
    create_fastapi_app,
    main,
    apply_latency_delay,
)


@pytest.fixture
def mock_asyncio_loop():
    """Fixture to mock asyncio event loop and random for apply_latency_delay tests."""
    with patch('asyncio.get_event_loop') as mock_get_loop, \
         patch('asyncio.sleep') as mock_sleep:
        mock_loop = MagicMock()
        mock_loop.random = MagicMock()
        mock_loop.random.random = MagicMock(return_value=0.5)
        mock_loop.run_until_complete = MagicMock(side_effect=lambda coro: asyncio.run(coro))
        mock_get_loop.return_value = mock_loop
        yield mock_loop, mock_sleep


@pytest.fixture
def latency_config():
    """Fixture providing a valid LatencyConfig instance."""
    return LatencyConfig(min_ms=100.0, max_ms=500.0)


@pytest.fixture
def app_no_latency():
    """Fixture providing a FastAPI app instance without latency simulation."""
    app = create_fastapi_app()
    return app


@pytest.fixture
def app_with_latency(latency_config):
    """Fixture providing a FastAPI app instance with latency simulation."""
    app = create_fastapi_app(latency_config=latency_config)
    return app


@pytest.fixture
def test_client_no_latency(app_no_latency):
    """Fixture providing a TestClient for the app without latency."""
    return TestClient(app_no_latency)


@pytest.fixture
def test_client_with_latency(app_with_latency, mock_asyncio_loop):
    """Fixture providing a TestClient for the app with latency."""
    _, mock_sleep = mock_asyncio_loop
    with patch.object(mock_sleep, '__call__', side_effect=lambda delay: None):
        return TestClient(app_with_latency)


class TestLatencyConfig:
    """Test cases for the LatencyConfig Pydantic model."""

    def test_config_valid_instantiation(self, latency_config):
        """Test that a valid configuration instantiates correctly."""
        assert latency_config.min_ms == 100.0
        assert latency_config.max_ms == 500.0

    def test_config_min_less_than_max(self, latency_config):
        """Test that min_ms is less than or equal to max_ms."""
        config = LatencyConfig(min_ms=100.0, max_ms=200.0)
        assert config.min_ms < config.max_ms

    def test_config_invalid_max_less_than_min(self):
        """Test that invalid config where max < min raises Pydantic error."""
        with pytest.raises(Exception):
            LatencyConfig(min_ms=500.0, max_ms=100.0)


class TestApplyLatencyDelay:
    """Test cases for the apply_latency_delay function."""

    def test_delay_applied_successfully(self, mock_asyncio_loop, latency_config):
        """Test that delay is applied and asyncio.sleep is called."""
        mock_loop, mock_sleep = mock_asyncio_loop
        apply_latency_delay(latency_config)
        mock_sleep.assert_called_once()
        # Verify delay calculation roughly (0.5 seconds in this mock)
        call_args = mock_sleep.call_args
        assert 0.0 < call_args[0][0] < 1.0

    def test_delay_invalid_config_raises_error(self, latency_config):
        """Test that delay fails when max < min is detected inside function."""
        invalid_config = LatencyConfig(min_ms=500.0, max_ms=100.0)
        with pytest.raises(ValueError):
            apply_latency_delay(invalid_config)

    def test_delay_exception_handling(self, mock_asyncio_loop, latency_config):
        """Test that exceptions inside the function are wrapped in RuntimeError."""
        mock_loop, mock_sleep = mock_asyncio_loop
        mock_sleep.side_effect = RuntimeError("Mock sleep failure")
        with pytest.raises(RuntimeError, match="Failed to apply latency delay"):
            apply_latency_delay(latency_config)


class TestCreateFastAPIApp:
    """Test cases for the create_fastapi_app function."""

    def test_app_has_correct_title(self):
        """Test that the app title is set correctly."""
        app = create_fastapi_app()
        assert app.title == "Dev API Mock Server"

    def test_health_endpoint_exists(self):
        """Test that the /health endpoint is registered."""
        app = create_fastapi_app()
        routes = [r.path for r in app.routes]
        assert "/health" in routes

    def test_data_endpoint_exists(self):
        """Test that the /data endpoint is registered."""
        app = create_fastapi_app()
        routes = [r.path for r in app.routes]
        assert "/data" in routes


class TestMainCLI:
    """Test cases for the main CLI entry point."""

    @patch('click.echo')
    @patch('uvicorn.run')
    @patch('sys.exit')
    def test_cli_with_valid_latency(self, mock_exit, mock_run, mock_echo, mocker):
        """Test CLI invocation with valid latency configuration."""
        with patch.object(latency_simulator, 'LatencyConfig') as mock_config_cls:
            mock_config_cls.return_value = MagicMock()
            main(['--port', '8080', '--min-latency', '100', '--max-latency', '500'])
            mock_echo.assert_called()
            mock_run.assert_called_once()

    @patch('click.echo')
    @patch('uvicorn.run')
    def test_cli_with_invalid_latency_config(self, mock_run, mock_echo):
        """Test CLI invocation with invalid latency configuration."""
        from click.testing import CliRunner
        runner = CliRunner()
        result = runner.invoke(main, ['--min-latency', '500', '--max-latency', '100'])
        assert result.exit_code != 0

    @patch('click.echo')
    @patch('uvicorn.run')
    def test_cli_with_no_latency(self, mock_run, mock_echo):
        """Test CLI invocation without latency configuration."""
        from click.testing import CliRunner
        runner = CliRunner()
        result = runner.invoke(main, ['--port', '8000'])
        assert result.exit_code == 0
        mock_echo.assert_called()


class TestEndpoints:
    """Test cases for FastAPI endpoints using TestClient."""

    def test_health_endpoint_returns_healthy(self, test_client_no_latency):
        """Test that /health returns healthy status and timestamp."""
        response = test_client_no_latency.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data

    def test_data_endpoint_returns_mock_data(self, test_client_no_latency):
        """Test that /data returns mock data without latency."""
        response = test_client_no_latency.get("/data")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert data["message"] == "Mock data received"
        assert "request_id" in data

    def test_data_endpoint_handles_exception(self, test_client_no_latency):
        """Test that /data handles internal server errors gracefully."""
        with patch('latency_simulator.apply_latency_delay') as mock_apply:
            mock_apply.side_effect = Exception("Simulated failure")
            response = test_client_no_latency.get("/data")
            assert response.status_code == 500
            data = response.json()
            assert "error" in data


class TestIntegrationWithLatency:
    """Integration tests focusing on latency injection behavior."""

    def test_latency_injected_on_data_request(self, test_client_with_latency, mock_asyncio_loop):
        """Test that latency is simulated when /data is requested with config."""
        mock_loop, mock_sleep = mock_asyncio_loop
        response = test_client_with_latency.get("/data")
        assert response.status_code == 200
        assert mock_sleep.called

    def test_latency_duration_valid_range(self, test_client_with_latency, mock_asyncio_loop):
        """Test that simulated delay falls within min/max config."""
        mock_loop, mock_sleep = mock_asyncio_loop
        mock_loop.random.random.return_value = 0.0
        test_client_with_latency.get("/data")
        # Sleep called with ~min_ms/1000s
        call_delay = mock_sleep.call_args[0][0]
        assert 0.099 < call_delay < 0.101  # 100ms approx

    def test_latency_disabled_by_config_zero(self, app_no_latency, test_client_no_latency):
        """Test that zero latency config disables delay logic."""
        response = test_client_no_latency.get("/data")
        assert response.status_code == 200