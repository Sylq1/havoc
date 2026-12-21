# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.x (latest release) | Yes |
| Older builds | No |

## Reporting a vulnerability

Please report security problems **privately** through GitHub:

1. Open the repository's **Security** tab and choose **Report a vulnerability**
   (GitHub private vulnerability reporting), or create a draft security advisory.
2. Describe the problem, the affected version, and the steps to reproduce it. Do not
   include sensitive personal data or third-party audio files.
3. Please do not open a public issue for an unpatched vulnerability.

This project is maintained by volunteers; expect a first reply within about a week.

## Scope

Havoc is a local Windows desktop app. In scope:

- Code execution, privilege escalation or unsafe file handling in Havoc itself or its
  build scripts.
- Path traversal or unsafe archive handling in pack import/export.
- Accidental network requests, telemetry or secret leakage.
- Malicious content in a pull request or release artifact.

Out of scope:

- The VB-Cable driver (report issues to VB-Audio).
- The Vosk library or Vosk models (report issues to Alpha Cephei / the Vosk project).
- Windows SmartScreen warnings caused by the unsigned EXE.
- Audio you added yourself from untrusted sources.

## Good practices for users

- Download Havoc only from the official GitHub Releases page of this repository, and
  VB-Cable only from <https://vb-audio.com/Cable/>.
- Havoc needs no account, no API key and no internet connection to run. Never paste
  secrets into sound titles, packs or issues.
- Pack files (`.zip`) can contain arbitrary audio and JSON. Treat packs from other people
  like any other files from the internet.
- Do not share personal data (real names, email addresses, Windows paths, tokens) in bug
  reports.
