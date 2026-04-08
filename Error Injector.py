import os
import random
import sys
from typing import Optional
from fastapi import FastAPI, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import click
import uvicorn

class ErrorInjectorState(BaseModel):
    """Configuration state for the error injector."""
    enabled: bool = Field(False, description="Whether to inject errors")
    error_probability: float = Field(0.0, ge=0.0, le=1.0, description="Probability of error (0.0 to 1.0)")
    error_type: str = Field("random", description="Type of error (400 or 500)")

class ErrorInjectorConfig(BaseModel):
    """Application configuration."""
    host: str = Field("127.0.0.1", description="Host address")
    port: int = Field(8000, ge=1, le=65535, description="Port number")
    state: ErrorInjectorState = Field(default_factory=ErrorInjectorState, description="Current injection state")

class MockData(BaseModel):
    """Standard response model."""
    message: str
    timestamp: str

class MockErrorResponse(BaseModel):
    """Error response model."""
    error: str
    status_code: int

app: FastAPI = FastAPI(title="Dev API Mock Server", version="1.0.0")

_state: ErrorInjectorState = ErrorInjectorState()

class ApplicationStateManager:
    """Manages the global state of the application to prevent race conditions."""

    def __init__(self) -> None:
        self._state: Optional[ErrorInjectorState] = None

    def get_state(self) -> ErrorInjectorState:
        """
        Retrieve the current error injection state.

        Returns:
            The current state object containing error settings.

        Raises:
            ValueError: If the state is not initialized.
        """
        if self._state is None:
            raise ValueError("Application state is not initialized.")
        return self._state

    def set_state(self, state: ErrorInjectorState) -> None:
        """
        Update the current error injection state.

        Args:
            state: The new state object to apply.
        """
        self._state = state

_manager = ApplicationStateManager()

def initialize_application() -> None:
    """
    Initialize the global application state.

    This function sets up the initial configuration for the mock server's
    error injection capabilities before the API starts accepting requests.
    """
    global _state
    try:
        _state = ErrorInjectorState()
        _manager.set_state(_state)
    except Exception as e:
        print(f"Failed to initialize state: {e}")
        raise

@app.get("/data", response_model=MockData)
def get_data() -> MockData:
    """
    Retrieve mock data.

    Depending on the injection configuration, this endpoint may raise
    HTTP errors to simulate frontend error handling scenarios.

    Returns:
        MockData: A standardized data payload with a message and timestamp.

    Raises:
        HTTPException: Raised based on injection state and randomization logic.
    """
    try:
        current_state = _manager.get_state()
        if current_state.enabled:
            if random.random() <= current_state.error_probability:
                if current_state.error_type == "500":
                    raise HTTPException(status_code=500, detail="Internal Server Error")
                elif current_state.error_type == "400":
                    raise HTTPException(status_code=400, detail="Bad Request Error")
                else:
                    raise HTTPException(status_code=500, detail="Unknown Error Type")

        return MockData(message="Mock data retrieved successfully", timestamp="2023-10-27T10:00:00Z")
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"Unexpected internal error: {str(e)}")

@app.get("/health")
def health_check() -> dict:
    """
    Check the health status of the mock server.

    Returns:
        dict: A simple dictionary indicating the service is healthy.
    """
    return {"status": "healthy"}

@click.group()
@click.pass_context
def cli(ctx: click.Context) -> None:
    """
    CLI utility for spinning up a local mock server with error injection capabilities.

    This tool is designed for frontend developers to test error handling
    by toggling random HTTP responses without modifying the client code.
    """
    ctx.ensure_object(dict)
    ctx.obj["initialized"] = False

@cli.command()
def init() -> None:
    """
    Initialize the global application state.

    This command sets up the error injection logic and prepares the server
    for runtime adjustments.
    """
    try:
        initialize_application()
        click.echo("Application state initialized successfully.")
    except Exception as e:
        click.echo(f"Error during initialization: {e}", err=True)
        sys.exit(1)

@cli.command()
@click.option("--enable/--disable", default=False, help="Toggle error injection on or off")
@click.option("--probability", default=0.0, type=float, min=0.0, max=1.0, help="Error probability (0.0 to 1.0)")
@click.option("--error-type", type=click.Choice(["400", "500"]), default="random", help="Type of HTTP error to inject")
def inject_errors(enable: bool, probability: float, error_type: str) -> None:
    """
    Configure error injection behavior for the mock server.

    Args:
        enable: Whether to enable or disable error injection.
        probability: The likelihood of an error being triggered.
        error_type: The HTTP status code (400 or 500) to simulate.
    """
    try:
        new_state = ErrorInjectorState(enabled=enable, error_probability=probability, error_type=error_type)
        _manager.set_state(new_state)
        click.echo(f"Error injection updated: Enabled={enable}, Probability={probability}, Type={error_type}")
    except Exception as e:
        click.echo(f"Failed to update error configuration: {e}", err=True)
        sys.exit(1)

@cli.command()
@click.option("--host", default="127.0.0.1", help="Host address to bind the server")
@click.option("--port", default=8000, type=int, help="Port number for the server")
def start_server(host: str, port: int) -> None:
    """
    Start the FastAPI mock server using Uvicorn.

    This command initializes the server and exposes the API endpoints.
    It runs until interrupted by the user (Ctrl+C).

    Args:
        host: The hostname or IP address for the server.
        port: The TCP port number to listen on.
    """
    try:
        initialize_application()
        config = uvicorn.Config(app=app, host=host, port=port, log_level="info")
        server = uvicorn.Server(config=config)
        click.echo(f"Starting mock server on {host}:{port}")
        server.run()
    except KeyboardInterrupt:
        click.echo("\nServer stopped by user.")
    except Exception as e:
        click.echo(f"Server encountered an error: {e}", err=True)
        sys.exit(1)

if __name__ == '__main__':
    cli()