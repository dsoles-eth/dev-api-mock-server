import click
from typing import Optional, Tuple
from pathlib import Path
from pydantic import BaseModel, Field, field_validator, ValidationError

class MockServerConfig(BaseModel):
    """
    Configuration model for the Mock Server.
    
    Attributes:
        host (str): The host address to bind the server.
        port (int): The port number to bind the server.
        mock_file (Path): The path to the mock definitions file.
        reload (bool): Whether to enable hot reloading.
    """
    host: str = Field(default="127.0.0.1", description="Host address")
    port: int = Field(default=8000, ge=1, le=65535, description="Port number")
    mock_file: Path = Field(default=Path("mocks.json"), description="Mock file path")
    reload: bool = Field(default=False, description="Enable reloading")

    @field_validator('mock_file')
    @classmethod
    def validate_mock_file(cls, v: Path) -> Path:
        """
        Validates that the mock file path exists.
        
        Args:
            v: The validated Path object.
            
        Returns:
            Path: The validated path.
            
        Raises:
            ValueError: If the file does not exist.
        """
        if not v.exists():
            raise ValueError(f"Mock file does not exist: {v}")
        return v

    @field_validator('port')
    @classmethod
    def validate_port(cls, v: int) -> int:
        """
        Validates port range constraints.
        
        Args:
            v: The integer port value.
            
        Returns:
            int: The validated port value.
            
        Raises:
            ValueError: If port is out of range.
        """
        if not (1 <= v <= 65535):
            raise ValueError("Port must be between 1 and 65535")
        return v

    def to_dict(self) -> dict:
        """
        Converts the config to a dictionary.
        
        Returns:
            dict: The configuration dictionary.
        """
        return self.model_dump()

def parse_config(host: Optional[str], port: Optional[int], mock_file: Optional[str]) -> MockServerConfig:
    """
    Parses and validates command-line arguments into a Config object.
    
    Args:
        host: The host argument passed from CLI.
        port: The port argument passed from CLI.
        mock_file: The mock file path passed from CLI.
        
    Returns:
        MockServerConfig: A validated configuration object.
        
    Raises:
        click.BadParameter: If validation fails with user-friendly messages.
    """
    try:
        config_path = Path(mock_file) if mock_file else Path("mocks.json")
        return MockServerConfig(host=host or "127.0.0.1", 
                               port=port or 8000, 
                               mock_file=config_path)
    except ValidationError as e:
        error_msg = str(e)
        click.echo(f"Configuration Error: {error_msg}", err=True)
        raise click.ClickException("Invalid configuration provided.")

@click.group()
@click.version_option(version="0.1.0")
def cli() -> None:
    """
    Dev API Mock Server CLI Utility.
    
    Initializes the click command group for the mock server utility.
    """
    pass

@cli.command()
@click.option('--host', type=str, default=None, help='Server host address')
@click.option('--port', type=int, default=None, help='Server port number')
@click.option('--mock-file', type=str, default="mocks.json", help='Path to mock definitions')
@click.option('--reload/--no-reload', default=False, help='Enable hot reloading')
def start(host: Optional[str], port: Optional[int], mock_file: str, reload: bool) -> None:
    """
    Starts the Mock Server with the provided configuration.
    
    This command parses the CLI arguments, validates them using the Pydantic model,
    and prepares the configuration for the Uvicorn/FastAPI server startup.
    
    Args:
        host: The host address to bind to.
        port: The port number to bind to.
        mock_file: The path to the mock file.
        reload: Boolean flag for reloading.
        
    Returns:
        None: Exits with status 0 on success, non-zero on error.
    """
    try:
        config = parse_config(host, port, mock_file)
        click.echo(f"Starting server on {config.host}:{config.port} with mocks from {config.mock_file}")
        click.echo(f"Reload enabled: {config.reload}")
        
        # Placeholder for actual server instantiation logic
        # In a real scenario, this would import FastAPI and Uvicorn here
        # from fastapi import FastAPI
        # app = FastAPI()
        # ...
        
    except click.ClickException:
        click.echo("Server startup failed due to configuration error.", err=True)
        raise SystemExit(1)
    except Exception as e:
        click.echo(f"Unexpected error: {e}", err=True)
        raise SystemExit(1)

if __name__ == '__main__':
    cli()