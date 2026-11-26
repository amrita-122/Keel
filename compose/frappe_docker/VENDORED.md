# Vendored from frappe_docker v4.2.0

Unmodified copies from https://github.com/frappe/frappe_docker at tag `v4.2.0` (MIT License,
Copyright (c) 2017 Frappe Technologies Pvt. Ltd.). Copied 2026-11-25. Do not edit these files. Put Keel's changes in
`../keel-arm64.yaml` or a bench-specific override, so an upgrade is just a re-copy.

| File | sha256 |
|---|---|
| compose.yaml | 23639b9216b99956ca77943fd94e98ab8500acc0e0b4693af3e542b1cdcd3016 |
| overrides/compose.mariadb.yaml | 854dc2ffc13c4b2cd406316aca5e08da6f6c1cc88e0ff48f3dfababe154996d2 |
| overrides/compose.noproxy.yaml | 076e119afc713a535ce7b29f9cffca938f94347c6189195eecdfbe2bda2f5959 |
| overrides/compose.redis.yaml | ee757a39ca74e3a56409b4b2c0b22e66877c824aa1c9b4ddcb100300ba2a671b |

Note: `compose.yaml` sets `platform: linux/amd64` on every ERPNext service. `../keel-arm64.yaml` overrides that
to `linux/arm64` so the published arm64 images run natively on Apple Silicon (stage1-findings row 19).
