# Signing key folder

Create `secure_boot_signing_key.pem` (the Secure Boot signing key) in this folder.

- How to create it is in step 2 of `docs/LOCKING.md`.
- Only firmware signed with this key boots on a locked judge chip. If the key is lost, that board can never be updated again.
- If the key leaks, anyone can make firmware for the judge chip. Do not put it on GitHub, in a messenger or on a shared drive.
- Keeping copies on two USB sticks stored in different places is recommended.
