# Vendored static asset

`htmx.min.js` is htmx 2.0.4, vendored so the demo has no external CDN dependency.

- Source: https://unpkg.com/htmx.org@2.0.4/dist/htmx.min.js
- License: Zero-Clause BSD (0BSD), see https://unpkg.com/htmx.org@2.0.4/LICENSE
- SHA-256: `e209dda5c8235479f3166defc7750e1dbcd5a5c1808b7792fc2e6733768fb447`
- Size: 50,917 bytes

The page works without JavaScript: filters are plain links with a `status` query parameter.
HTMX only upgrades them to partial refreshes of `#obligations`.
