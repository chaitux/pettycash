"""Print fresh secrets as .env lines: `python -m agentorch.tokens.keys >> .env`."""

import secrets

from agentorch.tokens.service import new_private_hex

if __name__ == "__main__":
    print(f"AO_TOKEN_PRIVATE_KEY={new_private_hex()}")
    print(f"AO_DEV_JWT_SECRET={secrets.token_hex(32)}")
