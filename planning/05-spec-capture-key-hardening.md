# Spec: capture key hardening (roadmap step 11 open item, build log #156-#159)

User, 2026-12-01: "if the quotes are stored encrypted, the agents will have to go way out of their way to hack that, right? Why do you think they will even know about it. Can't we make the system they access just an endpoint on the server system, completely hiding any implementation detail from them about the entire system?" Approved three cheap fixes ("Yes"), and: "we can have agent prompting suggesting sandboxing as an option and the responsibility of the implementer of this system, not within the scope of features provided but would be compatible if used".

This raises the bar. It is not airtight: the agents run as the same OS user as the client that captures, so anything the client can do, a determined agent can repeat. Isolation (sandbox, container, separate OS user) is the implementer's job (section 4).

## 1. Agents see only their own commands (#156)
- Planner / worker briefs, role guidance, session injections for planner/worker, and every error an agent's command can print name only `planning ...` commands an agent runs. None names the capture key, the client home, its files, env variables, config paths, the database, server internals or RUNNING.md.
- Capture not set up -> the agent sees: "evidence capture is not set up on this machine; tell the operator" (no command, no path).
- Test: a scan of the rendered planner and worker briefs, planner/worker guidance and planner/worker injections for a list of internal words.

## 2. The capture key is stored out of the way, never as a plain file (#157)
`client_credentials` keeps `ClientCredentialsInterface` (`read_quote_key`, `write_quote_key`). Implementations:
- `KeyringClientCredentials(keyring_backend, account)`: the OS keyring through Python `keyring` (Linux: Secret Service / KWallet over D-Bus). Service `planning-system-capture`; account = `quote-key:<client home, resolved>` so two installs don't collide.
- `SealedFileClientCredentials(directory, secret)`: Fernet-encrypted (`cryptography`) file `capture-key.sealed` (mode 0600) in the client home; the Fernet key is derived (SHA-256) from `PLANNING_CAPTURE_SECRET`, a value the operator sets in the client's environment. The file alone reveals nothing.
- `UnavailableClientCredentials`: reads None; writing raises Invalid telling the operator the two ways to set storage up.
- `client_credentials_for(home, environment)` picks: a usable keyring (importable, backend priority > 0, not a `keyrings.alt` plaintext / fail backend) -> keyring; else `PLANNING_CAPTURE_SECRET` set -> sealed file; else unavailable.
- The plain `quote_key` file is gone.

## 3. Capture endpoints accept only the client's signed request format (#158)
- Shared `planning_system.capture_signing`: `sign(token, method, path, body, now, nonce) -> headers` and `CaptureRequestVerifier.verify(token, method, path, body, headers)`.
- Headers `X-Capture-Timestamp` (unix seconds), `X-Capture-Nonce` (32 hex), `X-Capture-Signature` = hex HMAC-SHA256(key = the bearer token, msg = `METHOD\nPATH\nTIMESTAMP\nNONCE\nsha256(body) hex`).
- Server: `POST /references/user-exchange` and `POST /references/captured` refuse (403) a request without the headers, with a bad signature, a timestamp more than 120 s off, or a nonce already seen (in-memory per server process, kept for the window).
- api_client signs exactly these two calls.
- Limits: anyone holding the key and knowing the scheme can sign; the nonce memory is per process and lost on restart (a replay still needs a fresh timestamp).

## 4. Sandboxing is the implementer's responsibility (#159)
- RUNNING.md (operator-facing): short section saying isolating agents (Claude Code sandbox, containers, a separate OS user) is the implementer's responsibility, not a feature of this system, compatible with it, and recommended.
- Agent prompting (interpretation): a session injection for the `admin` agent type only (the operator's setup / admin agent), suggesting sandboxing as an option and the implementer's responsibility. Planner and worker prompts don't get it (it would point them at internals).
