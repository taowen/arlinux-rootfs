# GitHub installer downloads

OpenCode uses its own official desktop update feed. See the
[Guest Tools build guide](BUILD.md#arlinux-guest-tools) for installer selection
and verification. The GitHub routing below applies to products such as Bionic
Wine and Windows installers that are distributed through GitHub Releases.

The host writes `/etc/arlinux-steam-language` for every prepared instance, even
when Steam is not installed. Only `zh` enables SteamCommunity302 GitHub routes;
other languages retain direct requests. Routes preserve the original HTTPS host,
SNI and certificate checks. Final artifacts must match their manifest SHA-256.

Release metadata queries also use these routes: direct and four accelerated
requests run concurrently with a 5-second curl limit and a 6-second process
limit. A response must identify the requested asset and match its digest when
GitHub supplies one. A failed lookup falls back to the original release URL.

Asset routes are compared with parallel full-response transfers bounded to four
seconds (five-second process timeout). Range responses can use different CDN
caches and overstate the speed of the actual installer; small bursts also favor
a quick handshake over sustained throughput. The original release URL is probed only after the selected API
asset routes fail, avoiding an unused second round of startup probes. Direct
access remains a candidate because acceleration availability varies by network.

When a probe exceeds 64 KiB/s, its download connection must sustain at least a
quarter of that rate (capped at 256 KiB/s) over 15 seconds. Otherwise curl stops
and the downloader resumes on a new connection, then the next route. Disable
curl's internal retries for these adaptive attempts so they cannot multiply the
low-speed wait; the downloader owns the retry. An unrestricted direct attempt
remains last in case every probe was optimistic. Final SHA-256 verification still
applies to the resumed file.

Run `python3 tests/test-github-routes.py` and `python3 tests/test-download-cdn.py`
for language gating, metadata validation, lazy fallback, route ranking, checksum
validation and interrupted-download coverage. Real speed measurements must use
the target device's network; a workstation and phone can select different routes.
