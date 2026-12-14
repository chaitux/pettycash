# ADR 0004 - Token format: Biscuit

Status: accepted (2026-12-14)

## Context
We need tokens where each hop can append restrictions offline, nobody can remove a restriction, and a
verifier checks the whole chain with a public key.

## Options
1. **JWT per hop, re-issued by an authorization server.** Familiar, but every hop needs a server call,
   and "narrower than parent" must be checked by custom code comparing claim sets. RFC 8693 token
   exchange records actors but does not enforce attenuation
   ([IETF draft discussion](https://www.ietf.org/archive/id/draft-asor-wimse-agent-delegation-chain-01.html)).
2. **Custom chain of Ed25519-signed JSON blocks.** Small, but it is home-made crypto and policy logic.
3. **Macaroons.** Offline attenuation, but HMAC: every verifier holds the minting secret.
4. **Biscuit** ([biscuit-python](https://github.com/eclipse-biscuit/biscuit-python), Apache-2.0).
   Public-key signed blocks; appended blocks can only add checks; Datalog checks express caveats like
   `amount <= 500` and payee allowlists directly.

## Decision
Biscuit. Attenuation is guaranteed by the format rather than by our code, verification needs only the
public key, and the caveats we need are one Datalog line each. A spike on 2026-12-14 with
biscuit-python 0.4.0 confirmed append + authorize behaviour on Python 3.12 (macOS arm64; Linux wheels
published).

## Consequences
- Caveat values (payees, amounts) are computed by deterministic delegation code from trusted data
  (task request, vendor master). The LLM never writes a caveat and never sees a token.
- Spend cap needs a fact the token cannot hold (`spent`), supplied by the authorizer from the DB.
- Team must learn a little Datalog; all policy strings live in one module with tests.
- biscuit-python is pre-1.0; pin the version and keep the token code behind one small module.
