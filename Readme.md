![Platform](https://img.shields.io/badge/platform-Windows-blue)
![Built with Python](https://img.shields.io/badge/Built%20with-Python-3776AB?logo=python&logoColor=white)
![Qt](https://img.shields.io/badge/Qt-PySide6-green)
![Installer](https://img.shields.io/badge/Installer-Inno%20Setup-purple)
![License](https://img.shields.io/badge/license-Proprietary-lightgrey)

<h1 align="center">🎤 ChromaLyric</h1>

<p align="center">
    ChromaLyric is a desktop tool for previewing and editing ASS (Advanced SubStation Alpha) subtitle style colors with a real-time karaoke visualization.
    Built for karaoke creators and subtitle stylists who want fast, accurate color iteration without rendering video.
</p>

<p align="center">
  <img src="assets/ChromaLyricLogo.png" width="550">
</p>

__________________________________________________________________________________________

### 📸 Main App Screenshot

![ChromaLyric Screenshot](assets/Screenshot1.png)

__________________________________________________________________________________________

### ✨ What It Does
ChromaLyric focuses on style-level editing inside .ass subtitle files:

* 🎨 **Edit Colors:** PrimaryColour, SecondaryColour, OutlineColour, BackColour, and per-style **Outline Wipe** (`Wipe Outline`)
* 🖥 **Live Preview:** Real-time preview of styles on a chosen color or video background 
  * Background colors with transparency (#00000000) will save as a comment to the .ass file for review purposes and upcoming feature to parse BG color to video without a second step.
* 🎶 **Karaoke Simulation:** Always-on karaoke highlight simulation
* 🔎 **Adjustable Zoom:** Zoom the preview for fine-tuning
* 🎚 **Karaoke Progress:** Adjustable swipe progress slider
* 🧾 **File Support:** Load and save .ass files directly with drag & drop support
* 📚 **Theme Library:** Save favorite color combinations as reusable presets
* 💾 **Persistent Memory:** Custom colors and themes persist across app restarts
* 🔄 **Import & Export:** Share creator color packs via .json files
* ↩️ **Undo & Redo:** Full `Ctrl+Z` / `Ctrl+Y` history for worry-free experimentation
* 📋 **Quick Copy:** Double-click any swatch label to copy its hex code to your clipboard

__________________________________________________________________________________________

### 🎵 Karaoke Mode (Always Enabled)
ChromaLyric uses a simplified and predictable karaoke preview model:

* **SecondaryColour** - Base lyric fill
* **PrimaryColour** - Highlight swipe color
* **OutlineColour** - Base text outline
* **Outline Wipe (optional, per-style)** - Wiped text outline color (`ChromaOutlineWipe`)
* **BackColour** - Shadow

This mirrors common karaoke rendering behavior and makes color iteration intuitive.

__________________________________________________________________________________________

### 🖥 Accurate Preview Rendering
The preview:
* Uses the exact BackColour with no artificial shading
* Renders outline thickness scaled properly
* Respects typeface, font, bold, italic, underline, strikeout
* Uses pixel-sized scaling relative to a calibrated base preview scale

**Zoom control:**
* 100% = calibrated baseline (optimized for 1080p-style ASS usage)
* Adjustable from 25% to 250%

__________________________________________________________________________________________

### 📚 The Theme Library
ChromaLyric includes a built-in Preset Manager to speed up your workflow:

* Dial in your Highlight, Base, Outline, **Outline Wipe** (enabled/disabled per style), and Shadow colors.
* Click **"Save Current"** to add it to your persistent library (every saved preset explicitly records whether Outline Wipe is enabled, and applying older legacy presets defaults Outline Wipe to off until updated).
* Double-click any saved preset to instantly apply it to your current ASS style.
* Export your library as a `.json` file to back it up or share it.

__________________________________________________________________________________________

### 👁️ ChromaPicker (Image Color Extractor)
Stop guessing hex codes. ChromaLyric 1.9.0 introduces a built-in, floating color extractor designed specifically for matching your karaoke styles to music video frames or anime episodes.

* **Pixel-Perfect Extraction:** Load any `.jpg` or `.png` reference frame and click anywhere with the crosshair to grab the exact un-interpolated RGBA color.
* **Auto Palette Extraction:** Click **"🎨 Extract 6 Colors"** to automatically pull a balanced 6-color palette of dominant and vibrant shades from your reference image.
* **Extracted Palette History:** Every color you click or extract is saved into a running swatch list alongside its exact hex code.
* **One-Click Routing:** Instantly send any extracted color directly to your active `.ass` style using the quick-transfer buttons: Highlight (H), Base (B), Outline (O), Outline Wipe (OW), Shadow (S), or Preview Background (BG).
* **Live UI Syncing:** The picker floats over your workspace, meaning your main preview window updates in real-time as you route colors—no closing dialogs or copy-pasting required.

![ChromaLyric Screenshot](assets/Screenshot2.png)

__________________________________________________________________________________________

### ✨ Per-Style Outline Wipe
Standard `.ass` subtitles only have one static `OutlineColour` per style. ChromaLyric lets you enable and customize an independent **Outline Wipe** color **per style** (for example, turning Outline Wipe on for `Style01_Default` while leaving it off for `Style02_Male` in a duet, giving you finer per-style control alongside Matt Joy Karaoke Builder's project-wide toggle):

* **Per-Style Toggle & Swatch:** Check **`Outline Wipe`** in **Style Colors** for any style to pick a separate **Wipe Outline** color (or right-click either outline swatch to **Swap Outline & Wipe Outline**).
* **Non-Destructive `\iclip`/`\clip` Baking:** When saved, ChromaLyric generates synchronized `\iclip` (base) and `\clip` (`Effect=ChromaOutlineWipe`) layers calibrated to `libass` font metrics, stacking cleanly above 2D (`ChromaShadow2D`) and Pseudo-3D (`ChromaShadow`) shadows. Original `\k`/`\kf` timings remain intact so changing fonts, sizes, or toggling Outline Wipe back off is always lossless and non-destructive, and files exported from Matt Joy Karaoke Builder carry `; chromalyric_style_meta:` automatically.

![ChromaLyric Outline Wipe](assets/Screenshot5.png)

__________________________________________________________________________________________

### 🧊 Advanced 3D Shadows & Extrusion
ChromaLyric includes a built-in KFX (Karaoke Effects) engine to generate complex, directional shadows and retro 3D extrusions without requiring you to write a single line of override code.

* Using the Shadow panel, you can use the interactive radial dial to set a precise drop-shadow angle, or check Pseudo-3D Extrusion to stack up to 15 layers of your text for a deep, solid 3D effect.

* **🛠️ How it Works (The ChromaShadow Tag):** Standard .ass format does not natively support asymmetrical borders or 3D angles. To achieve this, ChromaLyric acts as a mini-rendering engine when you click "Save As...":

It mathematically calculates the offset for your chosen angle.

For 3D extrusions, it duplicates your dialogue lines, injecting precise \xshad and \yshad tags to build the extrusion layer by layer.

It automatically elevates your main text to a higher layer (Z-index) and cleans out conflicting shadow tags so tools like ffmpeg render the composite flawlessly.

* **Non-Destructive Editing:** Because generating a 15-step 3D effect creates 15 duplicate lines for every lyric, ChromaLyric safely tags these generated background layers with ChromaShadow in the standard ASS Effect column.

As of v1.14.8, ChromaLyric will preserve the shadow settings when you open an `.ass` file that was previously saved by ChromaLyric rather than strip them out, and it will infer the correct shadow settings for `.ass` files that were created by an older version ChromaLyric. You should still be able to remove effects and modify them as you please but if you are worried about the original `.ass` file or have no way to regenerate one, I suggest you keep a backup copy.

![ChromaLyric Screenshot](assets/Screenshot3.png)

__________________________________________________________________________________________

### 💬 Typography Editor
ChromaLyric now has a built-in typography editor that lets you select any installed typefaces, styles, and set font sizes.

* Simply open the Typography panel with the checkbox to see all the options.
* Toggle **Bold**, **Italic**, **Underline**, and **Strikeout** formatting with instant live preview.
* Sync All Styles checkboxes makes all text styles in the `.ass` file use the same typeface and/or size settings (does not affect colors).
* 🛡️ Snap to 100% prevents you from going over the 1080p borders by shrinking the font size to fit if you started out too big. 

![ChromaLyric Screenshot](assets/Screenshot4.png)

__________________________________________________________________________________________

### 📺 Video Background Preview
You can set a video as a background to see if your text looks good against it.

* Select "Load Video..." and you can watch the video play behind your lyrics.
* Does not render video. I suggest using a transparency option or green screen background for saving.

__________________________________________________________________________________________

### 📂 Supported File Type
* **.ass** (Advanced SubStation Alpha)

__________________________________________________________________________________________

### 🚫 What It Does NOT Do
* Does not render video
* Does not burn subtitles
* Does not require FFmpeg
* Does not modify dialogue timing

__________________________________________________________________________________________

### 🛠 How It Works Internally
1. Parses the `[V4+ Styles]` section.
2. Loads the style format definition.
3. Maps each style field dynamically.
4. Allows live modification of colors, outline size, and shadow effects.

No external tools are required.

__________________________________________________________________________________________

### 📦 Installation
Download the latest installer from the **Releases** page. Run the installer and launch ChromaLyric from the Start Menu.

__________________________________________________________________________________________

### 🧱 Technology
ChromaLyric is built with:
* **Python**
* **Qt / PySide6** (LGPL v3)
* **PyInstaller** (one-dir distribution)
* **Inno Setup** (Windows installer)

__________________________________________________________________________________________

### 📜 Licensing
ChromaLyric itself is proprietary software.
© 2026 Matt Joy. All rights reserved.
YouTube: [youtube.com/@MattJoyKaraoke](https://www.youtube.com/@MattJoyKaraoke)

This application uses Qt / PySide6, licensed under the GNU Lesser General Public License v3 (LGPL-3.0), and FFmpeg, licensed under the GNU Lesser General Public License v2.1 or later (LGPL-2.1+). Qt source code is available at: https://code.qt.io/ and FFmpeg source code is available at: https://ffmpeg.org/.

__________________________________________________________________________________________

### 🎯 Intended Audience
* Karaoke video creators who use .ass files as an intermediary to final video production
* Works great for people who use **kbp2video** in the karaoke creation process

__________________________________________________________________________________________

### 💡 Design Philosophy
ChromaLyric is intentionally focused and lightweight. It exists to make color experimentation fast and provide visual confidence before rendering.

__________________________________________________________________________________________

### 🍺 Acknowledgements
Thank you to the creators at the [diveBar discord](https://discord.gg/diveBar). I'm proud to be one of you.

Special thanks to my friends who have tested, suggested features, and occasionally broke the app:

[It Might Be Karaoke](https://www.youtube.com/@ItMightBeKaraoke)

[RankAmateur FeelgoodMachine's Oddball Karaoke](https://www.youtube.com/@RAFMOddballKaraoke)

[Rose's Garden Variety Karaoke](https://www.youtube.com/@Roses-karaoke)
