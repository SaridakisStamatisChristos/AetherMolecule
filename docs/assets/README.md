# Visual provenance

All embedded images are stored in the repository so README rendering is independent of CI artifact expiry.

| File | Source |
|---|---|
| workspace.jpg | Ubuntu browser artifact `15824299980`, `ui/viewport-1920.png`; cropped to the first 1000 vertical pixels and resized to 1440×750 JPEG. |
| contact-sheet.jpg | Executed examples artifact `15824647604`, `contact-sheet/contact-sheet.png`; resized JPEG, no scientific edits. |
| comparison.svg | Same examples artifact, `conformers/comparison.svg`; byte-for-byte export. |
| conformer.svg | Same examples artifact, `conformers/conformer.svg`; byte-for-byte export. |
| histogram.png | Same examples artifact, `analysis/histogram.png`; byte-for-byte export. |
| benchmark.svg | Documentation chart from measured final CI job 144941100630; data in benchmark-data.json. |
| similarity-matrix.svg | Documentation visualization of actual `analysis/analysis.json` matrix; record labels identified from the example's formulas/heavy-atom counts. |
| banner.svg | Original documentation illustration, not an application screenshot or measured geometry. |

Source run: [47303645234](https://github.com/SaridakisStamatisChristos/AetherMolecule/actions/runs/47303645234), verified candidate `3216fdbc728f1bdddf91cf2af4ace580c4aa3ee6`. Pictures are computed educational structures, not experimental measurements. The original image assets were transferred using verified Git blob hashes.
