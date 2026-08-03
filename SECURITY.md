# Security policy

Do not open a public issue for vulnerabilities that expose credentials, authentication bypasses, private data, or deployment secrets. Report them privately to the repository owner through the contact method listed on the GitHub profile.

Before reporting, include the affected version, reproduction steps, impact, and a minimal proof of concept. Never include real API keys or user data.

## Supported version

Only the latest release line is maintained. The current portfolio snapshot is v7.1.1.

## Deployment requirements

Use unique random JWT secrets and API-key pepper, HTTPS, secure cookies, explicit CORS origins, trusted host restrictions, a non-public PostgreSQL service, and a managed secret store. The development values in `.env.example` are not production credentials.
