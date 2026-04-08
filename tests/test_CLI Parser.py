import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path
from click.testing import CliRunner
from pydantic import ValidationError
import click

from cli_parser import MockServerConfig, parse_config, cli, start


@pytest.fixture
def runner():
    """Fixture for CLI test runner."""
    return CliRunner()


@pytest.fixture
def valid_mock_file(tmp_path):
    """Fixture providing a valid mock file path."""
    file = tmp_path / "mocks.json"
    file.touch()
    return str(file)


class TestMockServerConfig:
    """Tests for MockServerConfig class."""

    def test_default_values(self):
        """Test that default values are set correctly."""
        config = MockServerConfig()
        assert config.host == "127.0.0.1"
        assert config.port == 8000
        assert config.reload is False
        assert config.mock_file == Path("mocks.json")

    def test_custom_values(self, valid_mock_file):
        """Test configuration with custom values."""
        config = MockServerConfig(
            host="0.0.0.0",
            port=3000,
            mock_file=Path(valid_mock_file),
            reload=True
        )
        assert config.host == "0.0.0.0"
        assert config.port == 3000
        assert config.mock_file == Path(valid_mock_file)
        assert config.reload is True

    def test_to_dict(self):
        """Test conversion to dictionary."""
        config = MockServerConfig(port=9000)
        result = config.to_dict()
        assert isinstance(result, dict)
        assert result["port"] == 9000
        assert result["host"] == "127.0.0.1"

    def test_port_validation_valid(self):
        """Test port validation with valid range."""
        for port in [1, 8000, 65535]:
            config = MockServerConfig(port=port)
            assert config.port == port

    def test_port_validation_invalid_low(self):
        """Test port validation rejects port below minimum."""
        with pytest.raises(ValidationError):
            MockServerConfig(port=0)

    def test_port_validation_invalid_high(self):
        """Test port validation rejects port above maximum."""
        with pytest.raises(ValidationError):
            MockServerConfig(port=65536)


class TestMockServerConfigMockFileValidation:
    """Tests for mock_file path validation."""

    def test_valid_existing_file(self, valid_mock_file):
        """Test validation with existing file."""
        config = MockServerConfig(mock_file=Path(valid_mock_file))
        assert config.mock_file == Path(valid_mock_file)

    def test_invalid_non_existing_file(self, tmp_path):
        """Test validation rejects non-existing file."""
        with pytest.raises(ValidationError) as exc_info:
            MockServerConfig(mock_file=Path(tmp_path / "nonexistent.json"))
        assert "Mock file does not exist" in str(exc_info.value)

    def test_invalid_path_is_directory(self, tmp_path):
        """Test validation rejects directory path."""
        with pytest.raises(ValidationError):
            MockServerConfig(mock_file=Path(tmp_path))


class TestParseConfig:
    """Tests for parse_config function."""

    def test_parse_config_with_all_parameters(self, valid_mock_file):
        """Test config parsing with all parameters provided."""
        config = parse_config(
            host="127.0.0.1",
            port=8000,
            mock_file=valid_mock_file
        )
        assert isinstance(config, MockServerConfig)
        assert config.host == "127.0.0.1"
        assert config.port == 8000

    def test_parse_config_with_defaults(self):
        """Test config parsing with None values uses defaults."""
        with patch("cli_parser.Path") as mock_path:
            mock_path.return_value = Path("mocks.json")
            config = parse_config(host=None, port=None, mock_file=None)
            assert config.host == "127.0.0.1"
            assert config.port == 8000

    def test_parse_config_validation_error(self, tmp_path):
        """Test that validation errors are converted to ClickException."""
        with pytest.raises(click.ClickException):
            parse_config(
                host="127.0.0.1",
                port=8000,
                mock_file=str(tmp_path / "nonexistent.json")
            )

    def test_parse_config_invalid_port(self):
        """Test that invalid port raises ClickException."""
        with pytest.raises(click.ClickException):
            parse_config(host="127.0.0.1", port=0, mock_file="mocks.json")

    def test_parse_config_custom_port(self):
        """Test config with custom port value."""
        with patch("cli_parser.Path") as mock_path:
            mock_path.return_value = Path("custom.json")
            config = parse_config(host="127.0.0.1", port=5000, mock_file="custom.json")
            assert config.port == 5000


class TestCLIStructure:
    """Tests for CLI command structure."""

    def test_cli_exists(self):
        """Test that CLI group exists."""
        assert callable(cli)
        assert isinstance(cli, click.Group)

    def test_cli_version_option(self):
        """Test that version option exists."""
        result = CliRunner().invoke(cli, ["--version"])
        assert result.exit_code == 0
        assert "0.1.0" in result.output

    def test_start_command_exists(self):
        """Test that start command exists."""
        assert "start" in cli.commands


class TestStartCommand:
    """Tests for start CLI command."""

    def test_start_command_success(self, runner, valid_mock_file):
        """Test successful start command execution."""
        result = runner.invoke(start, ["--mock-file", valid_mock_file])
        assert result.exit_code == 0
        assert "Starting server" in result.output
        assert "mocks.json" in result.output

    def test_start_command_all_parameters(self, runner, valid_mock_file):
        """Test start command with all CLI parameters."""
        result = runner.invoke(
            start,
            [
                "--host", "0.0.0.0",
                "--port", "9000",
                "--mock-file", valid_mock_file,
                "--reload"
            ]
        )
        assert result.exit_code == 0
        assert "0.0.0.0:9000" in result.output
        assert "Reload enabled: True" in result.output

    def test_start_command_validation_failure(self, runner, tmp_path):
        """Test start command with invalid configuration."""
        result = runner.invoke(
            start,
            ["--mock-file", str(tmp_path / "nonexistent.json")]
        )
        assert result.exit_code == 1
        assert "Invalid configuration provided" in result.output or "Server startup failed" in result.output

    def test_start_command_custom_port_out_of_range(self, runner):
        """Test start command with port out of valid range."""
        result = runner.invoke(start, ["--port", 70000])
        assert result.exit_code == 1

    def test_start_command_default_values(self, runner, valid_mock_file):
        """Test start command uses default values."""
        result = runner.invoke(
            start,
            ["--mock-file", valid_mock_file]
        )
        assert result.exit_code == 0
        assert "127.0.0.1" in result.output
        assert "8000" in result.output


class TestMocking:
    """Tests using mocked external dependencies."""

    @patch("cli_parser.Path")
    def test_parse_config_with_mocked_path(self, mock_path):
        """Test parse_config with mocked Path behavior."""
        mock_path.return_value.exists.return_value = True
        mock_path.return_value = Path("mocks.json")
        
        config = parse_config(host="test", port=9999, mock_file="mocks.json")
        assert config.host == "test"
        assert config.port == 9999

    @patch("cli_parser.MockServerConfig")
    @patch("cli_parser.Path")
    def test_parse_config_validation_exception(self, mock_path, mock_config_class):
        """Test parse_config when Config raises ValidationError."""
        mock_path.return_value = Path("mocks.json")
        mock_config_class.side_effect = ValidationError("Test error", [])
        
        with pytest.raises(click.ClickException):
            parse_config(host="test", port=8000, mock_file="mocks.json")

    @patch("click.echo")
    def test_start_command_exception_handling(self, mock_echo, runner, valid_mock_file):
        """Test start command exception handling."""
        with patch("cli_parser.parse_config") as mock_parse:
            mock_parse.side_effect = SystemExit(1)
            result = runner.invoke(start, ["--mock-file", valid_mock_file])
            assert result.exit_code == 1
            assert mock_echo.called


class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    def test_port_boundary_minimum(self):
        """Test port at minimum boundary."""
        config = MockServerConfig(port=1)
        assert config.port == 1

    def test_port_boundary_maximum(self):
        """Test port at maximum boundary."""
        config = MockServerConfig(port=65535)
        assert config.port == 65535

    def test_port_boundary_just_below_minimum(self):
        """Test port just below minimum boundary."""
        with pytest.raises(ValidationError):
            MockServerConfig(port=0)

    def test_port_boundary_just_above_maximum(self):
        """Test port just above maximum boundary."""
        with pytest.raises(ValidationError):
            MockServerConfig(port=65536)


class TestReloadOption:
    """Tests for reload CLI option."""

    def test_reload_enabled(self, runner, valid_mock_file):
        """Test reload option enabled."""
        result = runner.invoke(
            start,
            ["--mock-file", valid_mock_file, "--reload"]
        )
        assert result.exit_code == 0
        assert "Reload enabled: True" in result.output

    def test_reload_disabled(self, runner, valid_mock_file):
        """Test reload option disabled explicitly."""
        result = runner.invoke(
            start,
            ["--mock-file", valid_mock_file, "--no-reload"]
        )
        assert result.exit_code == 0
        assert "Reload enabled: False" in result.output

    def test_reload_default(self, runner, valid_mock_file):
        """Test reload default value."""
        result = runner.invoke(
            start,
            ["--mock-file", valid_mock_file]
        )
        assert result.exit_code == 0
        assert "Reload enabled: False" in result.output