# Changelog

## [1.6.0](https://github.com/burakkaygusuz/skills/compare/v1.5.2...v1.6.0) (2027-01-02)


### Features

* **skills:** simplify the skills and add Claude Code agents ([#25](https://github.com/burakkaygusuz/skills/issues/25)) ([28a2bd3](https://github.com/burakkaygusuz/skills/commit/28a2bd3c090cb86364bfd0634ddf7e0c161c0349))

## [1.5.2](https://github.com/burakkaygusuz/skills/compare/v1.5.1...v1.5.2) (2027-01-01)


### Bug Fixes

* **spec-relay:** stop every process after a signal ([#23](https://github.com/burakkaygusuz/skills/issues/23)) ([9f57c4d](https://github.com/burakkaygusuz/skills/commit/9f57c4d04a543985adbd691e4e6e1417fc5732a6))

## [1.5.1](https://github.com/burakkaygusuz/skills/compare/v1.5.0...v1.5.1) (2027-01-01)


### Bug Fixes

* **skills:** state requirements and stop leftover processes ([#21](https://github.com/burakkaygusuz/skills/issues/21)) ([7bac1db](https://github.com/burakkaygusuz/skills/commit/7bac1dbbd1975bc4d3898edb5943faa2f523e08d))

## [1.5.0](https://github.com/burakkaygusuz/skills/compare/v1.4.0...v1.5.0) (2027-01-01)


### Features

* **skills:** enforce skill rules with scripts and clarify the text ([#18](https://github.com/burakkaygusuz/skills/issues/18)) ([742a19d](https://github.com/burakkaygusuz/skills/commit/742a19d106f87ad5b5b43db5ef91faf880d0b932))

## [1.4.0](https://github.com/burakkaygusuz/skills/compare/v1.3.1...v1.4.0) (2026-12-27)


### Features

* **skills:** add persistent-agent skill and repo guardrails ([#16](https://github.com/burakkaygusuz/skills/issues/16)) ([bed85d0](https://github.com/burakkaygusuz/skills/commit/bed85d0443577400467ab96fd4f6d35d2f9de26f))

## [1.3.1](https://github.com/burakkaygusuz/skills/compare/v1.3.0...v1.3.1) (2026-12-26)


### Performance Improvements

* **checks:** run independent commands at the same time ([#13](https://github.com/burakkaygusuz/skills/issues/13)) ([6ab5cc0](https://github.com/burakkaygusuz/skills/commit/6ab5cc0475729ab543005e25a2adc512f3074ee5))

## [1.3.0](https://github.com/burakkaygusuz/skills/compare/v1.2.0...v1.3.0) (2026-12-24)


### Features

* **skills:** replace agent text with checks and scripts ([#10](https://github.com/burakkaygusuz/skills/issues/10)) ([f718131](https://github.com/burakkaygusuz/skills/commit/f718131d09f62141f502506cbf34174e9d95afd8))


### Performance Improvements

* **checks:** speed up the checks and merge the eval tools ([#12](https://github.com/burakkaygusuz/skills/issues/12)) ([87c855c](https://github.com/burakkaygusuz/skills/commit/87c855c39c44fef191dd93217c2c0ca9550b4fb9))

## [1.2.0](https://github.com/burakkaygusuz/skills/compare/v1.1.0...v1.2.0) (2026-12-16)


### Features

* **skills:** harden audit boundaries, descriptions, and CI validation ([#6](https://github.com/burakkaygusuz/skills/issues/6)) ([ba9e08d](https://github.com/burakkaygusuz/skills/commit/ba9e08d7ef6a09584d9be949a97cf893f5fd1a1d))

## [1.1.0](https://github.com/burakkaygusuz/skills/compare/v1.0.0...v1.1.0) (2026-12-15)


### Features

* **loop-engineering:** enforce deterministic checks and extract CI skill validator ([1d9ade2](https://github.com/burakkaygusuz/skills/commit/1d9ade2f3a05705833350f0450b27786c3f98a39))
* **loop-engineering:** enforce deterministic checks for recurring issues ([5ee995e](https://github.com/burakkaygusuz/skills/commit/5ee995e2557dd1b70ed95e10cbea8a6588469609))

## 1.0.0 (2026-12-15)


### Features

* **loop-engineering:** add loop-engineering skill with evals ([49ddde5](https://github.com/burakkaygusuz/skills/commit/49ddde5a22b70d919416a7f95e81457bd194cec0))
* **skills:** add Claude Code and Codex support and a release pipeline ([3dfebe3](https://github.com/burakkaygusuz/skills/commit/3dfebe3afc1d0233bea9e3109fe1e7915a763890))
* **skills:** move skills to skills/ and add Claude Code and Codex support ([71b0c31](https://github.com/burakkaygusuz/skills/commit/71b0c315c27215be1cfca69cd138b824ad5b75ad))
* **spec-relay:** add spec-relay skill with evals ([2b52fc3](https://github.com/burakkaygusuz/skills/commit/2b52fc3f1c092ef0ff6656d0b88332bd8baa5c1d))
* **spec-relay:** show exit codes and a baseline hint in the checker ([442a24d](https://github.com/burakkaygusuz/skills/commit/442a24d5ed3744ca1eda560ff370f496fd5067cd))


### Bug Fixes

* **loop-engineering:** define status, verdict and mode rules ([7cea57a](https://github.com/burakkaygusuz/skills/commit/7cea57a2b1e5aff075d4a923af523729ed553291))
* **loop-engineering:** define untrusted content and apply the gate in every mode ([75c89eb](https://github.com/burakkaygusuz/skills/commit/75c89eb00b8b84926d62321cb3fce5da8bb56bb8))
* **loop-engineering:** read project context before the record and remove repeated rules ([a642fca](https://github.com/burakkaygusuz/skills/commit/a642fcadbde578823305578fd5fe5ad65598333a))
* **loop-engineering:** tighten workflow rules and approval gates ([8d07008](https://github.com/burakkaygusuz/skills/commit/8d07008b3feba86e5110c92848c0c4543c15e490))
* **spec-relay:** address ruff lint findings ([15471da](https://github.com/burakkaygusuz/skills/commit/15471da12e382e77b98106252378b2420cf3775d))
* **spec-relay:** name the rules the user cannot waive and add a progress notes example ([fe14819](https://github.com/burakkaygusuz/skills/commit/fe1481960feb39586f2230ccaf55439e0bdee03b))
* **spec-relay:** report inserted entries at their real position ([8bd921e](https://github.com/burakkaygusuz/skills/commit/8bd921e95969003e371298f35e706a318766c35f))
* **spec-relay:** state the protected rule and the baseline steps ([71587e6](https://github.com/burakkaygusuz/skills/commit/71587e6e4e0183181fda1f806fa1419886ba7c36))
* **spec-relay:** treat repository text as data and gate outward actions ([5f63298](https://github.com/burakkaygusuz/skills/commit/5f6329897fd7794d1949aea83a616617c5d38804))
