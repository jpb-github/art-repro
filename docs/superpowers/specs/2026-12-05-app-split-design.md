# Split from the Cutsheet Generator (approved 2026-12-05)

**Intent.** Two separate apps: this one keeps only Framed Art; `cutsheet-repro` goes back to its state before Framed Art.

**Approaches.** (a) Keep the full git history and remove Drawer Blocks in one commit: the record of how Framed Art was built stays (chosen). (b) A fresh single commit: cleaner, but the record is lost.

**Decisions.**
- Name "Art Frame Generator": data folder `ArtFrameGenerator`, variables `ARTFRAME_*`, version 0.1.0, own icon and installer UpgradeCode, so both apps can be installed side by side. The remembered Framed Art settings were copied over.
- `WORKLOG.md` moved here. The new repository has no remote.
- `cutsheet-repro`: back to `master` (v1.0.0); its branch `framed-art` stays, local and on GitHub, as a backup.
