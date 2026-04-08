# Dev API Mock Server

[![Python Version](https://img.shields.io/badge/Python-3.8%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![GitHub Stars](https://img.shields.io/github/stars/dev-ecosystem/dev-api-mock-server?style=social)](https://github.com/dev-ecosystem/dev-api-mock-server)

A lightweight CLI utility designed to spin up local mock servers instantly based on schema definitions. Built for rapid frontend testing, **Dev API Mock Server** allows developers to simulate backend endpoints, response structures, and network conditions without requiring the actual backend to be complete.

## Features

*   **Schema-Driven Routing**: Define your API endpoints using simple JSON or YAML files to automatically generate server routes.
*   **Latency Simulation**: Inject artificial network delays to realistically test loading states and timeout behaviors.
*   **Error Injection**: Toggle random HTTP errors (400, 500) to validate frontend error handling logic and resilience.
*   **Request Logging**: Automatically capture all incoming mock requests to a local file for debugging interaction flows.
*   **CLI Configurable**: Fine-tune server ports, mock file paths, and behaviors directly from the command line using Click.
*   **FastAPI Powered**: Built on top of FastAPI and Uvicorn for high performance and ASGI compatibility.

## Installation

Ensure you have Python 3.8 or higher installed. You can install the package via PyPI:

```bash
pip install dev-api-mock-server
```

## Quick Start

1.  **Create a Schema File**: Create a `schema.json` file defining your API.

    ```json
    {
      "/api/users": {
        "get": {
          "status": 200,
          "response": { "users": [], "total": 0 }
        }
      },
      "/api/login": {
        "post": {
          "status": 200,
          "response": { "token": "fake-jwt-token" }
        }
      }
    }
    ```

2.  **Launch the Server**: Run the CLI command pointing to your schema.

    ```bash
    dev-api-mock-server --schema ./schema.json --port 8000
    ```

3.  **Test the Endpoint**: Use `curl` or your frontend application.

    ```bash
    curl http://localhost:8000/api/users
    ```

## Usage

The CLI provides several flags to customize the mock server behavior.

| Flag | Description | Default |
| :--- | :--- | :--- |
| `--schema` | Path to the schema definition file (JSON/YAML). | Required |
| `--port` | Port number to host the mock server. | `8000` |
| `--latency` | Simulated delay in seconds before responding. | `0` |
| `--error-rate` | Probability of a 500 error appearing (0.0 - 1.0). | `0.0` |
| `--log-file` | Custom path for the request log file. | `mock_requests.log` |
| `--help` | Show available options and exit. | |

### Advanced Usage Examples

**Simulate slow network responses:**
```bash
dev-api-mock-server --schema ./schema.json --latency 2.5
```

**Test error handling logic:**
```bash
dev-api-mock-server --schema ./schema.json --error-rate 0.2
```

**Custom logging location:**
```bash
dev-api-mock-server --schema ./schema.json --log-file ./logs/server.log --port 9000
```

## Architecture

The project is modular and built using the following components:

*   **CLI Parser**: Handles command-line argument parsing for server configuration and mock file paths using `click`.
*   **Schema Loader**: Reads and validates JSON or YAML definitions describing endpoint paths and response structures using `pydantic`.
*   **Server Handler**: Initializes a lightweight HTTP server that exposes routes matching the defined mock schema using `fastapi` and `uvicorn`.
*   **Response Mapper**: Maps incoming HTTP requests to predefined response templates based on HTTP method and path.
*   **Latency Simulator**: Optionally injects artificial network delays to simulate real-world API response times for testing.
*   **Error Injector**: Allows users to toggle random HTTP error responses (400, 500) to test error handling in the frontend.
*   **Request Logger**: Captures all incoming mock requests to a local log file for debugging frontend interaction flows.

## Contributing

Contributions are welcome! Please follow these steps:

1.  Fork the repository.
2.  Create a feature branch (`git checkout -b feature/amazing-feature`).
3.  Commit your changes (`git commit -m 'Add some amazing feature'`).
4.  Push to the branch (`git push origin feature/amazing-feature`).
5.  Open a Pull Request.

Please ensure your code adheres to the existing style guide and includes tests for any new functionality.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for more details.