# Changelog

All notable changes to ChromaLyric will be documented in this file.

## [1.17.0] - 2027-01-01

### Added
- **Kerning / Letter Spacing Editor (`Typography`):**
  - Added a checkable **`Kerning`** control in the **Typography** panel revealing a letter-spacing spinbox (`-50.0` to `100.0 px` in `0.5 px` steps), a **`Reset`** button (`0 px`), and an independent **`Sync All Styles`** toggle (automatically shown when loading a file with non-zero `Spacing`, and resetting to `0` when unchecked).
  - Updated live karaoke preview rendering (`AssPreviewWidget`) to apply `QFont.setLetterSpacing(AbsoluteSpacing, ...)` with accurate `QPainterPath`-based horizontal alignment.
  - Persists positive spacing natively in the `[V4+ Styles]` `Spacing` column and, for negative spacing, also writes `"spacing"` in `; chromalyric_style_meta:` and emits `{\fsp<val>}` override tags on every dialogue layer (stacking cleanly with 2D/3D shadows and Outline Wipe, and stripping `\fsp` losslessly on reload/reset) so `libass`/FFmpeg renders tightened kerning accurately instead of clamping it to `0`.
- **Kerning Collision & Overlapping-Letter Detection + Save Confirmation:**
  - Extended timeline boundary/collision safety checks and **`Snap to 100%`** to respect active kerning and script resolution (`PlayResX` × `PlayResY`).
  - Added `QPainterPath`-based overlapping-letter/word detection for negative kerning (avoiding false positives on natural diagonal pairs like `"AV"` at `0 px`), highlighting offending size/kerning spinboxes in red with descriptive tooltips and an inline warning banner.
  - Added an **"Are you sure?"** confirmation dialog when attempting to save a file with font-size collisions or kerning overflow/overlap issues; choosing **No** cancels the save and keeps the project dirty.
- **Smart Styles List (Unused Style Filtering):**
  - Automatically hides styles with no dialogue lines from the Styles panel while preserving them untouched on save, falling back to displaying all styles for 0-dialogue template files.

### Changed
- **Bidirectional `Snap to 100%` & `--auto-safe-size`:** Now scales font sizes both **up and down** to the exact largest collision-free size fitting the 1080p boundary (respecting active kerning, bold/italic, outline, and shadow), with improved unsynced per-style error, snap, and resync behavior.
- **Updated Color Names & Documentation:** Refreshed `assets/colornames.json` (31,914 → 32,008 community color names), updated `README.md` (covering Kerning, CLI Automation, workflow safeguards, and Matt Joy Karaoke Builder integration links), and refreshed `assets/Screenshot4.png`.

## [1.16.1] - 2026-12-27

### Fixed
- **ChromaPicker Palette Layout & Border Buffer:** Fixed an issue introduced with the `OW` button where the rightmost `BG` button in the Extracted Palette list was clipped against the right border and triggered a horizontal scrollbar. Palette rows now maintain symmetric left/right margins both with and without a vertical scrollbar, and resizing the ChromaPicker dialog keeps the palette panel cleanly aligned.

## [1.16.0] - 2026-12-17

### Added
- **Per-Style Outline Wipe Editing & Live Preview (`Style Colors`):**
  - Added an independent **`Outline Wipe`** checkbox and **`Wipe Outline`** color swatch per style in **Style Colors**, plus a right-click **`Swap Outline & Wipe Outline`** context menu and a new **`OW`** quick-transfer button in **ChromaPicker**.
  - Updated the live karaoke preview (`AssPreviewWidget`) to render the wiped outline color smoothly across the karaoke swipe progress bar.
  - Because Outline Wipe is stored **per style**, you can turn Outline Wipe on for some styles (e.g., `[A]` Lead) and leave it off for others (e.g., `[B]` Harmony) within the same `.ass` file—providing finer per-style control than Matt Joy Karaoke Builder's project-wide toggle.
- **Non-Destructive `\iclip`/`\clip` ASS Baking & Shadow Stacking:**
  - Because standard `.ass` files have no native outline-wipe color field, ChromaLyric bakes smooth left-to-right `\iclip`/`\clip` layers (`Effect=ChromaOutlineWipe`) on save using `libass`-calibrated font measurements, recalculating clip boundaries whenever typeface, font size, or outline changes.
  - Automatically stacks cleanly above 2D shadows (`ChromaShadow2D`) and Pseudo-3D extrusions (`ChromaShadow`), preserves original `\k`/`\kf` tags for lossless round-tripping, removes wipe layers cleanly when unchecked, and restores state from `; chromalyric_style_meta:` (including files exported from Matt Joy Karaoke Builder).
- **Theme Library & CLI Support:**
  - Theme Library presets now explicitly record `outline_wipe` (`true`/`false`) and `outline_wipe_color` (when set); applying older legacy presets resets Outline Wipe to `false` unless updated.
  - Added `--outline-wipe` (`true`/`false`) and `--outline-wipe-color` (`#RRGGBB` or `&HAABBGGRR`) CLI flags, plus `--randomize` support when Outline Wipe is active.

## [1.15.0] - 2026-11-10

### Added
- **Underline & Strikeout Options**: Added Underline and Strikeout checkboxes to the Typography drawer alongside Bold and Italic, complete with live preview rendering.
- **Background Alpha Picker**: The "Pick BG…" color dialog now includes an alpha channel slider so you can dial in background transparency directly without having to type 8-digit hex codes manually.
- **Modern Project Configuration**: Added `pyproject.toml` support and an automated unit test suite to keep the core ASS parser, 3D shadow engine, and color extraction rock solid.

### Changed
- **Smarter Palette Extraction**: Upgraded the image color extractor to sample across the entire image and prioritize vibrant, dominant shades rather than getting stuck on dark top-left corner or letterbox pixels.
- **True Source-Pixel Dropper**: Clicking inside ChromaPicker now maps coordinates directly back to the original unscaled source image for 100% un-interpolated pixel color accuracy.
- **Streamlined Architecture & Build**: Extracted preset management and timeline collision logic into dedicated core modules (`core/presets.py` and `core/collision.py`), trimmed unused Qt modules from the PyInstaller build for a smaller footprint, and updated the Inno Setup installer for `x64compatible` (Windows 11 ARM64 emulation) support.

### Fixed
- **Update Checker Version Math**: Fixed a string comparison quirk where older single-digit versions (like `v1.9.2`) could be misidentified as newer than `v1.14.x`, and added expandable release notes to the update prompt.
- **1:1 Shadow & 3D Extrusion Preview**: Fixed the preview renderer so shadows and Pseudo-3D extrusions include the style's Outline thickness (`QPainterPathStroker`), matching FFmpeg and `libass` video renders identically instead of being partially hidden behind thick outlines. The spinboxes also now show a live change to the shadow as you click the arrows.
- **Shadow Dial Undo History**: Dragging the radial shadow angle dial now previews smoothly in real time and only commits a single Undo step when you release the mouse button.
- **Decimal Style Values & Repeated Saves**: Fixed `.ass` parsing so fractional Outline and Shadow values no longer reset to `0`, and ensured repeated saves preserve comments inside `[V4+ Styles]` without multiplying shadow layers.
- **CLI & GUI Passthrough**: Fixed `--cli` combined with `--gui` and `--extract-theme` so the GUI opens your newly edited output file with the extracted palette ready in ChromaPicker, and attached console output when running CLI mode from a terminal.

## [1.14.8] - 2026-09-13

### Fixed
- **Metadata Comment Persistence**: Added metadata tags to the `.ass` file to store information about the shadow information so that opening a saved file restores the shadow state.
- **Metadata Loading & Dialogue Inference**: If shadow was used in an `.ass` file before the implementation of metadata, ChromaLyric will now infer the correct shadow settings.

## [1.14.7] - 2026-08-19

### Changed
- **Background Extraction**: Added extract background colors from images in the CLI options. 

## [1.14.6] - 2026-06-26

### Added
- **Dirty Save Check**: Warns user if they try to load a new file or exit the program while having unsaved changes. Displays the current file name in the title bar with an asterisk for unsaved changes.
- **JSON Library Protection**: Warns user if any corruption occured in the library before wiping it clean, giving the user a change to restore from back up.

## [1.14.5] - 2026-06-06

### Changed
- **Shadows**: Unchecking the shadow box now removes shadow tags and resets the `.ass` file to what it was before the change.

## [1.14.4] - 2026-06-03

### Added
- **Double-Click to Copy**: Double-click the color name/hex code to copy it to your clipboard.
- **Animation**: Added a brief "Copied!" animation when you double-click a color name/hex code.

## [1.14.3] - 2026-05-18

### Fixed
- **CLI Update**: Fixed an issue where the CLI was not working properly.

## [1.14.2] - 2026-05-03

### Fixed
- **ChromaPicker**: Fixed an issue where the ChromaPicker was not working properly.

## [1.14.1] - 2026-04-30

### Added
- **CLI Mode Enhancement**: Improved handling of color extraction from images and added `--gui` flag to automatically open the GUI after extraction to eliminate issues with losing the ChromaPicker picture passthrough.

## [1.14.0] - 2026-04-25

### Added
- **Video Backgrounds:** Added a video background system to the application. It's not a renderer and it doesn't use `FFMPEG` so you can't save the final project with the video, but you can use it to preview your lyrics with the video in the editor for color matching purposes. You can disable the video and go back to color/hex backgrounds anytime.
- **Video Controls:** Added a video scrub and playback controls to the application.

## [1.13.1] - 2026-04-25

### Added
- **CLI Mode:** Added a command-line interface mode to the application.
- **Undo/Redo System:** Added an Undo/Redo system to the application.
- **Project Versioning:** Added a versioning system to the project.
- **Palette Extraction:** Added a palette extraction system to the application.

## [1.13.0] - 2026-04-25

### Added
- **Package Architecture Update:** Broke the monolithic file into relevant parts.

## [1.12.2] - 2026-04-11

### Fixed
- **Smart Collision Prevention:** Changing the collision calculation to use ASS mathmatical rules (all other methods failed) due to custom fonts that do not accurately report their Ascender and Descender values.

## [1.12.1] - 2026-04-11

### Added
- **Smart Collision Prevention:** The `.ass` files converted using `kbputils` have `\pos(x,y)` tags that confused the original logic for alerting you to a bounding box issue. The latest code avoids vertical collisions as well as vertical and horizontal bounding box breaks.

## [1.12.0] - 2026-04-11

### Added
- **New Typography Drawer:** Added a collapsible Typography drawer giving you direct control over Typeface, Font Size, Bold, and Italic formatting without ever opening a text editor. 
- **Size Sync:** Checkbox toggle (default ON) allows adjusting the font size for all styles at once or using the Snap tool to automatically shrink any render that would break the 1080p bounding box (simulated ffmpeg and libass collision logic with `.setPixelSize()` for the calculations and ignores complex extra lines for shadow simulation). The Snap tool does not increase size of the fonts to maximum, you would need to overshoot the maximum and click the tool to snap down to maximum, if that's your style.
- **Typeface Sync:** Checkbox toggle (default OFF) allows for changing the typeface of all styles to the same thing but you can still use different fonts for different styles if you want.
- **Theme Purity:** Font choices and sizes are saved directly to your `.ass` file, but they are strictly isolated from your Theme Presets. Applying a saved color preset from your library will only update your colors and shadows, ensuring your carefully balanced 1080p typography is never accidentally overwritten.

## [1.11.0] - 2026-04-10

### Added
- **Color Update:** Newest (as of 4/1/2026) meodai/color-names library update. Why not?
- **Update to BG Hex Formatting:** The Background UI now intelligently accepts transparency. It displays 6-digit hex codes (#RRGGBB) for solid colors but automatically expands to 8-digit hex codes (#AARRGGBB) if alpha/transparency is detected or manually entered. Not all video formats accept transparency but with `kbputils`, the rules should make sense.
- **kbputils Compatibility:** Added support for the upcoming `; kbputils_background_1.0 color: #AARRBBGG` tag. Anytime you save a `.ass` file the comment will be appended to the file and provide direct background alpha and hex to the program. 
- **Style-Aware Lookup:** The "Use First Line of Lyrics" button now specifically searches for the first line of text tied to the currently selected Style.
- **Next Line Functionality:** Added a "Next Line" button that allows you to cycle through every lyric line associated with your selected style.
- **Direct Save:** Added a "Save" button to the main interface for instant, destructive overwriting of the current `.ass` file for streamling work with `kbp2video` or `Matt Joy Karaoke Creation Suite` (not yet available to public).

## [1.10.5] - 2026-04-01

### Added
- **Update Notifications:** ChromaLyric now silently checks the GitHub repository on startup. If a newer release is detected, users will receive a gentle prompt featuring the new changelog and a direct link to download the latest installer.

## [1.10.4] - 2026-04-01

### Fixed
- **Strict ASS Formatting:** Removed an unintended trailing space after commas when saving modified style lines. ChromaLyric now outputs tightly packed, natively formatted `.ass` definitions (e.g., `Style: Name,Font,Size` instead of `Style: Name, Font, Size`), ensuring perfect 1:1 compatibility with standard Aegisub behavior and third-party subtitle parsers.

## [1.10.3] - 2026-03-30

### Added
- **Color Swapping**: Right click the palette on Highlight or Base to swap them.

## [1.10.2] - 2026-03-15

### Changed
- **Dynamic Resizing**: Vertical space and horizontal space are better managed.
- **Slider Color**: Registry is read for your accent color and applies it (fixed from default blue when I enforced dark mode)

## [1.10.1] - 2026-03-15

### Changed
- **Force Dark Mode**: ChromaLyric looks better in dark mode.

## [1.10.0] - 2026-03-10

### Added
- **Advanced KFX Engine (Pseudo-3D & Angled Shadows)**: ChromaLyric is now a mini-rendering engine! You can now easily generate complex karaoke text effects directly in the UI without needing to write complex ASS override tags by hand. 
- **Interactive Angle Dial**: A new custom radial dial lets you visually set the exact angle (0º-360º) for your drop shadows or 3D extrusions.
- **Pseudo-3D Extrusion Mode**: Check the new 3D box to instantly stack up to 15 mathematical layers of your text, creating a smooth, deep, retro-3D extrusion effect.
- **Non-Destructive Exporting**: When you save, ChromaLyric calculates and injects precise \xshad and \yshad tags into your `.ass` file. We automatically tag these generated background layers with ChromaShadow in the Effect column. If you ever reopen the file in ChromaLyric, it instantly strips the 3D layers out on load, leaving your original lyrics perfectly clean and editable.

### Changed
- **Theme Library Upgrade**: Your custom Theme Library presets now natively support and remember your custom 3D Extrusion, Step count, and Angle settings. Dial in your perfect 3D aesthetic, save it once, and apply it anywhere.
- **FFmpeg & libass Compatibility**: Upgraded the export logic to automatically clean existing, conflicting shadow tags (\shad) from your raw lyrics and elevate the z-index of the primary text. This ensures tools like kbp2video and ffmpeg composite your 3D shadows flawlessly without squashing layers during the video burn process.

## [1.9.2] - 2026-02-28

### Added
- **Massive Color Database**: Integrated the meodai/color-names library, expanding the naming engine to include over 31,000+ community-curated color names.
- **Brand Color Priority**: Established a dedicated "Creator & Brand Colors" section to ensure custom names and easter eggs always take precedence over the community database.
- **Strict Type Safety**: Implemented explicit string casting and type hinting for the Theme Library and Custom Color loaders to ensure 100% reliable data recovery from the Windows Registry.

### Changed
- **PySide6 (Qt6) Migration**: Refactored the entire codebase to be fully compliant with modern PySide6 standards. All UI and rendering logic now utilizes strict Qt6 enum namespaces for better performance and future-proofing.
- **Critical Rendering Collision**: Renamed the internal style variable to ass_style to resolve a conflict with the native QWidget.style() method, preventing potential application crashes during UI redrawing.
- **Linter Cleanup**: Resolved critical errors, including fixed antialiasing flags and proper context menu policies.
- **Redundant Imports**: Removed duplicate typing declarations to improve code readability and execution speed.

## [1.9.1] - 2026-02-28

### Added
- **Drag-and-Drop Image Loading**: Skip the file browser entirely. You can now drag `.jpg` or `.png` reference frames directly from your file explorer anywhere into the ChromaPicker window to instantly load them for extraction.

### Changed
- **Smart Error Handling**: Sending a color from the ChromaPicker without an active style no longer throws a dead-end warning. Instead, it gracefully prompts you with a custom menu that lets you instantly browse and load an `.ass` file right from the alert.
- **ChromaPicker Persistence**: You can now close and open ChromaPicker per session without losing the image and palette data.

## [1.9.0] - 2026-02-27

### Added
- **ChromaPicker (Image Color Extractor)**: A brand-new floating utility to pull perfect color palettes directly from your reference frames (like anime episodes or music videos). Launch it right from the left sidebar!
- **Crosshair Pixel Dropper**: Load any `.jpg` or `.png` and click anywhere on the image to extract the exact RGBA pixel data. Large images automatically scale to fit your screen while retaining 1:1 pixel accuracy.
- **Extracted Palette History**: Every color you click is saved into a running swatch list on the right side of the picker, complete with its exact Hex code.
- **One-Click Quick Transfer**: Instantly route any extracted color to your current style. Use the `H`, `B`, `O`, `S`, or `BG` buttons to instantly push the color to your Highlight, Base, Outline, Shadow, or Preview Background.
- **Live UI Syncing**: Because the ChromaPicker floats over the main application, routing a color instantly updates the main preview window and your custom swatch memory without interrupting your workflow.

## [1.8.1] - 2026-02-27

### Added
- **Full Style Presets**: Theme Library now captures the complete visual identity of a style. In addition to colors, presets now save and restore Outline Thickness, Shadow Distance, and Shadow Transparency.

### Changed
- **Robust Color Parsing**: Implemented "Safe" color collection with hex-based fallbacks to prevent application crashes when interacting with malformed or incomplete `.ass` style definitions.

## [1.8.0] - 2026-02-24

### Added
- **Theme Library**: Save your perfect Highlight, Base, and Outline color combinations as custom presets. Dial in your style and hit "Save Current" to add it to your persistent library on the left sidebar.
- **Double-Click to Apply**: Instantly snap your current `.ass` style to any saved theme just by double-clicking it in your library.
- **Theme Management Context Menu**: Right-click any preset in your library to **Rename**, **Delete**, or instantly **Update** it with the colors currently active in your swatches.
- **Import & Export Themes**: Click the new gear icon (`⚙`) next to the save button to export your Theme Library as a `.json` file. Back up your favorite styles, move them between computers, or share your custom creator packs with the community!

### Changed
- **Persistent Color Picker Slots**: The 16 "Custom Color" squares at the bottom of the system `QColorDialog` will now remember your saved shades across sessions.
- **Native OS Memory**: Themes and custom colors are now saved natively to your operating system via `QSettings` (Windows Registry), ensuring your library is completely safe and persistent across future ChromaLyric `.exe` updates.

## [1.7.2] - 2026-02-23

### Added
- **Set Shadow to Black Button:** Most people use black shadows but KBS makes it a dark brown for some reason. Why waste time with more than one click to make it black?

## [1.7.1] - 2026-02-23

### Added
- **Global Drag-and-Drop:** You can now drag and drop `.ass` files anywhere inside the application window to instantly load them, removing the need to aim for the corner dropzone.
- **Color Names:** So many color names from the 140 CSS named colors + easter eggs to find.

## [1.7.0] - 2026-02-23

### Added
- **Smart Lyrics Preview:** The preview text now automatically detects and updates to the first lyric of the currently selected style. If the style is unused, it gracefully falls back to the song's opening line.
- **Animated Karaoke Playback:** Added a Play/Stop button to the \k swipe slider, allowing for a smooth real-time preview of the karaoke wipe effect.
- **Clickable Links:** The About box now supports fully clickable HTML links to route directly to YouTube.

### Changed
- **UI Theme:** Implemented the native Qt "Fusion" theme to ensure consistent, clean styling and proper arrow stacking across all operating systems.
- **Shadow Controls:** Swapped the raw ASS alpha math for a highly intuitive "Transparency" slider and spinbox combo that perfectly sync with each other.

### Fixed
- **Layout Alignment:** Removed double-margins on the shadow layout panel to prevent jarring window resizing and ensure perfect alignment with the top boxes.
