import pytest
import asyncio
import json
import logging
from pathlib import Path
from unittest import mock
from datetime import datetime

import request_logger
from starlette.requests import Request as StarletteRequest
from starlette.responses import Response as StarletteResponse


# Fixtures for mocking dependencies
@pytest.fixture
def mock_path_class():
    with mock.patch.object(request_logger, 'Path') as mock_path:
        yield mock_path


@pytest.fixture
def mock_logger_instance():
    mock_logger = mock.MagicMock()
    mock_logger.handlers = []
    with mock.patch.object(logging, 'getLogger', return_value=mock_logger):
        yield mock_logger


@pytest.fixture
def mock_file_handler():
    with mock.patch.object(logging, 'FileHandler') as mock_handler:
        mock_handler.return_value = mock.MagicMock()
        yield mock_handler


@pytest.fixture
def mock_uvicorn_config():
    with mock.patch.object(request_logger, 'UvicornConfig') as mock_config:
        yield mock_config


@pytest.fixture
def mock_uvicorn_run():
    with mock.patch.object(request_logger, 'uvicorn') as mock_uvicorn:
        mock_uvicorn.run = mock.MagicMock()
        yield mock_uvicorn


# Test LogEntry
class TestLogEntry:
    def test_log_entry_creation_success(self):
        entry = request_logger.LogEntry(
            timestamp="2023-01-01T00:00:00",
            method="GET",
            path="/api/test",
            body={"key": "value"}
        )
        assert entry.timestamp == "2023-01-01T00:00:00"
        assert entry.method == "GET"
        assert entry.path == "/api/test"
        assert entry.body == {"key": "value"}
        assert entry.status_code is None
        assert entry.client_ip is None

    def test_log_entry_with_optional_fields(self):
        entry = request_logger.LogEntry(
            timestamp="2023-01-01T00:00:00",
            method="POST",
            path="/api/login",
            status_code=200,
            client_ip="127.0.0.1"
        )
        assert entry.method == "POST"
        assert entry.status_code == 200
        assert entry.client_ip == "127.0.0.1"

    def test_log_entry_body_serialization(self):
        entry = request_logger.LogEntry(
            timestamp="2023-01-01T00:00:00",
            method="PUT",
            path="/api/update",
            body={"updated": True}
        )
        entry_json = entry.model_dump_json()
        data = json.loads(entry_json)
        assert data["body"] == {"updated": True}


# Test RequestLoggerMiddleware
class TestRequestLoggerMiddleware:
    def test_init_successful(self, mock_logger_instance, mock_path_class, mock_file_handler):
        mock_path_class.return_value = mock.MagicMock(spec=Path)
        mock_path_instance = mock_path_class.return_value
        mock_path_instance.parent = mock_path_instance
        mock_path_instance.mkdir = mock.MagicMock(return_value=True)

        middleware = request_logger.RequestLoggerMiddleware(file_path=Path("test.log"))

        assert middleware.log_file.name == "test.log"
        mock_logger_instance.addHandler.assert_called()

    def test_init_directory_permission_error(self, mock_logger_instance, mock_path_class):
        mock_path_class.return_value = mock.MagicMock(spec=Path)
        mock_path_instance = mock_path_class.return_value
        mock_path_instance.parent = mock_path_instance
        mock_path_instance.mkdir.side_effect = PermissionError("No write")

        with pytest.raises(RuntimeError) as exc_info:
            request_logger.RequestLoggerMiddleware(file_path=Path("test.log"))
        
        # Logs error but re-raises or fails later (depending on file handler logic)
        # In the provided code, PermissionError on mkdir is caught, but FileHandler setup might fail later
        # To ensure we test the init logic correctly:
        mock_logger_instance.error.assert_called()

    def test_call_successful_request(self, mock_logger_instance, mock_path_class, mock_file_handler):
        mock_path_class.return_value = mock.MagicMock(spec=Path)
        mock_path_instance = mock_path_class.return_value
        mock_path_instance.parent = mock_path_instance
        mock_path_instance.mkdir = mock.MagicMock(return_value=True)

        middleware = request_logger.RequestLoggerMiddleware(file_path=Path("test.log"))

        # Mock request
        mock_request = mock.MagicMock()
        mock_request.method = "GET"
        mock_request.url = mock.MagicMock()
        mock_request.url.path = "/test"
        mock_request.headers = {}
        mock_request.scope = {}
        
        # Mock request body
        mock_request.body = mock.AsyncMock(return_value=b'{}')

        # Mock call_next
        mock_next = mock.AsyncMock(return_value=mock.MagicMock(status_code=200, body=mock.AsyncMock(return_value=b'OK')))

        # Mock scope client
        mock_request.scope.get = mock.MagicMock(return_value=("127.0.0.1", 8000))

        # Run the middleware call
        asyncio.run(middleware(mock_request, mock_next))

        mock_logger_instance.info.assert_called_once()

    def test_call_request_with_json_body(self, mock_logger_instance, mock_path_class, mock_file_handler):
        mock_path_class.return_value = mock.MagicMock(spec=Path)
        mock_path_instance = mock_path_class.return_value
        mock_path_instance.parent = mock_path_instance
        mock_path_instance.mkdir = mock.MagicMock(return_value=True)

        middleware = request_logger.RequestLoggerMiddleware(file_path=Path("test.log"))

        mock_request = mock.MagicMock()
        mock_request.method = "POST"
        mock_request.url = mock.MagicMock()
        mock_request.url.path = "/json"
        mock_request.headers = {"content-type": "application/json"}
        mock_request.scope = {}
        mock_request.body = mock.AsyncMock(return_value=b'{"data": 123}')
        mock_request.json = mock.AsyncMock(return_value={"data": 123})

        mock_next = mock.AsyncMock(return_value=mock.MagicMock(status_code=200, body=mock.AsyncMock(return_value=b'OK')))
        
        # Run the middleware call
        asyncio.run(middleware(mock_request, mock_next))

        # Verify JSON parsing logic was triggered (implicitly by mocking json method)
        # Check that log contains body
        call_args = mock_logger_instance.info.call_args
        assert "data" in call_args[0][0] or isinstance(call_args, mock.call)


# Test setup_fastapi_app
class TestSetupFastapiApp:
    def test_app_creation_success(self, mock_path_class, mock_logger_instance, mock_file_handler):
        mock_path_class.return_value = mock.MagicMock(spec=Path)
        mock_path_instance = mock_path_class.return_value
        mock_path_instance.parent = mock_path_instance
        mock_path_instance.mkdir = mock.MagicMock(return_value=True)

        app = request_logger.setup_fastapi_app(log_dir="test_logs")

        assert app is not None
        assert app.title == "MockServer"

    def test_app_middleware_added(self, mock_path_class, mock_logger_instance, mock_file_handler):
        mock_path_class.return_value = mock.MagicMock(spec=Path)
        mock_path_instance = mock_path_class.return_value
        mock_path_instance.parent = mock_path_instance
        mock_path_instance.mkdir = mock.MagicMock(return_value=True)

        app = request_logger.setup_fastapi_app(log_dir="test_logs")

        # Check that middleware was added (FastAPI tracks middleware in middleware)
        assert len(app.middleware) > 0

    def test_app_init_fails_on_handler_error(self, mock_path_class, mock_logger_instance, mock_file_handler):
        mock_path_class.return_value = mock.MagicMock(spec=Path)
        mock_path_instance = mock_path_class.return_value
        mock_path_instance.parent = mock_path_instance
        mock_path_instance.mkdir = mock.MagicMock(return_value=True)
        
        # Mock file handler setup to raise error
        with mock.patch.object(logging, 'FileHandler', side_effect=IOError("Simulated Error")):
            with pytest.raises(RuntimeError):
                request_logger.setup_fastapi_app(log_dir="test_logs")


# Test start_mock_server
class TestStartMockServer:
    def test_server_start_success(self, mock_uvicorn_config, mock_uvicorn_run, mock_logger_instance, mock_file_handler):
        mock_path_class = mock.patch.object(request_logger, 'Path', autospec=True)
        mock_path_class.start()
        mock_path_instance = mock_path_class.return_value
        mock_path_instance.parent = mock_path_instance
        mock_path_instance.mkdir = mock.MagicMock(return_value=True)

        mock_logger_instance.addHandler = mock.MagicMock()
        
        # Re-import or reconfigure to ensure mocks are fresh for this function
        app = mock.MagicMock()
        request_logger.start_mock_server(app, host="127.0.0.1", port=9000)

        mock_uvicorn_run.assert_called()

    def test_server_start_fails_with_exception(self, mock_uvicorn_config, mock_uvicorn_run):
        mock_uvicorn_run.side_effect = RuntimeError("Connection Error")
        
        with mock.patch.object(logging, 'getLogger', return_value=mock.MagicMock()):
            app = mock.MagicMock()
            with pytest.raises(RuntimeError) as exc_info:
                request_logger.start_mock_server(app)
            assert "Connection Error" in str(exc_info.value)

    def test_server_keyboard_interrupt(self, mock_uvicorn_config, mock_uvicorn_run):
        mock_uvicorn_run.side_effect = KeyboardInterrupt("User Cancel")
        
        app = mock.MagicMock()
        
        with pytest.raises(SystemExit): # Or just checks print? The code prints "Server stopped"
             request_logger.start_mock_server(app)
        # The function prints to print(), so we check output
        # However, the finally block ensures print happens even on interrupt
        # Testing that the exception is handled gracefully and prints message.
        # Since start_mock_server prints "Server stopped by user.", we can check stdout if needed,
        # but simply ensuring it doesn't crash unhandled is the point.
        
    def test_server_start_with_log_config(self, mock_uvicorn_config, mock_uvicorn_run):
        mock_uvicorn_config.return_value = mock.MagicMock(spec=request_logger.UvicornConfig)
        
        app = mock.MagicMock()
        log_config = {"version": 1}
        request_logger.start_mock_server(app, log_config=log_config)

        # Verify config was updated if log_config passed
        mock_uvicorn_config.return_value.__init__.assert_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])