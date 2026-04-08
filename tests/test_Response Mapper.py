import pytest
from unittest.mock import patch, MagicMock
import sys

from response_mapper import (
    MockResponseConfig,
    RouteNotFoundError,
    ResponseMapper,
    register_routes,
    create_mock_endpoint,
)
from fastapi.responses import JSONResponse
from fastapi import Request

# Fixtures
@pytest.fixture
def mapper():
    return ResponseMapper(default_status=204)

@pytest.fixture
def valid_config():
    return MockResponseConfig(status_code=200, headers={"X-Test": "1"}, body={"status": "ok"})

class TestMockResponseConfig:
    def test_config_initialization(self):
        config = MockResponseConfig(status_code=200, body={"test": 1})
        assert config.status_code == 200
        assert config.body == {"test": 1}
        assert config.headers == {}

    def test_config_invalid_status_code(self):
        with pytest.raises(ValueError) as exc:
            MockResponseConfig(status_code=9999)
        assert "Invalid status code" in str(exc.value)

    def test_config_non_int_status_code(self):
        with pytest.raises(ValueError) as exc:
            MockResponseConfig(status_code="200")
        assert "integer" in str(exc.value)

class TestRouteNotFoundError:
    def test_exception_message(self):
        try:
            raise RouteNotFoundError("Test message")
        except RouteNotFoundError as e:
            assert "Test message" in str(e)
            assert "No matching route found" in str(e)

    def test_exception_type(self):
        try:
            raise RouteNotFoundError("Test")
        except RouteNotFoundError:
            pass

class TestResponseMapper:
    def test_init_default_status(self):
        mapper = ResponseMapper(default_status=500)
        assert mapper.default_status == 500
        assert isinstance(mapper.routes, dict)

    def test_add_route_success(self, mapper):
        config = MockResponseConfig(status_code=201)
        mapper.add_route("POST", "/resource", config)
        assert ("POST", "/resource") in mapper.routes

    def test_add_route_method_case_insensitive(self, mapper):
        mapper.add_route("post", "/resource", MockResponseConfig(status_code=201))
        assert ("POST", "/resource") in mapper.routes

    def test_remove_route_success(self, mapper, valid_config):
        mapper.add_route("GET", "/test", valid_config)
        assert mapper.remove_route("GET", "/test") is True

    def test_remove_route_failure(self, mapper):
        assert mapper.remove_route("GET", "/nonexistent") is False

    def test_get_response_config_found(self, mapper, valid_config):
        mapper.add_route("PUT", "/resource", valid_config)
        config = mapper.get_response_config("PUT", "/resource")
        assert config.status_code == 200

    def test_get_response_config_not_found(self, mapper):
        with pytest.raises(RouteNotFoundError):
            mapper.get_response_config("DELETE", "/unknown")

    @patch('response_mapper.JSONResponse')
    def test_create_fastapi_response_success(self, mock_json, mapper, valid_config):
        mapper.add_route("GET", "/test", valid_config)
        resp = mapper.create_fastapi_response("GET", "/test")
        assert resp is not None
        mock_json.assert_called_once()

    @patch('response_mapper.JSONResponse')
    def test_create_fastapi_response_invalid_body(self, mock_json, mapper):
        bad_config = MockResponseConfig(status_code=200, body="invalid json")
        mapper.add_route("GET", "/bad", bad_config)
        with pytest.raises(ValueError):
            mapper.create_fastapi_response("GET", "/bad")

    def test_match_request_success(self, mapper, valid_config):
        mapper.add_route("GET", "/test", valid_config)
        success, resp = mapper.match_request("GET", "/test")
        assert success is True
        assert resp is not None

    def test_match_request_not_found(self, mapper):
        success, resp = mapper.match_request("GET", "/no-match")
        assert success is False
        assert resp is None

class TestRegisterRoutes:
    def test_batch_registration(self, mapper):
        routes = [
            ("GET", "/a", {"x": 1}),
            ("POST", "/b", {"y": 2}),
        ]
        register_routes(mapper, routes)
        assert len(mapper.routes) == 2

    def test_batch_registration_default_status(self, mapper):
        routes = [("GET", "/test", {"data": 1})]
        register_routes(mapper, routes)
        config = mapper.routes.get(("GET", "/test"))
        assert config.status_code == 200

    def test_batch_registration_empty(self, mapper):
        register_routes(mapper, [])
        assert len(mapper.routes) == 0

class TestCreateMockEndpoint:
    @patch('response_mapper.JSONResponse')
    def test_decorator_creation(self, mock_json, mapper):
        decorator = create_mock_endpoint(mapper, "/path", "GET")
        assert callable(decorator)
        @decorator
        def handler(request):
            return "original"
        assert callable(handler)

    @patch('response_mapper.JSONResponse')
    def test_decorator_success_path(self, mock_json, mapper):
        mock_resp = MagicMock()
        mock_json.return_value = mock_resp
        decorator = create_mock_endpoint(mapper, "/test", "GET")
        mapper.add_route("GET", "/test", MockResponseConfig(status_code=200))
        
        @decorator
        def handler(request):
            return "fallback"
            
        mock_request = MagicMock(spec=Request)
        result = handler(mock_request)
        
        assert mapper.create_fastapi_response.called

    @patch('response_mapper.JSONResponse')
    def test_decorator_fallback_path(self, mock_json, mapper):
        decorator = create_mock_endpoint(mapper, "/test", "GET")
        mapper.add_route("GET", "/test", MockResponseConfig(status_code=200))
        
        original = mapper.create_fastapi_response
        def raise_error(*args, **kwargs):
            raise RuntimeError("Simulated Error")
        mapper.create_fastapi_response = raise_error
        
        @decorator
        def handler(request):
            return "fallback"
            
        mock_request = MagicMock(spec=Request)
        result = handler(mock_request)
        
        assert result == "fallback"
        
        mapper.create_fastapi_response = original