# Xier-Auto-Click

A Windows automation tool that monitors a screen region and auto-clicks on-screen buttons using image matching.

![Demo](assets/demo.gif)

---

## Features

| Feature | Description |
|---|---|
| **Quest Button Monitor** | Watches a screen region. If the button stops animating (goes inactive), it clicks it automatically. |
| **Auto-Click Scanner** | Scans the full screen for saved button images and clicks them whenever found. |
| **Hotkeys** | F9 = start all · F10 = stop all |
| **Persistent config** | Settings and captured templates are saved locally and survive restarts. |

---

## Requirements

### Run from EXE (recommended)

- **Windows 10 / 11** (64-bit)
- No Python needed — just run `Xier-Auto-Click.exe`
- On first launch Windows SmartScreen may warn "unrecognized app" → click **More info → Run anyway**

### Run from source (Python)

- **Python 3.10+** — [python.org](https://www.python.org/downloads/)
- Install dependencies:
  ```
  pip install -r requirements.txt
  ```

---

## How to Prepare

### 1. Build the EXE

Double-click `build.bat` or run it in a terminal:

```
build.bat
```

Output will be at `dist\Xier-Auto-Click.exe`.

### 2. Place files in a permanent folder

Copy the exe to a folder you won't move, for example:

```
C:\Tools\Xier-Auto-Click\
    Xier-Auto-Click.exe
```

The program auto-creates these alongside the exe on first run:

```
quest_btn_config.json     ← your settings
btn_templates\            ← captured button images
```

> Do **not** run from inside a zip or the Downloads folder — the config and templates need a writable location next to the exe.

---

## How to Use

### Launch

Double-click `Xier-Auto-Click.exe`.

---

### Feature ① — Quest Button Monitor

Watches a region of your screen. If the button inside that region stops animating, it clicks it.

**Setup:**
1. Make sure the button you want to monitor is visible on screen.
2. Click **📷 Set Quest Region** in the app.
3. A dark overlay appears — drag a box around the button area.
4. Click **▶ Start Monitor**.

**Settings:**

| Setting | Default | Description |
|---|---|---|
| Rounds | 3 | Frames captured per check cycle |
| Round delay | 1.5 s | Pause between each frame capture |
| Diff threshold | 5.0 | Min pixel change to consider the button "active" — lower = more sensitive |
| Cycle pause | 2.0 s | Wait between full check cycles |

---

### Feature ② — Auto-Click Scanner

Scans the full screen continuously for saved button images and clicks them on sight.

**Setup:**
1. Make the button visible on screen in its normal state.
2. Click **📷 Capture New Button**.
3. Drag a box tightly around the button.
4. Enter a name and confirm.
5. Repeat for any additional buttons.
6. Click **▶ Start Scanner**.

**Settings:**

| Setting | Default | Description |
|---|---|---|
| Match threshold | 0.80 | How closely the screen must match the template (0–1, higher = stricter) |
| Scan interval | 2.0 s | How often the full screen is scanned |
| Click cooldown | 3.0 s | Minimum wait before re-clicking the same button |

**Tips for better matching:**
- Capture the button at its normal on-screen size — don't zoom before capturing.
- Crop tightly — avoid including background or other UI around the button.
- Capture the button in its idle/default state, not mid-animation.
- Getting false positives → raise threshold toward 0.90–0.95.
- Button not being found → lower threshold slightly to 0.75.

---

### Hotkeys

| Key | Action |
|---|---|
| **F9** | Start both Monitor and Scanner |
| **F10** | Stop both Monitor and Scanner |

---

## Troubleshooting

| Problem | Solution |
|---|---|
| App doesn't start | Run from a folder with write permission (not a restricted system folder) |
| SmartScreen blocks the exe | Click "More info" → "Run anyway" |
| Button not being clicked | Confirm the region covers only the target button |
| Scanner clicks wrong things | Raise the Match threshold or re-capture the template more tightly |
| Scanner never finds the button | Lower the Match threshold or re-capture on a clean background |
| Settings reset after moving the exe | Keep `quest_btn_config.json` in the same folder as the exe |

---

## Version

**v1.3.0**
