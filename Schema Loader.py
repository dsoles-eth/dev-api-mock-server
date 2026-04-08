import json
import os
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field, ValidationError
import sys

try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    YAML_AVAILABLE = False
    yaml = None  # type: ignore


class MockResponseModel(BaseModel):
    """Pydantic model representing the expected response structure for a mock endpoint."""
    status_code: int = Field(..., ge=100, le=599, description="HTTP status code")
    body: Dict[str, Any] = Field(default_factory=dict, description="JSON response body")


class EndpointDefinition(BaseModel):
    """Pydantic model representing a single API endpoint configuration."""
    path: str = Field(..., description="API path (e.g., /users)")
    method: str = Field(..., pattern="^(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)$", description="HTTP Method")
    response: Optional[MockResponseModel] = Field(
        default=None, 
        description="Expected response schema definition"
    )


class SchemaDefinition(BaseModel):
    """Pydantic model representing the entire schema file structure."""
    title: str = Field(..., description="API Title")
    version: str = Field(..., description="API Version (e.g., 1.0.0)")
    endpoints: Dict[str, EndpointDefinition] = Field(..., description="Mapping of endpoint paths to definitions")


class SchemaLoaderError(Exception):
    """Custom exception for schema loading failures."""
    pass


def _get_file_extension(file_path: str) -> str:
    """
    Extracts and returns the lowercase file extension without the dot.
    
    Args:
        file_path (str): The absolute or relative path to the file.
        
    Returns:
        str: The file extension in lowercase (e.g., 'json', 'yaml').
    """
    return os.path.splitext(file_path)[1].lstrip('.').lower()


def _load_yaml_content(content: str) -> Dict[str, Any]:
    """
    Parses a YAML string into a Python dictionary.
    
    Args:
        content (str): The raw YAML string content.
        
    Returns:
        Dict[str, Any]: The parsed dictionary.
        
    Raises:
        RuntimeError: If YAML support is not available or parsing fails.
    """
    if not YAML_AVAILABLE:
        raise RuntimeError(
            "YAML parsing requested but 'pyyaml' library is not installed. "
            "Please install it via 'pip install pyyaml'."
        )
    try:
        return yaml.safe_load(content)
    except yaml.YAMLError as e:
        raise SchemaLoaderError(f"Failed to parse YAML content: {str(e)}") from e


def _load_json_content(content: str) -> Dict[str, Any]:
    """
    Parses a JSON string into a Python dictionary.
    
    Args:
        content (str): The raw JSON string content.
        
    Returns:
        Dict[str, Any]: The parsed dictionary.
        
    Raises:
        SchemaLoaderError: If the JSON content is invalid.
    """
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise SchemaLoaderError(f"Failed to parse JSON content: {str(e)}") from e


def load_schema_content(content: str, file_path: str) -> Dict[str, Any]:
    """
    Reads the content of a file and parses it based on its extension.
    
    Supports JSON and YAML files. Checks for file existence before reading.
    
    Args:
        content (str): The string content of the file to parse.
        file_path (str): The path to the file (used for extension detection).
        
    Returns:
        Dict[str, Any]: The raw parsed data from the file.
        
    Raises:
        SchemaLoaderError: If the file cannot be read or extension is unsupported.
    """
    extension = _get_file_extension(file_path)
    if extension == 'json':
        return _load_json_content(content)
    elif extension in ('yaml', 'yml'):
        return _load_yaml_content(content)
    else:
        raise SchemaLoaderError(
            f"Unsupported file format: {extension}. Supported formats are 'json', 'yaml', 'yml'."
        )


def validate_schema_payload(raw_data: Dict[str, Any]) -> SchemaDefinition:
    """
    Validates the raw schema data against the expected Pydantic structure.
    
    Args:
        raw_data (Dict[str, Any]): The dictionary loaded from the file.
        
    Returns:
        SchemaDefinition: A validated Pydantic model instance.
        
    Raises:
        SchemaLoaderError: If the data structure does not match the schema requirements.
    """
    try:
        validated = SchemaDefinition(**raw_data)
        return validated
    except ValidationError as e:
        raise SchemaLoaderError(
            f"Schema validation failed. Errors:\n" + "\n".join(str(err['msg']) for err in e.errors())
        ) from e


def load_and_validate_schema(file_path: str) -> SchemaDefinition:
    """
    Loads a schema file from disk and validates its contents.
    
    This is the primary entry point for retrieving a validated schema configuration.
    
    Args:
        file_path (str): The path to the JSON or YAML schema file.
        
    Returns:
        SchemaDefinition: A validated SchemaDefinition Pydantic model instance.
        
    Raises:
        SchemaLoaderError: If file read, parsing, or validation fails.
        FileNotFoundError: If the file does not exist at the specified path.
    """
    try:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Schema file not found: {file_path}")
        
        with open(file_path, 'r', encoding='utf-8') as f:
            raw_content = f.read()
        
        parsed_data = load_schema_content(raw_content, file_path)
        validated_schema = validate_schema_payload(parsed_data)
        
        return validated_schema
        
    except FileNotFoundError as e:
        raise e
    except SchemaLoaderError as e:
        raise e
    except IOError as e:
        raise SchemaLoaderError(f"Error reading file {file_path}: {str(e)}") from e


def get_endpoint_config(schema: SchemaDefinition, path: str, method: str) -> Optional[EndpointDefinition]:
    """
    Retrieves a specific endpoint configuration from a validated schema.
    
    Args:
        schema (SchemaDefinition): The validated schema object.
        path (str): The endpoint path to search for.
        method (str): The HTTP method to search for.
        
    Returns:
        Optional[EndpointDefinition]: The matching endpoint configuration or None.
    """
    try:
        endpoint_def = schema.endpoints.get(path)
        if endpoint_def:
            if endpoint_def.method.upper() == method.upper():
                return endpoint_def
        return None
    except KeyError:
        return None