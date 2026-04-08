import asyncio
import click
from typing import Optional, List, Callable, Any, Dict, Type
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import uvicorn
import logging
import sys

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class MockSchemaEndpoint(BaseModel):
    """
    Pydantic model defining a mock endpoint schema for the server handler.

    Attributes:
        path (str): The URL path for the endpoint.
        method (str): HTTP method (GET, POST, PUT, DELETE).
        description (str): Human-readable description of the endpoint.
        status_code (int): The HTTP status code to return on success.
        response_data (Any): The JSON payload to return as the response body.
        error_codes (List[int]): Optional list of status codes for potential errors.
    """
    path: str = Field(..., description="The URL path for the endpoint")
    method: str = Field(..., description="HTTP method")
    description: str = Field(..., description="Description of the endpoint")
    status_code: int = Field(200, description="Default response status code")
    response_data: Any = Field(..., description="Mock response payload")
    error_codes: List[int] = Field(default_factory=list, description="Optional error status codes")

    class Config:
        extra = "forbid"

    def get_pydantic_type(self) -> Type[BaseModel]:
        """
        Generates a Pydantic model dynamically based on response_data if it's a dict.

        Returns:
            Type[BaseModel]: A Pydantic model type.
        """
        if isinstance(self.response_data, dict):
            return type("DynamicResponseModel", (BaseModel,), self.response_data)
        return type("StringResponseModel", (BaseModel,), {"value": str})


class MockServerHandler:
    """
    Handler class to manage the lifecycle and configuration of the mock API server.

    Attributes:
        app (FastAPI): The FastAPI application instance.
        host (str): The host address to bind to.
        port (int): The port number to bind to.
        configured_routes (List[MockSchemaEndpoint]): List of configured mock routes.
    """

    def __init__(self, host: str = "0.0.0.0", port: int = 8000) -> None:
        """
        Initialize the MockServerHandler with host and port configuration.

        Args:
            host (str): The host address to bind to. Defaults to 0.0.0.0.
            port (int): The port number to bind to. Defaults to 8000.

        Raises:
            ValueError: If port is outside the valid range (1-65535).
        """
        self.app = FastAPI(title="Dev Mock API Server", version="0.1.0")
        self.host = host
        self.port = port
        self.configured_routes: List[MockSchemaEndpoint] = []
        self._is_running = False

        if not (1 <= port <= 65535):
            raise ValueError(f"Invalid port number: {port}. Must be between 1 and 65535.")

    def register_route(self, schema: MockSchemaEndpoint) -> bool:
        """
        Registers a new route based on the provided schema definition.

        Args:
            schema (MockSchemaEndpoint): The schema definition containing path, method, etc.

        Returns:
            bool: True if registration was successful, False otherwise.
        """
        try:
            if schema.path.startswith("/"):
                clean_path = schema.path
            else:
                clean_path = f"/{schema.path}"

            endpoint_func = self._create_mock_endpoint(schema)

            self.app.add_api_route(
                path=clean_path,
                endpoint=endpoint_func,
                methods=[schema.method.upper()],
                summary=schema.description,
                response_class=JSONResponse
            )

            self.configured_routes.append(schema)
            logger.info(f"Registered route: {schema.method.upper()} {clean_path}")
            return True

        except HTTPException as e:
            logger.error(f"HTTP error during route registration: {e.detail}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during route registration: {str(e)}")
            return False

    def _create_mock_endpoint(self, schema: MockSchemaEndpoint) -> Callable:
        """
        Internal helper to create the actual async function that handles the request.

        Args:
            schema (MockSchemaEndpoint): The schema defining the response behavior.

        Returns:
            Callable: An async function serving the mock response.
        """
        async def endpoint_handler(request: Request) -> Any:
            try:
                return schema.response_data
            except Exception as e:
                logger.error(f"Error processing mock request: {str(e)}")
                return {"error": "Internal Server Error", "status": 500}
        
        return endpoint_handler

    def start(self, reload: bool = False) -> None:
        """
        Starts the mock server asynchronously.

        Args:
            reload (bool): If True, enables auto-reload (useful during development).

        Raises:
            RuntimeError: If the server is already running.
        """
        if self._is_running:
            raise RuntimeError("Server is already running. Call stop() before starting again.")

        self._is_running = True
        try:
            logger.info(f"Starting server on {self.host}:{self.port}")
            uvicorn.run(
                self.app,
                host=self.host,
                port=self.port,
                reload=reload,
                log_level="info"
            )
        except KeyboardInterrupt:
            logger.info("Server stopped via keyboard interrupt")
            self._is_running = False
        except OSError as e:
            logger.error(f"OS error occurred while starting server: {e}")
            self._is_running = False
            raise e
        except Exception as e:
            logger.error(f"Error starting server: {str(e)}")
            self._is_running = False
            raise e

    def stop(self) -> None:
        """
        Stops the running server if it is active.

        Returns:
            bool: True if server was stopped, False if it was already stopped.
        """
        if not self._is_running:
            logger.warning("Server is not currently running.")
            return False
        
        self._is_running = False
        logger.info("Stopping server...")
        return True

    def get_app(self) -> FastAPI:
        """
        Retrieves the underlying FastAPI application instance.

        Returns:
            FastAPI: The FastAPI app instance.
        """
        return self.app


@click.group()
def cli():
    """CLI utility to manage the Dev Mock API Server."""
    pass


@cli.command()
@click.option("--host", default="0.0.0.0", help="Host address to bind to.")
@click.option("--port", default=8000, type=int, help="Port number to bind to.")
@click.option("--reload", is_flag=True, help="Enable auto-reload for development.")
def start_server(host: str, port: int, reload: bool) -> None:
    """
    Starts the mock server with the specified host and port configuration.

    Args:
        host (str): Host address to bind to.
        port (int): Port number to bind to.
        reload (bool): Flag to enable auto-reload.

    Raises:
        click.ClickException: If server fails to initialize.
    """
    handler = MockServerHandler(host=host, port=port)
    try:
        handler.start(reload=reload)
    except Exception as e:
        raise click.ClickException(f"Failed to start server: {str(e)}")


if __name__ == "__main__":
    pass