# E0 baseline (frozen for audit evidence)

Baseline ID: B-20261115-1345
Captured: 2026-11-15T13:45:20.6879483+01:00
Repository: <repo-root>
Branch: main
HEAD: bda0db3cf913207c254064b0681f7f309a536ec6
origin/main: bda0db3cf913207c254064b0681f7f309a536ec6
HEAD...origin/main (left/right): 0	0
OS: Microsoft Windows NT 10.0.26300.0
Python: Python 3.13.13

The worktree was already dirty before audit output was created. These paths are preserved. HEAD identifies committed files; SHA-256 below identifies every existing changed or untracked file. Deleted paths have no worktree hash. Audit outputs under docs/audit/ are excluded from this pre-audit snapshot.

| Git status | Path | Worktree SHA-256 |
| --- | --- | --- |
|  M | .github/workflows/ci.yml | 1c970c2c67dc549a5e01192e37fae9873114237c68aa99c64156634f42cb20c1 |
|  M | AGENTS.md | 12c9a872805c7182e00fa4012ae4d230308bd51e1758e7aa62d011ae60105c02 |
|  M | coordination/BOARD.md | e3e01715e1fe2e38eede3d99a5e449017a2e86b65fa5ea78e70d9c8d46f50078 |
|  M | coordination/TEAM_PROTOCOL.md | b567198ed99427ef6da0af3dd20813f4faacdc2b7d68515a7e1009ca5f84abc8 |
|  D | coordination/schemas/claim.schema.json | (absent) |
|  D | coordination/schemas/message.schema.json | (absent) |
|  D | coordination/schemas/resolution-manifest.schema.json | (absent) |
|  D | coordination/templates/claim.template.yml | (absent) |
|  D | coordination/templates/guidance-semantics.template.md | (absent) |
|  D | coordination/templates/message.template.md | (absent) |
|  D | coordination/templates/resolution-manifest.template.md | (absent) |
|  D | docs/CC_Loto_ENHANCED_UPGRADE_PLAN.md | (absent) |
|  D | docs/CC_Loto_PROJECT_UPGRADE_PLAN.md | (absent) |
|  D | docs/GUI_PLAN.md | (absent) |
|  D | docs/GUI_PLAN_V2.md | (absent) |
|  M | docs/PROGRESS.md | 336284b634c8285b59510ea8f20bd8ab27add4fe136a6e2f8fb97e81fe902c2e |
|  D | docs/TDD_PLAN.md | (absent) |
|  M | docs/visualization_guide.md | 6abbfd762aeb99971119c5976e45f963a11cc53b2a898209b15c7d92e7e3fc2b |
|  M | src/dynamix/webapp/__init__.py | 00a7d38696793cd06a4ad9d823751fbb42e7d1f529edced8717cb03b88f9e6b6 |
|  M | support/PROFILE.md | 6ba0c83e92c83444a9ccd8b216322d4a75200da749853330e8fc1e0a08944633 |
|  M | support/README.md | c7997fcd1d6961e631b46b9af20c2e9a739db4feff9962f0b4a5c52f7400391b |
|  M | support/RECORD-KEEPING.md | ef443f314375651f475159cd08225f23195ed70eda51c54030c7bfc17678ec16 |
|  M | support/current-status.md | 12680ac69bd28eb93f54d5e4bea4cf1d3ec22b36960a425f36b9fea1a9fd14ea |
|  M | support/decisions/README.md | bcda66fa7e99ee165e4f2ff5661c36b090545ef4fd0ea975ca3894040daa0621 |
|  D | support/handoffs/README.md | (absent) |
|  M | support/log.md | eb3fb82ac9ad094b70328c94b74d449153fbb92217578adff191eb7857ad9843 |
|  M | tests/contract/test_support_handoff.py | 6d396459275c8f54f16c88846dee6faddd6772f07717c3f6ed5db4f758b2eb24 |
|  M | tools/support/agent_coord.py | dea5e942fa5acb676b3d4d74aa3afde070d25b99927dcc98bde347f91d447fac |
|  M | tools/support/make_handoff.py | ab24f5dc21e9ded0180d58727f857113714041f716166395d8f9e9294d15212e |
|  M | tools/validate_support.py | 8038bbc3cd825ce24d7af4ca28e71e93ab3d62f6ad4b465964f53a197b303821 |
| ?? | coordination/claims/CX_20261030T185035Z_repo-layout.yml | a50e0766eb5b77a1d45cdfdd04e0f4115a7c48a5970595b6d705090a870a3060 |
| ?? | coordination/handoffs/README.md | f9787aa1f92c91178a802465cc2bd134d8962917892d6761a2b32ef80e822c46 |
| ?? | docs/plans/CC_Loto_Codebase_Audit_Plan.md | 0735a55cc9c022c244f78cbb172023a42bde31ea2497b02e0778082480c9f581 |
| ?? | docs/plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md | 45b20bdc38b2f21db8e5af7b715554e3f0ac1937589850fb7dce5bf500f9d154 |
| ?? | docs/plans/CC_Loto_PROJECT_UPGRADE_PLAN.md | 58e47355758db97ab0aa1db043390a2f835d36c9e62e5b68291b457737a069f9 |
| ?? | docs/plans/GUI_PLAN.md | a07ed281bb28bde1f029880cb2fb08bf8c6d0597c63bb53084550337dadd6744 |
| ?? | docs/plans/GUI_PLAN_V2.md | 7997c9a6f032381188bce4385930d189406e987c713d666aaafe185f131534b2 |
| ?? | docs/plans/TDD_PLAN.md | f798aa15900d0737a73f28385d8d7345836776dfc205776f03c22de462897040 |
| ?? | support/schemas/claim.schema.json | e8ad600679049091589188bfe793d8361347527cf9bc46cc3069057e55308f0e |
| ?? | support/schemas/message.schema.json | 6447db07e276cb8b311532e2dce58576e566c941fce38222611f95bc431998f2 |
| ?? | support/schemas/resolution-manifest.schema.json | 88452aa34529e462c3b3ae6662848bf991899603b391b88e55e3fd4ee6fe5753 |
| ?? | support/templates/claim.template.yml | 3ffdbd9290ad1cbb2bc5c3aaf0f75aad0c9d231e6e836d38d7996365222d9696 |
| ?? | support/templates/guidance-semantics.template.md | 53e4346f25a441be9033fcd4a81b2e4d92a10f42bff91dbfff6838104803271a |
| ?? | support/templates/message.template.md | 7bb3fa237635d4b7e0fcd239e5d2d9d59ce4e6472bbf2ca2e2615b9897789717 |
| ?? | support/templates/resolution-manifest.template.md | 2d32ef203ceaf60b1f22db2c48d35ba756d599cb16f4ca56bc863439bb93233d |

Evidence references use file lines at this snapshot. If an in-scope file changes, record a new hash/baseline before relying on its previous line references.
