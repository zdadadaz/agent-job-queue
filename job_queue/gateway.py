"""OpenClaw Gateway HTTP client."""
import requests
import time
from typing import Optional, Dict, Any

from . import config


class GatewayError(Exception):
    def __init__(self, message: str, status_code: int = None):
        super().__init__(message)
        self.status_code = status_code


class GatewayClient:
    def __init__(self, url: str = None, token: str = None):
        self.url = url or config.GATEWAY_URL
        self.token = token or config.GATEWAY_TOKEN
        self.session = requests.Session()
        if self.token:
            self.session.headers.update({"Authorization": f"Bearer {self.token}"})

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        """Make an HTTP request to the gateway."""
        url = f"{self.url}{path}"
        resp = self.session.request(method, url, **kwargs)
        return resp

    def send_message(self, channel: str, message: str, account_id: str = "code-dev") -> Dict[str, Any]:
        """Send a message to a Slack channel via the message tool."""
        payload = {
            "name": "message",
            "input": {
                "action": "send",
                "channel": "slack",
                "target": channel,
                "message": message,
                "accountId": account_id,
            }
        }
        resp = self._request("POST", "/tools/invoke", json=payload)
        if resp.status_code == 429:
            raise GatewayError("Rate limited", 429)
        if resp.status_code != 200:
            raise GatewayError(f"Gateway error: {resp.status_code} {resp.text}", resp.status_code)
        return resp.json()

    def sessions_send(self, session_key: str, message: str) -> Dict[str, Any]:
        """Send a message to an agent session via sessions_send tool."""
        payload = {
            "name": "sessions_send",
            "input": {
                "sessionKey": session_key,
                "message": message,
            }
        }
        resp = self._request("POST", "/tools/invoke", json=payload)
        if resp.status_code == 429:
            raise GatewayError("Rate limited", 429)
        if resp.status_code == 403:
            raise GatewayError("Forbidden - sessions_send not allowed in config", 403)
        if resp.status_code != 200:
            raise GatewayError(f"Gateway error: {resp.status_code} {resp.text}", resp.status_code)
        return resp.json()

    def get_agent_session_status(self, session_key: str) -> Optional[str]:
        """Check if an agent session is idle or busy."""
        # This would need a gateway API endpoint
        # For now, rely on local agent_status table
        return None
