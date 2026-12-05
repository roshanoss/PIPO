import os
from unittest.mock import MagicMock, patch

os.environ["ARCHIL_API_KEY"] = "key-test"
os.environ["ARCHIL_REGION"] = "aws-us-east-1"

from backend.core.archil_client import connect


def test_connect_sends_the_env_key_as_a_bearer_token():
    os.environ["ARCHIL_API_KEY"] = "key-test"
    os.environ["ARCHIL_REGION"] = "aws-us-east-1"
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"success": True, "data": [{"id": "dsk-1"}]}
    with patch("backend.core.archil_client.httpx.get", return_value=response) as get:
        result = connect()
    assert result == {"connected": True, "region": "aws-us-east-1", "diskCount": 1}
    headers = get.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer key-test"
    assert "key-test" not in str(result)


def test_env_file_supplies_the_key_when_the_shell_does_not(tmp_path):
    from backend.core.envfile import env_value

    os.environ.pop("ARCHIL_API_KEY", None)
    (tmp_path / ".ENV").write_text('ARCHIL_API_KEY="key-from-dotenv-file"\n', encoding="utf-8")
    try:
        assert env_value("ARCHIL_API_KEY", root=tmp_path) == "key-from-dotenv-file"
    finally:
        os.environ.pop("ARCHIL_API_KEY", None)


def test_connect_reports_a_missing_key():
    os.environ["ARCHIL_API_KEY"] = ""
    try:
        result = connect()
    finally:
        os.environ["ARCHIL_API_KEY"] = "key-test"
    assert result["connected"] is False
    assert result["reason"] == "ARCHIL_API_KEY is not set"
