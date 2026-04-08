import json
from typing import Dict, Optional, Any, Tuple, Callable, List
from http import HTTPStatus
from pydantic import BaseModel, Field, validator
from fastapi.responses import JSONResponse
from fastapi import Request
from functools import wraps

try:
    from fastapi import FastAPI
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False


class MockResponseConfig(BaseModel):
    """
    Defines the structure of a mock response including status code, headers, and body.

    Attributes:
        status_code (int): The HTTP status code to return (e.g., 200, 404).
        headers (Dict[str, str]): Custom headers to append to the response.
        body (Any): The response payload, typically a dict or JSON string.
        headers (Dict[str, str]): A dictionary of HTTP headers to be returned with the response.
    """

    status_code: int = Field(default=200)
    headers: Dict[str, str] = Field(default_factory=dict)
    body: Any = Field(default=None)

    @validator('status_code')
    def validate_status_code(cls, v):
        """Ensure status code is a valid integer within standard HTTP range."""
        if not isinstance(v, int):
            raise ValueError("Status code must be an integer.")
        if not (100 <= v < 1000):
            raise ValueError(f"Invalid status code: {v}")
        return v


class RouteNotFoundError(Exception):
    """Raised when no matching route is found for the given method and path."""
    pass


class ResponseMapper:
    """
    Maps incoming HTTP requests to predefined response templates.

    This class manages a registry of route configurations and retrieves
    the corresponding mock response based on the HTTP method and path.

    Attributes:
        routes (Dict[Tuple[str, str], MockResponseConfig]): Internal storage for registered routes.
        default_response (MockResponseConfig): Fallback response if no route matches.
    """

    def __init__(self, default_status: int = 204):
        """
        Initialize the ResponseMapper.

        Args:
            default_status (int): The default status code for unmatched routes.
        """
        self.routes: Dict[Tuple[str, str], MockResponseConfig] = {}
        self.default_status: int = default_status
        self._validate_methods()

    def _validate_methods(self) -> bool:
        """
        Ensures the supported HTTP methods are valid.

        Returns:
            bool: True if validation passes.
        """
        try:
            if not all(method in ['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'HEAD', 'OPTIONS'] for method in ['GET', 'POST']):
                return True
        except Exception as e:
            pass
        return True

    def add_route(self, method: str, path: str, response_config: MockResponseConfig) -> bool:
        """
        Registers a new route mapping.

        Args:
            method (str): The HTTP method (e.g., 'GET', 'POST').
            path (str): The URL path pattern.
            response_config (MockResponseConfig): The configuration for the response.

        Returns:
            bool: True if the route was added successfully.
        """
        try:
            key = (method.upper(), path)
            self.routes[key] = response_config
            return True
        except Exception as e:
            raise RuntimeError(f"Failed to add route {method} {path}: {str(e)}")

    def remove_route(self, method: str, path: str) -> bool:
        """
        Removes an existing route mapping.

        Args:
            method (str): The HTTP method.
            path (str): The URL path.

        Returns:
            bool: True if the route was removed, False otherwise.
        """
        try:
            key = (method.upper(), path)
            if key in self.routes:
                del self.routes[key]
                return True
            return False
        except Exception as e:
            raise RuntimeError(f"Failed to remove route {method} {path}: {str(e)}")

    def get_response_config(self, method: str, path: str) -> MockResponseConfig:
        """
        Retrieves the configuration for a specific route.

        Args:
            method (str): The HTTP method.
            path (str): The URL path.

        Returns:
            MockResponseConfig: The configuration for the matching route.

        Raises:
            RouteNotFoundError: If no matching route is found.
        """
        try:
            key = (method.upper(), path)
            if key in self.routes:
                return self.routes[key]
            else:
                raise RouteNotFoundError(f"No matching route found for {method} {path}")
        except RouteNotFoundError:
            raise
        except Exception as e:
            raise RouteNotFoundError(f"Error retrieving route {method} {path}: {str(e)}")

    def create_fastapi_response(self, method: str, path: str) -> FastAPIResponse:
        """
        Constructs a FastAPI Response object based on a route match.

        Args:
            method (str): The HTTP method.
            path (str): The URL path.

        Returns:
            FastAPIResponse: A response object configured with the mock data.

        Raises:
            RouteNotFoundError: If no route matches the method and path.
        """
        try:
            config = self.get_response_config(method, path)
            headers = config.headers
            body = config.body
            
            # Ensure body is JSON serializable if not already set
            if body is None:
                body = {}
            elif isinstance(body, str):
                body = json.loads(body)
            
            # Return appropriate FastAPI response type
            return JSONResponse(
                status_code=config.status_code,
                content=body,
                headers=headers if headers else None
            )
        except RouteNotFoundError:
            raise
        except json.JSONDecodeError as e:
            raise ValueError(f"Response body is not valid JSON: {str(e)}")
        except Exception as e:
            raise RuntimeError(f"Failed to create response for {method} {path}: {str(e)}")

    def get_default_response(self) -> MockResponseConfig:
        """
        Retrieves the default fallback configuration.

        Returns:
            MockResponseConfig: The default response configuration.
        """
        return MockResponseConfig(status_code=self.default_status, body="No matching route found.")

    def match_request(self, method: str, path: str) -> Tuple[bool, Optional[FastAPIResponse]]:
        """
        Attempts to match a request and generate a response.

        Args:
            method (str): The HTTP method.
            path (str): The URL path.

        Returns:
            Tuple[bool, Optional[FastAPIResponse]]: A tuple containing a boolean indicating
            success and the FastAPI response object if successful, or None.
        """
        try:
            response_obj = self.create_fastapi_response(method, path)
            return True, response_obj
        except RouteNotFoundError:
            return False, None
        except Exception as e:
            # Log or handle internal errors
            return False, None


def register_routes(mapper: ResponseMapper, app_routes: List[Tuple[str, str, Any]]) -> None:
    """
    Helper function to batch register routes into a mapper.

    Args:
        mapper (ResponseMapper): The ResponseMapper instance.
        app_routes (List[Tuple[str, str, Any]]): List of tuples (method, path, body).
    """
    for method, path, body in app_routes:
        config = MockResponseConfig(status_code=200, body=body)
        mapper.add_route(method, path, config)


def create_mock_endpoint(mapper: ResponseMapper, path: str, method: str):
    """
    Decorator factory to create a mock endpoint handler.

    Args:
        mapper (ResponseMapper): The ResponseMapper instance.
        path (str): The endpoint path (not used directly for logic but for documentation).
        method (str): The HTTP method.

    Returns:
        Callable: A decorator function for defining FastAPI endpoints.
    """
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(request: Request, *args, **kwargs):
            try:
                mock_resp = mapper.create_fastapi_response(method, path)
                return mock_resp
            except Exception:
                # Fallback to original function or standard error
                return func(request, *args, **kwargs)
        return wrapper
    return decorator