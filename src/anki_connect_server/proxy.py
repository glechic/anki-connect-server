
import os
import logging
import httpx

from dotenv import load_dotenv
from fastmcp import FastMCP
from fastmcp.server.auth import OAuthProxy
from fastmcp.server.auth.providers.github import GitHubTokenVerifier

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("anki-oauth")

ALLOWED_USER = os.environ["GITHUB_ALLOWED_USER"].strip().lower()
PUBLIC_URL = os.environ["PUBLIC_URL"]
UPSTREAM_URL = os.environ["UPSTREAM_MCP_URL"]

if not ALLOWED_USER:
    raise RuntimeError("GITHUB_ALLOWED_USER is required")


# Only allow the configured GitHub account
class PersonalGitHubVerifier(GitHubTokenVerifier):

    async def verify_token(self, token: str):
        verified = await super().verify_token(token)

        if verified is None:
            return None

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    "https://api.github.com/user",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/vnd.github+json",
                    },
                )

                response.raise_for_status()

                username = response.json().get("login", "").lower()

                if username != ALLOWED_USER:
                    logger.warning("GitHub account denied")
                    return None

                logger.info("GitHub account authorized")
                return verified

        except Exception:
            logger.warning("GitHub verification failed")
            return None


# Configure OAuth authentication
auth = OAuthProxy(
    upstream_authorization_endpoint=(
        "https://github.com/login/oauth/authorize"
    ),
    upstream_token_endpoint=(
        "https://github.com/login/oauth/access_token"
    ),
    upstream_client_id=os.environ["GITHUB_CLIENT_ID"],
    upstream_client_secret=os.environ["GITHUB_CLIENT_SECRET"],
    token_verifier=PersonalGitHubVerifier(
        required_scopes=["read:user"]
    ),
    base_url=PUBLIC_URL,
)


# Connect to existing Anki MCP server
proxy = FastMCP.as_proxy(
    UPSTREAM_URL,
    name="Anki Personal MCP",
    auth=auth,
)


# Start local OAuth-protected MCP server
if __name__ == "__main__":
    proxy.run(
        transport="http",
        host="127.0.0.1",
        port=8767,
        path="/mcp",
    )
