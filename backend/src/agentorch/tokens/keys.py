"""Print fresh secrets as .env lines.

    python -m agentorch.tokens.keys >> .env          # app keys
    python -m agentorch.tokens.keys --obs >> .env    # self-hosted Langfuse stack (make up-obs)
"""

import base64
import secrets
import sys

from agentorch.tokens.service import new_private_hex


def obs_lines() -> list[str]:
    public, secret = f"pk-lf-{secrets.token_hex(16)}", f"sk-lf-{secrets.token_hex(16)}"
    auth = base64.b64encode(f"{public}:{secret}".encode()).decode()
    return [
        f"LANGFUSE_PUBLIC_KEY={public}",
        f"LANGFUSE_SECRET_KEY={secret}",
        f"LANGFUSE_OTLP_AUTH={auth}",
        f"LANGFUSE_SALT={secrets.token_hex(16)}",
        f"LANGFUSE_ENCRYPTION_KEY={secrets.token_hex(32)}",
        f"LANGFUSE_NEXTAUTH_SECRET={secrets.token_hex(32)}",
        f"LANGFUSE_ADMIN_PASSWORD={secrets.token_urlsafe(18)}",
        f"LANGFUSE_DB_PASSWORD={secrets.token_hex(16)}",
        f"CLICKHOUSE_PASSWORD={secrets.token_hex(16)}",
        f"MINIO_PASSWORD={secrets.token_hex(16)}",
        f"GRAFANA_ADMIN_PASSWORD={secrets.token_urlsafe(18)}",
    ]


if __name__ == "__main__":
    if "--obs" in sys.argv:
        print("\n".join(obs_lines()))
    else:
        print(f"AO_TOKEN_PRIVATE_KEY={new_private_hex()}")
        print(f"AO_DEV_JWT_SECRET={secrets.token_hex(32)}")
