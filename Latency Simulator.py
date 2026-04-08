import asyncio
import uvicorn
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import click
from typing import Optional, List, Dict, Any
import time


class LatencyConfig(BaseModel):
    """Model to define latency simulation parameters."""
    min_ms: float = Field(default=100.0, gt=0, description="Minimum latency in milliseconds")
    max_ms: float = Field(default=500.0, gt=0, description="Maximum latency in milliseconds")


class HealthResponse(BaseModel):
    """Standard response model for health checks."""
    status: str = "healthy"
    timestamp: float = Field(default_factory=time.time)


def apply_latency_delay(config: LatencyConfig) -> None:
    """
    Applies an artificial network delay based on the provided configuration.
    
    Args:
        config: An instance of LatencyConfig containing min and max latency values.
        
    Raises:
        ValueError: If latency configuration is invalid.
        RuntimeError: If the delay process fails.
    """
    try:
        if config.max_ms < config.min_ms:
            raise ValueError("max_ms cannot be less than min_ms")
        
        delay_seconds = (config.min_ms + (config.max_ms - config.min_ms) * asyncio.get_event_loop().random.random()) / 1000.0
        asyncio.get_event_loop().run_until_complete(asyncio.sleep(delay_seconds))
    except Exception as e:
        raise RuntimeError(f"Failed to apply latency delay: {e}")


def create_fastapi_app(latency_config: Optional[LatencyConfig] = None) -> FastAPI:
    """
    Creates and configures the FastAPI application instance.
    
    Args:
        latency_config: Optional configuration for injecting latency delays.
        
    Returns:
        A configured FastAPI application instance.
    """
    app = FastAPI(
        title="Dev API Mock Server",
        description="Mock server with optional latency simulation for testing",
        version="1.0.0"
    )

    @app.get("/health")
    async def get_health() -> HealthResponse:
        """
        Health check endpoint.
        
        Returns:
            HealthResponse model indicating server status.
        """
        return HealthResponse()

    @app.get("/data")
    async def get_data(request: Request) -> Dict[str, Any]:
        """
        Sample endpoint that demonstrates latency injection.
        
        Args:
            request: FastAPI Request object.
            
        Returns:
            Dictionary with mock data.
        """
        try:
            if latency_config:
                apply_latency_delay(latency_config)
            
            return {"message": "Mock data received", "request_id": str(uuid.uuid4())}
        except Exception as e:
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"error": str(e)}
            )

    return app


@click.command()
@click.option('--port', default=8000, type=int, help='Port number to run the server on.')
@click.option('--host', default='127.0.0.1', type=str, help='Host address to run the server on.')
@click.option('--min-latency', default=0.0, type=float, help='Minimum latency in milliseconds (0 to disable).')
@click.option('--max-latency', default=0.0, type=float, help='Maximum latency in milliseconds (0 to disable).')
def main(port: int, host: str, min_latency: float, max_latency: float) -> None:
    """
    CLI entry point for the Dev API Mock Server.
    
    This command initializes the FastAPI application with optional latency simulation
    and starts the uvicorn server.
    
    Args:
        port: The port to run the server on.
        host: The host IP to bind to.
        min_latency: Minimum artificial delay in ms.
        max_latency: Maximum artificial delay in ms.
    """
    config = None
    if min_latency > 0 or max_latency > 0:
        if min_latency <= max_latency and min_latency >= 0:
            config = LatencyConfig(min_ms=min_latency, max_ms=max_latency)
        else:
            click.echo("Error: min_latency must be >= 0 and <= max_latency", err=True)
            return
        click.echo(f"Latency simulation enabled: {min_latency}ms - {max_latency}ms")
    else:
        click.echo("Latency simulation disabled")

    try:
        app = create_fastapi_app(config)
        uvicorn.run(app, host=host, port=port, log_level="info")
    except OSError as e:
        click.echo(f"Server startup failed: {e}", err=True)
    except Exception as e:
        click.echo(f"Unexpected error occurred: {e}", err=True)

if __name__ == '__main__':
    main()