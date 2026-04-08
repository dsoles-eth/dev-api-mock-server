import json
import os
import sys
from unittest.mock import patch, MagicMock
import pytest

# Import the module under test
import schema_loader
from schema_loader import (
    SchemaLoaderError,
    SchemaDefinition,
    EndpointDefinition,
    MockResponseModel,
    load_schema_content,
    validate_schema_payload,
    load_and_validate_schema,
    get_endpoint_config,
)


@pytest.fixture
def valid_schema_dict():
    """Returns a valid raw schema dictionary."""
    return {
        "title": "Test API",
        "version": "1.0.0",
        "endpoints": {
            "/users": {
                "path": "/users",
                "method": "GET",
                "response": {
                    "status_code": 200,
                    "body": {"message": "Users"}
                }
            }
        }
    }


@pytest.fixture
def invalid_schema_dict():
    """Returns a schema dictionary missing required fields."""
    return {
        "title": "Test API",
        "version": "1.0.0",
        # Missing "endpoints"
    }


@pytest.fixture
def mock_file_handle():
    """Returns a mock file handle."""
    handle = MagicMock()
    handle.read.return_value = '{"title": "Test", "version": "1.0.0", "endpoints": {}}'
    return handle


class TestSchemaLoaderError:
    def test_schema_loader_error_instantiation(self):
        """Test basic instantiation of the exception."""
        err = SchemaLoaderError("Test error message")
        assert str(err) == "Test error message"
        assert isinstance(err, Exception)

    def test_schema_loader_error_with_nested_exception(self):
        """Test exception wrapping."""
        try:
            raise ValueError("Original error")
        except Exception as e:
            wrapped = SchemaLoaderError("New message")
            wrapped.__cause__ = e
            assert wrapped.__cause__ == e
            assert "New message" in str(wrapped)

    def test_schema_loader_error_raises_correct_type(self):
        """Test that the exception is raised correctly during logic."""
        with pytest.raises(SchemaLoaderError, match="Test message"):
            raise SchemaLoaderError("Test message")


class TestGetFileExtension:
    def test_get_file_extension_json(self):
        """Test extracting extension for .json file."""
        result = schema_loader._get_file_extension("path/to/api.json")
        assert result == "json"

    def test_get_file_extension_yaml_uppercase(self):
        """Test extracting extension for .YAML file."""
        result = schema_loader._get_file_extension("path/to/api.YAML")
        assert result == "yaml"

    def test_get_file_extension_no_dot(self):
        """Test handling files with no extension."""
        result = schema_loader._get_file_extension("path/to/api")
        assert result == ""

    def test_get_file_extension_yml(self):
        """Test extracting extension for .yml file."""
        result = schema_loader._get_file_extension("path/to/schema.yml")
        assert result == "yml"


class TestLoadJsonContent:
    def test_load_json_content_valid(self, valid_schema_dict):
        """Test loading valid JSON string."""
        json_str = json.dumps(valid_schema_dict)
        result = schema_loader._load_json_content(json_str)
        assert result == valid_schema_dict

    def test_load_json_content_invalid_json(self):
        """Test handling malformed JSON string."""
        with pytest.raises(SchemaLoaderError) as exc_info:
            schema_loader._load_json_content("{ invalid json }")
        assert "Failed to parse JSON content" in str(exc_info.value)

    def test_load_json_content_empty_string(self):
        """Test handling empty string."""
        with pytest.raises(SchemaLoaderError):
            schema_loader._load_json_content("")


class TestLoadYamlContent:
    def test_load_yaml_content_valid(self):
        """Test loading valid YAML string."""
        with patch('schema_loader.yaml') as mock_yaml:
            mock_yaml.safe_load.return_value = {"test": "data"}
            result = schema_loader._load_yaml_content("test: data")
            assert result == {"test": "data"}

    def test_load_yaml_content_parse_error(self):
        """Test handling invalid YAML syntax."""
        with patch('schema_loader.yaml') as mock_yaml:
            mock_yaml.safe_load.side_effect = schema_loader.yaml.YAMLError("YAML Error")
            with pytest.raises(SchemaLoaderError) as exc_info:
                schema_loader._load_yaml_content("invalid: yaml")
            assert "Failed to parse YAML content" in str(exc_info.value)

    def test_load_yaml_content_not_available(self):
        """Test handling case when YAML support is disabled."""
        with patch.object(schema_loader, 'YAML_AVAILABLE', False):
            with pytest.raises(RuntimeError) as exc_info:
                schema_loader._load_yaml_content("some yaml")
            assert "YAML parsing requested but" in str(exc_info.value)


class TestLoadSchemaContent:
    def test_load_schema_content_json(self, valid_schema_dict):
        """Test loading content from a JSON file."""
        with patch.object(schema_loader, '_load_json_content') as mock_load:
            mock_load.return_value = valid_schema_dict
            result = schema_loader.load_schema_content(
                json.dumps(valid_schema_dict), 
                "path/to/api.json"
            )
            assert result == valid_schema_dict
            mock_load.assert_called_once()

    def test_load_schema_content_yaml(self, valid_schema_dict):
        """Test loading content from a YAML file."""
        with patch.object(schema_loader, '_load_yaml_content') as mock_load:
            mock_load.return_value = valid_schema_dict
            result = schema_loader.load_schema_content(
                "yaml content",
                "path/to/schema.yml"
            )
            assert result == valid_schema_dict
            mock_load.assert_called_once()

    def test_load_schema_content_unsupported_extension(self):
        """Test handling unsupported file formats."""
        with pytest.raises(SchemaLoaderError) as exc_info:
            schema_loader.load_schema_content(
                "content",
                "path/to/file.xml"
            )
        assert "Unsupported file format" in str(exc_info.value)


class TestValidateSchemaPayload:
    def test_validate_schema_payload_valid(self, valid_schema_dict):
        """Test validation of a correctly structured payload."""
        validated = schema_loader.validate_schema_payload(valid_schema_dict)
        assert isinstance(validated, SchemaDefinition)
        assert validated.title == "Test API"

    def test_validate_schema_payload_missing_required_field(self, invalid_schema_dict):
        """Test validation when required field 'endpoints' is missing."""
        with pytest.raises(SchemaLoaderError) as exc_info:
            schema_loader.validate_schema_payload(invalid_schema_dict)
        assert "Schema validation failed" in str(exc_info.value)

    def test_validate_schema_payload_invalid_status_code(self, valid_schema_dict):
        """Test validation with invalid field values (status code out of range)."""
        invalid_payload = valid_schema_dict.copy()
        invalid_payload["endpoints"]["/users"]["response"]["status_code"] = 999
        with pytest.raises(SchemaLoaderError) as exc_info:
            schema_loader.validate_schema_payload(invalid_payload)
        assert "Schema validation failed" in str(exc_info.value)


class TestLoadAndValidateSchema:
    def test_load_and_validate_schema_file_exists(self, mock_file_handle):
        """Test successful loading of schema from disk."""
        with patch.object(schema_loader, 'os') as mock_os:
            mock_os.path.exists.return_value = True
            mock_os.path.dirname.return_value = "/path"
            with patch.object(schema_loader, 'open', mock_file_handle):
                result = schema_loader.load_and_validate_schema("/path/to/api.json")
                assert isinstance(result, SchemaDefinition)

    def test_load_and_validate_schema_file_not_found(self):
        """Test handling case where schema file does not exist."""
        with patch.object(schema_loader, 'os') as mock_os:
            mock_os.path.exists.return_value = False
            with pytest.raises(FileNotFoundError):
                schema_loader.load_and_validate_schema("/nonexistent/api.json")

    def test_load_and_validate_schema_read_error(self):
        """Test handling IOError during file reading."""
        with patch.object(schema_loader, 'os') as mock_os:
            mock_os.path.exists.return_value = True
            with patch.object(schema_loader, 'open', side_effect=IOError("Permission denied")):
                with pytest.raises(SchemaLoaderError) as exc_info:
                    schema_loader.load_and_validate_schema("/restricted/api.json")
                assert "Error reading file" in str(exc_info.value)


class TestGetEndpointConfig:
    def test_get_endpoint_config_found(self, valid_schema_dict):
        """Test retrieving an existing endpoint configuration."""
        schema = schema_loader.validate_schema_payload(valid_schema_dict)
        config = schema_loader.get_endpoint_config(schema, "/users", "GET")
        assert config is not None
        assert config.method == "GET"

    def test_get_endpoint_config_path_not_found(self, valid_schema_dict):
        """Test handling a request for a non-existent endpoint path."""
        schema = schema_loader.validate_schema_payload(valid_schema_dict)
        config = schema_loader.get_endpoint_config(schema, "/nonexistent", "GET")
        assert config is None

    def test_get_endpoint_config_method_mismatch(self, valid_schema_dict):
        """Test handling a request with the correct path but wrong method."""
        schema = schema_loader.validate_schema_payload(valid_schema_dict)
        config = schema_loader.get_endpoint_config(schema, "/users", "POST")
        assert config is None

    def test_get_endpoint_config_case_insensitive_method(self, valid_schema_dict):
        """Test that method comparison is case insensitive."""
        schema = schema_loader.validate_schema_payload(valid_schema_dict)
        config = schema_loader.get_endpoint_config(schema, "/users", "get")
        assert config is not None


class TestPydanticModels:
    def test_endpoint_definition_method_validation(self):
        """Test EndpointDefinition validation of valid methods."""
        ep = EndpointDefinition(
            path="/test",
            method="POST"
        )
        assert ep.method == "POST"

    def test_endpoint_definition_invalid_method(self):
        """Test EndpointDefinition validation rejects invalid methods."""
        with pytest.raises(Exception):
            EndpointDefinition(
                path="/test",
                method="CONNECT"
            )

    def test_mock_response_model_status_code_bounds(self):
        """Test MockResponseModel validation of status code range."""
        with pytest.raises(Exception):
            MockResponseModel(status_code=600, body={})