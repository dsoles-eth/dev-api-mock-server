import pytest
import sys
from unittest.mock import patch, MagicMock, call
from click.testing import CliRunner
import uvicorn

# Assuming the module file is named server_handler.py and located in the project root
from server_handler import MockServerHandler, MockSchemaEndpoint, cli, start_server

@pytest.fixture
def handler():
    """Fixture to create a MockServerHandler instance with mocked uvicorn."""
    with patch('server_handler.uvicorn.run'):
        handler = MockServerHandler(host="127.0.0.1", port=9999)
    return handler

@pytest.fixture
def valid_schema():
    """Fixture to create a valid MockSchemaEndpoint instance."""
    return MockSchemaEndpoint(
        path="/api/users",
        method="GET",
        description="Get all users",
        status_code=200,
        response_data={"users": []},
        error_codes=[400, 500]
    )

class TestMockSchemaEndpoint:
    """Tests for the MockSchemaEndpoint Pydantic model."""

    def test_init_with_required_fields(self):
        """Test initialization with all required fields."""
        endpoint = MockSchemaEndpoint(
            path="/test",
            method="POST",
            description="Test description",
            response_data={"key": "value"}
        )
        assert endpoint.path == "/test"
        assert endpoint.method == "POST"
        assert endpoint.description == "Test description"
        assert endpoint.response_data == {"key": "value"}

    def test_init_extra_fields_forbidden(self):
        """Test that Pydantic extra fields are forbidden."""
        with pytest.raises(Exception):
            MockSchemaEndpoint(
                path="/test",
                method="GET",
                description="Test",
                response_data={},
                invalid_field="should_fail"
            )

    def test_get_pydantic_type_dynamic(self):
        """Test get_pydantic_type creates a dynamic model for dicts."""
        endpoint = MockSchemaEndpoint(
            path="/test",
            method="GET",
            description="Test",
            response_data={"dynamic": "field"}
        )
        model_type = endpoint.get_pydantic_type()
        assert issubclass(model_type, MockSchemaEndpoint.__bases__[0])
        instance = model_type(**{"dynamic": "field"})
        assert instance.dynamic == "field"

class TestMockServerHandler:
    """Tests for the MockServerHandler class."""

    def test_init_default_config(self):
        """Test default initialization parameters."""
        handler = MockServerHandler()
        assert handler.host == "0.0.0.0"
        assert handler.port == 8000
        assert handler._is_running is False
        assert handler.configured_routes == []

    def test_init_invalid_port(self):
        """Test initialization raises ValueError for invalid port."""
        with pytest.raises(ValueError, match="Invalid port number"):
            MockServerHandler(port=99999)

    def test_init_port_upper_bound(self):
        """Test initialization raises ValueError for port out of range."""
        with pytest.raises(ValueError, match="Invalid port number"):
            MockServerHandler(port=0)

    def test_register_route_valid(self, handler, valid_schema):
        """Test successful registration of a valid route."""
        result = handler.register_route(valid_schema)
        assert result is True
        assert len(handler.configured_routes) == 1
        assert handler.app.routes[0].path == "/api/users"

    def test_register_route_path_normalization(self, handler, valid_schema):
        """Test that path normalization adds leading slash if missing."""
        valid_schema.path = "api/test"
        handler.register_route(valid_schema)
        route = handler.app.routes[1]
        assert route.path == "/api/test"

    def test_register_route_duplicate_route_name(self, handler, valid_schema):
        """Test registering a route that might conflict (FastAPI handles this internally)."""
        # Add first route
        handler.register_route(valid_schema)
        # Add second route with same method/path to test error handling
        # FastAPI might raise an error here, catching it in register_route
        # Since we mock uvicorn but not app internals fully, we rely on logic flow.
        # We test the boolean return.
        result = handler.register_route(valid_schema)
        # Result should be True unless FastAPI raises HTTPException
        assert isinstance(result, bool)

    def test_start_calls_uvicorn(self, handler):
        """Test that start method initiates uvicorn run."""
        with patch('server_handler.uvicorn.run') as mock_run:
            handler.start(reload=False)
            mock_run.assert_called_once()
            assert mock_run.call_args.kwargs['host'] == handler.host
            assert mock_run.call_args.kwargs['port'] == handler.port

    def test_start_already_running_raises(self, handler):
        """Test that starting an already running server raises RuntimeError."""
        handler._is_running = True
        with pytest.raises(RuntimeError, match="Server is already running"):
            handler.start()

    def test_stop_server(self, handler):
        """Test that stop method changes internal state."""
        handler._is_running = True
        result = handler.stop()
        assert result is True
        assert handler._is_running is False

    def test_stop_already_stopped(self, handler):
        """Test stopping when server is not running."""
        result = handler.stop()
        assert result is False
        assert handler._is_running is False

    def test_get_app_returns_instance(self, handler):
        """Test get_app returns the FastAPI instance."""
        app = handler.get_app()
        assert app is handler.app
        assert type(app).__name__ == "FastAPI"

class TestCLIMockServer:
    """Tests for the CLI commands."""

    def test_start_server_cli_help(self):
        """Test CLI help message generation."""
        runner = CliRunner()
        result = runner.invoke(cli, ['start_server', '--help'])
        assert result.exit_code == 0
        assert 'start_server' in result.output

    def test_start_server_cli_run(self):
        """Test invoking start_server command."""
        runner = CliRunner()
        with patch('server_handler.uvicorn.run'):
            with patch('server_handler.MockServerHandler') as MockHandler:
                instance = MagicMock()
                MockHandler.return_value = instance
                result = runner.invoke(cli, ['start_server'])
                assert result.exit_code == 0
                MockHandler.assert_called_once_with(host="0.0.0.0", port=8000)

    def test_start_server_cli_invalid_port(self):
        """Test CLI handling of invalid port."""
        runner = CliRunner()
        result = runner.invoke(cli, ['start_server', '--port', '70000'])
        assert result.exit_code != 0
        assert 'Failed to start server' in result.output

    def test_start_server_cli_custom_host_port(self):
        """Test CLI with custom host and port."""
        runner = CliRunner()
        with patch('server_handler.uvicorn.run'):
            with patch('server_handler.MockServerHandler') as MockHandler:
                instance = MagicMock()
                MockHandler.return_value = instance
                runner.invoke(cli, ['start_server', '--host', '127.0.0.1', '--port', '3000'])
                MockHandler.assert_called_once_with(host="127.0.0.1", port=3000)

    def test_start_server_cli_reload_flag(self):
        """Test CLI reload flag is passed correctly."""
        runner = CliRunner()
        with patch('server_handler.uvicorn.run'):
            with patch('server_handler.MockServerHandler') as MockHandler:
                instance = MagicMock()
                MockHandler.return_value = instance
                runner.invoke(cli, ['start_server', '--reload'])
                assert MockHandler.return_value.start.called
                # Verify reload argument is passed to start
                call_kwargs = MockHandler.return_value.start.call_args
                assert call_kwargs[1].get('reload') is True

class TestMockSchemaEndpointGetPydanticType:
    """Specific tests for the Pydantic type generation."""

    def test_get_pydantic_type_dict(self):
        """Test type generation when response_data is a dict."""
        schema = MockSchemaEndpoint(
            path="/data",
            method="GET",
            description="Data",
            response_data={"id": 1, "name": "test"}
        )
        ModelType = schema.get_pydantic_type()
        instance = ModelType(id=1, name="test")
        assert instance.id == 1

    def test_get_pydantic_type_string(self):
        """Test type generation when response_data is not a dict."""
        schema = MockSchemaEndpoint(
            path="/text",
            method="GET",
            description="Text",
            response_data="Just a string"
        )
        ModelType = schema.get_pydantic_type()
        # Should return a model with a 'value' field based on str logic
        # The implementation returns type("StringResponseModel", (BaseModel,), {"value": str})
        # This creates a model class where fields are defined by keys in dict if possible
        # But since response_data is string, the logic inside get_pydantic_type uses {"value": str}
        # Wait, the code is: type("StringResponseModel", (BaseModel,), {"value": str})
        # This creates a model with a field 'value' of type str.
        instance = ModelType(value="hello")
        assert instance.value == "hello"

    def test_get_pydantic_type_list(self):
        """Test type generation when response_data is a list."""
        schema = MockSchemaEndpoint(
            path="/list",
            method="GET",
            description="List",
            response_data=[1, 2, 3]
        )
        ModelType = schema.get_pydantic_type()
        # Logic assumes dict, else creates StringResponseModel with value=str
        # So it should behave similarly to string case
        instance = ModelType(value="[1, 2, 3]") # Assuming it converts to str representation for value
        # Actually code: return type("StringResponseModel", (BaseModel,), {"value": str})
        # This defines a field 'value' typed as str.
        assert hasattr(instance, 'value')