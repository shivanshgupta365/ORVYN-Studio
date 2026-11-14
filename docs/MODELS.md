# Model source and license report

Exact file URLs, sizes and published SHA256 hashes are in `models/manifest.json`; the NCNN upscaler is in `models/optional-manifest.json`. Local verification receipts retain calculated hashes for every installed file. Installation and real inference are separate checks.

| Engine | Source license | Download GB | Revision |
| --- | --- | ---: | --- |
| sdxl | openrail++ | 6.938 | 462165984030d82259a11f4367a4eed129e94a7b |
| wan22 | apache-2.0 | 18.145 | ee6f4a40737a995bf5818954cfce6d59443b0f04 |
| kokoro | apache-2.0 | 0.328 | f3ff3571791e39611d31c381e3a41a3af07b4987 |
| whisper | mit | 0.486 | 536b0662742c02347bc0e980a01041f333bce120 |
| qwen | apache-2.0 | 2.498 | 85e237c12c027371202489a0ec509ded67b5e4b5 |
| ltx | LTXV Open Weights 0.X; T5 dependency Apache-2.0 | 11.498 | 8984fa25007f376c1a299016d0957a37a2f797bb |
| ace | Apache-2.0 (Comfy repack); original ACE-Step MIT | 10.025 | 371bb1680f8c88d8c1083f6ffb6330d3d55bff76 |
| realesrgan | BSD-3-Clause | 0.053 | v0.2.5.0-windows-20220424 |

SDXL uses CreativeML Open RAIL++-M terms with use restrictions. LTX uses the custom LTXV Open Weights 0.X license, including its commercial revenue threshold. Saved upstream license texts and cards are under `docs/model-sources`. Keep their notices when distributing software or weights.

Wan is the original Comfy-Org repack of Wan-AI 2.2 TI2V-5B. ACE-Step uses the official Comfy-Org 1.5 turbo split workflow, including both Qwen text encoders. No unverified community checkpoints advertised as uncensored were installed.

The Real-ESRGAN release did not publish a SHA256. Its manifest explicitly records a digest calculated from the official downloaded archive, whose CRC was also checked. This is not a publisher-signed checksum.

Current installation, inference and memory evidence: `reports/model-inventory.json` and individual benchmark reports. A numerical inference pass is not a visual-quality guarantee.
