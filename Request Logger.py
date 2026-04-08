import logging
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Any, Optional, Awaitable

import fastapi
from fastapi import FastAPI, Request, Response
from fastapi.middleware import Middleware
from fastapi.middleware import Middleware as FastAPIMiddleware
from pydantic import BaseModel, Field
import uvicorn
from uvicorn.config import Config as UvicornConfig


class LogEntry(BaseModel):
    """Schema for request log entries."""
    timestamp: str = Field(..., description="ISO formatted timestamp of the request")
    method: str = Field(..., description="HTTP method of the request")
    path: str = Field(..., description="Request path")
    status_code: Optional[int] = Field(default=None, description="Response status code")
    body: Optional[Dict[str, Any]] = Field(default=None, description="Request body content")
    client_ip: Optional[str] = Field(default=None, description="Client IP address")


class RequestLoggerMiddleware:
    """Middleware to capture and log all incoming mock requests."""
    
    def __init__(self, file_path: Path, log_format: str = "%(message)s"):
        """
        Initialize the Request Logger Middleware.
        
        Args:
            file_path: Path to the log file where request data will be written.
            log_format: Format string for logging output.
        """
        self.log_file = file_path
        self.logger = logging.getLogger("MockServerRequestLogger")
        self.logger.setLevel(logging.INFO)
        
        try:
            self._ensure_log_directory(file_path.parent)
        except PermissionError:
            self.logger.error(f"Permission denied creating log directory for {file_path}")
        except Exception as exc:
            self.logger.error(f"Error initializing log file handler: {exc}")
            raise

        self._setup_file_handler()

    def _ensure_log_directory(self, directory: Path) -> None:
        """
        Create the directory for the log file if it does not exist.
        
        Args:
            directory: The directory path to ensure exists.
            
        Raises:
            OSError: If directory creation fails due to permissions or system errors.
        """
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise PermissionError(f"Could not create log directory {directory}: {e}") from e

    def _setup_file_handler(self) -> None:
        """
        Configure the file handler for the logger.
        
        Ensures that the file handler is properly attached to the logger
        and writes to the specified file path.
        """
        try:
            self.logger.handlers = []
            handler = logging.FileHandler(self.log_file)
            handler.setFormatter(logging.Formatter(self._format_log_entry()))
            self.logger.addHandler(handler)
            self.logger.info(f"Logger initialized for file: {self.log_file}")
        except (IOError, OSError) as e:
            raise RuntimeError(f"Failed to setup file handler: {e}") from e

    def _format_log_entry(self) -> logging.Formatter:
        """
        Create a custom formatter for log messages.
        
        Returns:
            A logging.Formatter instance configured for JSON-like log output.
        """
        return logging.Formatter("%(asctime)s - %(message)s")

    async def __call__(self, request: Request, call_next: Callable) -> Response:
        """
        Intercept the request, process it, and log the details.
        
        Args:
            request: The incoming HTTP request object.
            call_next: The callable to process the request further in the stack.
            
        Returns:
            The HTTP Response object.
        """
        start_time = datetime.utcnow()
        
        request_body = None
        try:
            request_body_raw = await request.body()
            if request_body_raw:
                content_type = request.headers.get("content-type", "")
                if "application/json" in content_type:
                    try:
                        request_body = request_body_raw.decode("utf-8")
                        request_body_dict = await request.json()
                    except Exception:
                        request_body_dict = request_body_raw.decode("utf-8", errors="replace")
                else:
                    request_body = request_body_raw.decode("utf-8", errors="replace")
        except Exception:
            pass

        try:
            client = request.scope.get('client')
            client_ip = client[0] if client else None
            
            start_time_str = start_time.isoformat()
            
            log_data = {
                "timestamp": start_time_str,
                "method": request.method,
                "path": str(request.url.path),
                "body": request_body_dict if isinstance(request_body_dict, dict) else request_body,
                "client_ip": client_ip,
                "status_code": None,
                "duration_ms": None
            }

            try:
                response = await call_next(request)
                log_data["status_code"] = response.status_code
                
                try:
                    response_body = await response.body()
                    response_body_str = response_body.decode("utf-8")
                except Exception:
                    response_body_str = None
            except Exception as exc:
                response = None
                log_data["status_code"] = 500
                self.logger.error(f"Request failed with exception: {exc}")

            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds() * 1000
            log_data["duration_ms"] = round(duration, 2)
            
            log_message = self._serialize_log(log_data)
            self.logger.info(log_message)
            
            return response if response else Response(status_code=500, content="Internal Server Error")

        except Exception as e:
            self.logger.error(f"Error processing request: {e}")
            raise

    def _serialize_log(self, log_data: Dict[str, Any]) -> str:
        """
        Serialize log data into a string for file output.
        
        Args:
            log_data: Dictionary containing request details.
            
        Returns:
            A formatted string representing the log entry.
        """
        import json
        try:
            return json.dumps(log_data, indent=2, default=str)
        except Exception:
            return str(log_data)


def setup_fastapi_app(log_dir: str = "logs", app_name: str = "MockServer") -> FastAPI:
    """
    Initialize and configure the FastAPI application with request logging.
    
    Args:
        log_dir: Directory name for the log file.
        app_name: Name of the FastAPI application.
        
    Returns:
        Configured FastAPI application instance.
    """
    app = FastAPI(title=app_name)
    
    log_path = Path(log_dir) / "requests.log"
    
    try:
        middleware = RequestLoggerMiddleware(file_path=log_path)
        app.add_middleware(fastapi.middleware.middleware.Middleware, cls=fastapi.middleware.middleware.Middleware, app=middleware)
    except Exception as exc:
        raise RuntimeError(f"Failed to add request logging middleware: {exc}") from exc

    return app


def start_mock_server(app: FastAPI, host: str = "127.0.0.1", port: int = 8000, log_config: Optional[Dict] = None) -> None:
    """
    Start the Uvicorn server with the provided application.
    
    Args:
        app: The FastAPI application instance to serve.
        host: The host address to bind the server.
        port: The port number to serve on.
        log_config: Optional configuration dictionary for the Uvicorn logger.
    """
    try:
        config = UvicornConfig(app=app, host=host, port=port, log_level="info")
        if log_config:
            config.log_config = log_config
            
        uvicorn.run(app=app, config=config)
    except Exception as exc:
        print(f"Failed to start server: {exc}")
        raise
    except KeyboardInterrupt:
        print("Server stopped by user.")
    finally:
        print("Server shutdown complete.")


__all__ = [
    "LogEntry", 
    "RequestLoggerMiddleware", 
    "setup_fastapi_app", 
    "start_mock_server",
    "uvicorn"
]