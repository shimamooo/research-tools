# Research Tools

<p align="center">
  <a href="assets/demo.mp4"><img src="assets/demo.gif" width="100%" alt="Demo: a plot dropped on a terminal logged in to a GPU box arrives there with its remote path; phone photos go from the Taildrop shelf to the same terminal"></a>
  <br>
  <a href="assets/demo.mp4"><b>▶ Watch the full 80-second video</b></a>
  · made with <a href="https://www.remotion.dev">Remotion</a> (<a href="demo/">source</a>)
</p>

Desktop tools for research work on Ubuntu 22.04 and later (GNOME), all installed by one script:

| | |
|---|---|
| **[Advanced Right Click](#advanced-right-click)** | Batch file actions in the Files (Nautilus) right-click menu: convert HEIC and other images, PDFs, video and audio; rename, organize, find duplicates. Everything can be undone. |
| **[Advanced Screenshot](#advanced-screenshot)** | A macOS-style screenshot tool: area, window, fullscreen, All-In-One, text (OCR), annotate, pin to screen, Quick Access thumbnails and a recent-screenshots shelf. |
| **[Screen recording](#advanced-screenshot)** | Ctrl+Print records an area of the screen to MP4. |
| **[SSH drops](#dropping-files-on-ssh-terminals)** | Drop files on a terminal or VS Code window logged in to another machine over SSH: they are copied there and their paths on that machine are pasted. |
| **[Taildrop shelf](#taildrop-shelf)** | Photos and videos sent from your phone with Tailscale arrive as PNG and MP4 and pop up in a small window to drag into any app. |

The right-click menu works on Wayland too; the others need the "Ubuntu on Xorg" session.

```bash
git clone https://github.com/shimamooo/research-tools.git
cd research-tools
./install.sh --shortcuts print     # add --taildrop for the Taildrop shelf
nautilus -q
```

See [Install](#install) for the details.

## Advanced Right Click

It is modelled on [advanced-right-click](https://github.com/berkegokmen1/advanced-right-click)
for macOS.

Select any number of files, right-click them and choose **Advanced Right Click**:

```
Advanced Right Click
    Convert to JPEG (12 images)      ← quick actions (settings: "quick_actions")
    Convert to PNG (12 images)
    Images ▸        Convert to JPEG / PNG / WebP / HEIC / AVIF, Resize…, Rotate right/left,
                    Remove metadata (GPS, camera info), Shrink to a file size…,
                    Prepare for upload, Create contact sheet, Annotate…, Pin to screen
    Documents ▸     Combine into PDF, Convert to PDF (Word/Excel/PowerPoint/ODF/RTF),
                    Export pages as images…, Split into single pages, Extract pages…,
                    Rotate pages right, Compress PDF, Save text as .txt
    Video & Audio ▸ Convert to MP4, Compress video, Extract audio, Make a copy without sound,
                    Create GIF, Trim…, Convert to MP3, Convert to M4A (AAC)
    Files ▸         Batch rename…, Compress each to ZIP, Compare two files, Show checksums
    Copy ▸          Copy path, Copy name, Copy as Markdown link, Copy text contents,
                    Copy text from PDF
    Folder ▸        Find largest files, Find duplicate files, Organize by file type,
                    Organize by month (+ New text/Markdown file, Paste clipboard as file
                    when you right-click empty space)
    Undo “Convert to JPEG (12 images)”
    Settings…
```

The menu shows only the actions that fit your selection, and how many files each one will
process. In a mixed selection, for example 40 HEIC photos plus some videos, image actions
process just the images. Files that are already in the target format are skipped.

## Install

```bash
cd research-tools
./install.sh          # asks for your password once to install python3-nautilus etc.
nautilus -q           # restart Files so it loads the menu
```

Options: `--shortcuts print` or `--shortcuts mac` sets the screenshot shortcuts (see
[Advanced Screenshot](#advanced-screenshot)), and `--taildrop` adds the
[Taildrop shelf](#taildrop-shelf).

The installer adds these system packages if they are missing: `python3-nautilus`,
`python3-venv`, `ffmpeg`, `ghostscript`, `poppler-utils`, `zenity` and `libnotify-bin`.
It installs the Python libraries (Pillow, pillow-heif and pypdf) into a private environment in
`~/.local/share/advanced-right-click/`. None of them go into your system Python. To update,
run `./install.sh` again. To remove everything, run `./uninstall.sh`.

To use **Convert to PDF** for Office documents you also need LibreOffice; Ubuntu usually
includes it. Any action whose program is missing is left out of the menu.

## Advanced Screenshot

The project also includes a screenshot tool for GNOME on X11 with a macOS-style look. Its
features are modelled on CleanShot X and
[macos-recent-screenshots](https://github.com/berkegokmen1/macos-recent-screenshots). It
needs a few more packages, which `./install.sh` installs:
`python3-gi-cairo gir1.2-ayatanaappindicator3-0.1 tesseract-ocr fonts-inter`.

```bash
./install.sh --shortcuts print   # Print = area, Shift+Print = screen, Alt+Print = window,
                                 # Ctrl+Print = record, Ctrl+Alt+Print = All-In-One,
                                 # Ctrl+Shift+Print = text (OCR)
./install.sh --shortcuts mac     # or Ctrl+Shift+3 screen, 4 area, 5 All-In-One, 6 window, 2 text
advanced-screenshot shortcuts none   # remove them again (GNOME's own come back)
```

Either preset also sets **Super+Shift+S** to show your recent screenshots. You can change
any shortcut in Settings → Shortcuts. If a shortcut takes a key that GNOME already uses,
such as Print, GNOME's binding is turned off and restored when you stop using that key.

* **Capture area.** The screen freezes while you select. A magnifier shows the pixels,
  coordinates and colour under the pointer, and a label shows the size. Hold Shift for a
  square, hold Space to move the selection while dragging, and use the arrow keys for
  1-pixel steps. Click without dragging to capture the window or screen under the pointer.
  Esc or right-click cancels.
* **Capture window.** Each window is highlighted as you point at it. The capture gets
  rounded corners and a soft shadow on a transparent background; you can turn this off.
* **Capture fullscreen** and **Capture previous area.**
* **All-In-One.** A toolbar to switch modes, set a self-timer (3/5/10 s) and turn on text
  capture. The selection stays adjustable: drag its handles or move it, then press Enter.
* **Capture text (OCR).** Select an area and its text goes to the clipboard (Tesseract).
* **Record an area.** Select an area (or click a window) the same way and it is recorded to
  an MP4 (ffmpeg, no sound). A thin red frame marks the area and a small bar beside it
  shows the time, with Stop and Discard; the record shortcut again also stops. The video
  gets a Quick Access thumbnail: click it to play, Copy puts the file on the clipboard.
* **Drop on an SSH terminal.** Drag a thumbnail onto a terminal (or VS Code) logged in to
  another machine over SSH, and it is copied there first (see
  [Dropping files on SSH terminals](#dropping-files-on-ssh-terminals)).
* **Quick Access Overlay.** A thumbnail appears in the corner of the screen after each
  capture. Hover it for Copy and Save, plus corner buttons to close, pin, annotate or
  delete it. Click it to annotate, or drag it into any app.
* **Annotate.** Arrow, rectangle (outline or filled), ellipse, line, text (outlined or on a
  label), pen, highlighter, pixelate/blur, numbered steps, spotlight and crop. There are
  colours, three sizes, undo/redo and zoom, and a background panel with gradients, padding,
  rounded corners, shadow and aspect ratio. Copy, Save, or drag the result out.
* **Pin to screen.** A borderless image that stays above other windows. Drag to move,
  scroll to zoom, Ctrl+scroll for opacity. Right-click for more, including a click-through
  lock.
* **Recent screenshots.** Touch the top edge of the screen with the pointer, or press the
  shortcut, to see your last 10 screenshots and copied images. Click one to copy it, drag it
  into an app, or right-click for Open, Show in Files, Annotate, Pin and Move to Trash.
* **Top-bar menu** with every capture mode, plus **Settings** (General, Shortcuts, Quick
  Access, Recent).

Screenshots are saved as `~/Pictures/Screenshots/Screenshot YYYY-MM-DD at HH.MM.SS.png`,
recordings as `Screen Recording YYYY-MM-DD at HH.MM.SS.mp4` next to them.
From the command line, run `advanced-screenshot area | window | fullscreen | previous | aio |
text | timer-5 | record | shelf | settings | annotate FILE | pin FILE`. The app keeps running in the
background so shortcuts respond instantly, and it starts at login; you can turn that off in
Settings.

Not included: recording sound, scrolling capture and cloud upload. On Wayland, GNOME
does not let apps read the screen this way, so use the "Ubuntu on Xorg" session.

## Dropping files on SSH terminals

Drop files on a terminal or VS Code window that is logged in to another machine over SSH.
They are copied to that machine, and the terminal gets their paths *there*, ready for the
shell or for Claude Code running on that machine. This works for files dragged from
anywhere: Files, a browser, VS Code's Explorer, the screenshot thumbnails.

* **Which machine.** The one the window's `ssh` is logged in to. A terminal window with
  several SSH tabs goes by the tab's title (`user@host: …`). VS Code Remote-SSH windows go
  by the `[SSH: host]` in their title. When it can't tell, it asks.
* **Which folder.** It asks the first time for each machine (`~/incoming` by default). To
  change it, right-click a screenshot thumbnail → SSH Folders. The folders are kept in
  `~/.config/advanced-right-click/ssh-folders.json`.
* **No passwords.** rsync goes through the SSH connection that is already open, so add this
  to `~/.ssh/config` (an open `ssh` session or VS Code connection is then shared):

  ```
  Host *
      ControlMaster auto
      ControlPath ~/.ssh/cm-%C
      ControlPersist 10m
  ```

  Without an open connection, the copy fails and says so.
* **Several files.** The terminal gets all the paths. VS Code's terminal pastes only the
  first file of a drop, so the others are pasted right after it (Ctrl+Shift+V).
* **Hold Ctrl** while dropping to skip the copy and paste the local paths as usual.
* **VS Code windows logged in over SSH:** a file drop anywhere in the window is copied,
  because the service can't tell the terminal from the Explorer. The Explorer and editors
  still get the original files, so dropping on the Explorer uploads as before.
* Only for X11 sessions (Ubuntu on Xorg). It runs as a user service:
  `systemctl --user status advanced-sshdrop`, log: `journalctl --user -u advanced-sshdrop`.

It works through X11's drag-and-drop protocol (XDND). Each terminal and VS Code window
gets an `XdndProxy`, so drag messages for it go to the service first. Anything that isn't
local files going to an SSH session is passed on unchanged, and drags inside VS Code
itself (moving a tab, Explorer to editor) are left alone.

## Taildrop shelf

Send photos and videos from your phone to this computer with
[Tailscale](https://tailscale.com/kb/1106/taildrop) (on an iPhone: Photos → Share →
Tailscale → this computer). They pop up in a small window in the bottom-right corner, ready
to drag into Slack, a browser, a terminal or anything else that takes files.

* **HEIC photos arrive as PNG** with the camera rotation applied and the EXIF data and colour
  profile kept. **MOV videos arrive as MP4**: remuxed when the codecs allow it (fast and
  lossless), otherwise converted to H.264.
* Files land in `~/iphone`. The originals of converted files are kept in
  `~/.local/share/taildrop/originals`.
* **Select like in Files:** click, Ctrl-click, Shift-click, drag a box from empty space,
  Ctrl+A, Esc. Dragging a selected tile drags the whole selection. Ctrl+C or **Copy paths**
  copies their paths for the shell.
* The window doesn't take the focus and stays on top. It hides itself once every file has
  been dragged somewhere, and closing it clears it.
* Dropped on a terminal logged in over SSH, the files go through
  [SSH drops](#dropping-files-on-ssh-terminals) like any other drag.
* `taildrop drag [FILE…]` opens the same window for any files (by default the newest in
  `~/iphone`; it is also in the app grid as "Taildrop Photos"). `taildrop convert FILE…`
  only converts.

Install it with `./install.sh --taildrop`. Tailscale must let you receive files without
sudo, so run this once:

```bash
sudo tailscale set --operator=$USER
```

It runs as a user service: `systemctl --user status taildrop`, log:
`journalctl --user -u taildrop`. To use another folder, set `TAILDROP_DIR` in the service
(`systemctl --user edit taildrop`).

## Converting a batch of HEIC photos

1. Select the photos. Ctrl+A selects everything, and anything that isn't an image is ignored.
2. Right-click, then choose **Advanced Right Click → Convert to JPEG** (or **Convert to PNG**).
3. A progress window appears if the batch takes more than a moment. When it finishes you
   get a notification.

Each `IMG_1234.HEIC` is replaced by `IMG_1234.jpg`. The conversion:

* applies the camera rotation, so portrait photos stay upright;
* keeps the EXIF data (date taken, camera, GPS) and the colour profile. Use **Remove
  metadata** or **Prepare for upload** to strip them;
* keeps the file's modified date, so photos still sort by date;
* converts four images at a time. Sixteen 12-megapixel iPhone photos take about 1.3 s.

If `IMG_1234.jpg` already exists, you're asked whether to keep both (the new file becomes
`IMG_1234 (2).jpg`) or replace the existing file.

### What happens to the originals

You can change this under **Settings…**:

| Setting | Behaviour |
|---|---|
| **Replace originals** (default) | The originals are moved into a private backup. **Undo** in the menu brings them back, and backups are deleted after 14 days. |
| Replace and move to Trash | The originals go to the Trash. Undo restores them from there. |
| Keep originals | Results are saved next to the originals: `photo.jpg`, or `photo (rotated right).jpg` for edits. |

The same setting applies to every action that changes a file in place, such as resize,
rotate, PDF compression, MOV→MP4 or WAV→MP3. Actions that make something new (contact
sheets, combined PDFs, GIFs, trimmed clips, ZIPs) always leave the originals alone.

**Undo** works for renames and organizing too, and you can use it several times to step
back through earlier actions. Before it deletes anything, it checks that the file hasn't been
changed since.

## Command line

The same actions work from a terminal:

```bash
advanced-right-click img.jpeg ~/Pictures/*.HEIC          # HEIC → JPEG, replacing originals
advanced-right-click img.resize -o size=1600 *.jpg       # answers the dialog in advance
advanced-right-click file.rename -o name=Holiday *.jpg   # Holiday 01.jpg, Holiday 02.jpg …
advanced-right-click undo
advanced-right-click list                                 # all action ids
```

In a terminal it runs without dialogs (add `--gui` if you want them). Options you can pass
with `-o`:

| Action | Options |
|---|---|
| `img.resize` | `size=1600` or `size=50%` |
| `img.fit` | `mb=1.5` |
| `pdf.combine` | `name=Report` |
| `pdf.extract` | `pages=1-3,5,8-` |
| `pdf.compress` | `level=ebook` / `screen` / `printer` |
| `pdf.images` | `format=png150` / `png300` / `jpeg150` / `jpeg300` |
| `av.trim` | `range=0:05-1:30` |
| `file.rename` | `name=`, `find=`, `replace=`, `prefix=`, `suffix=`, `number=01`, `case=lowercase` |

## Settings file

`~/.config/advanced-right-click/settings.json`. **Settings… → Open the settings file**
opens it. The keys are:

```json
{
  "originals": "replace",            // "replace" | "trash" | "keep"
  "jpeg_quality": 92, "webp_quality": 90, "heic_quality": 85, "avif_quality": 80,
  "upload_max_px": 1600,             // "Prepare for upload" size
  "keep_backups_days": 14,
  "quick_actions": ["img.jpeg", "img.png"],   // shown at the top of the menu
  "hidden": []                       // action ids or categories, e.g. ["img.avif", "Copy"]
}
```

## How it works

* `extension/advanced_right_click_nautilus.py` is a small nautilus-python extension. It
  builds the menu from `advanced_right_click/catalog.py`. Clipboard actions run inside Files,
  so whatever you copy stays available after the menu closes.
* Every other action starts `advanced-right-click` in its own process, so a long job never
  freezes Files. It uses zenity for dialogs and progress, and `notify-send` for results.
* Results are written to a hidden temporary file next to the original and moved into place
  only when they're complete. If the job is interrupted, your files are left untouched.
* Undo records are kept in `~/.local/share/advanced-right-click/history/`.

## Compared with the macOS app

Added here: WebP/AVIF output, Office → PDF, MP3 output, compress video, checksums, and
the choice of Trash or Keep for originals.

Left out because Files already has them: *Compress together*, *Extract ZIP* and *Open
Terminal here*.

Not included: searchable PDFs. (OCR of screen areas is part of Advanced Screenshot.)

## Troubleshooting

* **There's no menu.** Check `dpkg -s python3-nautilus`, then run `nautilus -q`.
  Extension errors are logged to `~/.cache/advanced-right-click/extension.log`.
* **An action failed.** Details are logged to `~/.cache/advanced-right-click/errors.log`.
  To see full tracebacks, run it from a terminal with `ARC_DEBUG=1`.
* **A screenshot shortcut does nothing.** Run `advanced-screenshot area` in a terminal to
  see any error, and check `advanced-screenshot shortcuts list`.
* **Tests:** `~/.local/share/advanced-right-click/venv/bin/python tests/test_backend.py`,
  `/usr/bin/python3 tests/test_extension.py`, `/usr/bin/python3 tests/test_screenshot.py`,
  `/usr/bin/python3 tests/test_screenshot_overlay.py` and
  `/usr/bin/python3 tests/test_sshdrop.py`.

## License

[MIT](LICENSE)
