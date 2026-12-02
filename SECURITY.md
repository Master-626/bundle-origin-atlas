# Local data boundary

The local CLI and browser run as your user. Use a private workspace on a trusted machine; assume the original JAR bytes, strings, keys, decisions and exported evidence can contain confidential information. Do not commit that directory. Review exports before sharing. No telemetry, external font, cloud lookup or Java class loading is part of the product.

Only loopback HTTP is supported. Do not reverse-proxy it, run it as a service for multiple users, or treat the local HTTP session as identity verification. Close it after a review. Read-only origins and input bounds are not a sandbox for other local processes. Unsupported bundle semantics must be tested in the real, separately trusted application. For reports, use a minimal generated archive and omit proprietary translations and local paths.
