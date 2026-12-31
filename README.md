# iris

A color scheme generator for Linux ricing. Like pywal or matugen, but with semantic colors.

## Why this exists

Most color generators look terrible on light wallpapers, especially pastel ones. They either wash out completely or generate colors with no saturation. pywal tends to extract muddy browns from soft pink/blue wallpapers. matugen does better but still skews everything toward Material You's specific aesthetic.

iris handles pastels differently. It keeps the wallpaper's mood but turns it into a usable palette: a quiet, tinted background, readable foregrounds, and a few accents that actually pop. Light mode gets proper contrast (around 7:1 for text) instead of the barely-readable gray-on-white you get elsewhere.

Pure black backgrounds (#000000) and pure white (#ffffff) are avoided unless the wallpaper really is mostly black or white. Otherwise the background gets a small tint from the wallpaper, which makes the whole thing feel more cohesive.

The colors are clustered in OKLab and mixed in OKLCH, so lightness and hue behave the way your eyes expect. The edges of the image are sampled separately too: if the wallpaper is a solid field with a character or object in the middle, the background comes from that field instead of the subject. Contrast targets are checked for every role, and syntax colors are spread around the hue wheel instead of dumping whatever colors the wallpaper happened to contain.

Works pretty well on most wallpapers. Some extract weird colors, that's just how it is. Complex gradients or wallpapers with 10 competing colors confuse the clustering. If you get a bad palette, try forcing dark or light mode, or just use a different wallpaper.

---

## Screenshots

![](./screenshots/1.png)
---
![](./screenshots/2.png)
---
![](./screenshots/3.png)
---
![](./screenshots/4.png)
---
![](./screenshots/5.png)
---
![](./screenshots/6.png)

---

## Installation

### From source

```bash
git clone https://github.com/Harman1307/iris
cd iris
pip install .
```

Requires Python 3.9+, Pillow and numpy.

### From the AUR

```bash
yay -S iris-colors
```

## Usage

```bash
iris ~/wallpapers/mountain.jpg
```

That's it. Colors get written to `~/.cache/iris/`. The wallpaper can also be passed with `-i` / `--image` or `--wallpaper`:

```bash
iris -i ~/wallpapers/mountain.jpg
iris --wallpaper ~/wallpapers/mountain.jpg
```

Force dark or light mode:

```bash
iris ~/wallpapers/mountain.jpg --dark 1
iris ~/wallpapers/mountain.jpg --dark 0
```

`--glass` nudges the background for a transparent or blurred terminal/bar setup. It works as a flag or with an explicit value:

```bash
iris ~/wallpapers/mountain.jpg --glass
iris ~/wallpapers/mountain.jpg --glass 1
```

Print only the palette as JSON (no theme files are written):

```bash
iris ~/wallpapers/mountain.jpg --json-only
```

`--debug` prints the stats, chosen clusters and final LCH values to stderr. `--version` prints the installed version.

---

## Applying colors

### Terminal (any terminal emulator)

Add this to your `~/.bashrc` or `~/.zshrc`:

```bash
cat ~/.cache/iris/sequences
```

This themes your terminal immediately. Works in kitty, alacritty, foot, whatever.

### Shell scripts

```bash
source ~/.cache/iris/colors.sh

echo "Background: $bg"
echo "Accent: $accent"
```

### Kitty

```bash
ln -sf ~/.cache/iris/colors-kitty.conf ~/.config/kitty/current-theme.conf
```

Then in your `kitty.conf`:

```conf
include current-theme.conf
```

### Hyprland

In your `hyprland.conf`:

```conf
source = ~/.cache/iris/colors-hypr.conf
```

Then use the colors:

```conf
general {
    col.active_border = $accent
    col.inactive_border = $surface
}
```

### Waybar

In your `style.css`:

```css
@import "~/.cache/iris/colors-waybar.css";
```

### Wayle

Use `~/.cache/iris/colors-wayle.toml` in your Wayle config.

---

## Custom templates

Put templates in `~/.config/iris/templates/` (or `$XDG_CONFIG_HOME/iris/templates/`).

Example `~/.config/iris/templates/rofi.rasi`:

```
* {
    bg: {bg};
    fg: {fg};
    accent: {accent};
}
```

After running iris, the output shows up in `~/.cache/iris/rofi.rasi`.

You can use any color variable: `{bg}`, `{fg}`, `{accent}`, `{red}`, `{green}`, `{yellow}`, `{surface}`, `{dim}`, the syntax colors, or terminal colors `{color0}` through `{color15}`.

Also works: `{bg.rgb}` for `r, g, b` format and `{bg.strip}` for hex without the `#`. Files in your custom template folder override built-in templates with the same name.

---

## Migrating from pywal

```bash
iris ~/wallpaper.jpg --compat wal
```

This writes `colors.json`, `colors.sh` and `sequences` to `~/.cache/wal/` so your existing configs keep working. You don't have to change a single line in your dotfiles.

Once you're ready, gradually switch to iris's native paths.

---

## What colors you get

**Semantic colors:**

- `bg` — background
- `fg` — foreground text
- `surface` — slightly lighter/darker than bg (for cards, panels)
- `dim` — dimmed text
- `accent` — primary accent color
- `red`, `green`, `yellow` — semantic colors

**Syntax highlighting:**

- `syntax_keyword`, `syntax_string`, `syntax_func`, `syntax_type`, `syntax_const`, `syntax_comment`, `syntax_param`, `syntax_operator`

**Other:**

- `dark` — whether the palette is dark
- `tone_l` — average OKLab lightness of the wallpaper
- `color0` through `color15` — standard ANSI colors, used in the shell/CSS/template outputs

Everything gets written to JSON, shell variables, CSS variables, and terminal escape sequences.

---

## How it actually works

1. Loads the wallpaper (using a cached thumbnail when available and the first frame for videos), then scales it down to 160px for speed
2. Samples the border separately to detect solid-color backgrounds behind a subject
3. Converts pixels to OKLab / OKLCH and reads tone, chroma, warm/cool balance, and whether the image is monochrome line art
4. Runs weighted k-means with 12 clusters; center pixels and chromatic pixels count a little more
5. Picks dark or light mode from the wallpaper's lightness distribution (or uses `--dark`)
6. Builds the background from the border field, a stable dark/light base, or the paper tone for light wallpapers, with only a small hue/chroma tint
7. Picks a readable foreground against the background, then dim text, surface, accent and the three semantic colors with contrast targets (roughly 7:1 for body text, 3–5:1 for the rest)
8. Generates 7 syntax colors by picking distinct hues from the wallpaper's palette and rotating around the wheel, plus a muted comment color
9. Caches the result under `~/.cache/wallpaper-colors/` so switching back to a wallpaper you've used is instant

Auto-detects dark/light mode from average lightness and pixel distribution. Override it with `--dark 1` or `--dark 0`.

---

## For Quickshell users

If you're already using iris with Quickshell, add `--json-only`:

```qml
Process {
    command: [
        "iris",
        "--wallpaper", wallpaperPath,
        "--json-only",
        "--dark", darkMode ? "1" : "0",
        "--glass", "1"
    ]
    stdout: SplitParser {
        onRead: data => applyColors(JSON.parse(data))
    }
}
```

This prints only the JSON and skips the theme files. Your QML handles the rest.

---

## Known issues

- **Some wallpapers extract bad colors.** Complex gradients or competing dominant colors can confuse the clustering. If it looks weird, try a different wall or force dark/light mode.
- **Syntax colors might clash on grayscale wallpapers.** The algorithm injects hue where none exists. It's intentional (all-gray syntax highlighting sucks) but sometimes looks off.
- **First run is slower.** Pillow and numpy take a moment to load. Subsequent runs are fast because of caching.
- **Video wallpapers need ffmpeg** to extract a frame. Images work without it.

---

## Files it writes

```
~/.cache/iris/
├── colors.json              # Full theme (your native format)
├── colors.sh                # Shell variables
├── colors.css               # CSS variables
├── sequences                # Terminal escape sequences
├── colors-kitty.conf        # Kitty theme
├── colors-hypr.conf         # Hyprland colors
├── colors-waybar.css        # Waybar colors
└── colors-wayle.toml        # Wayle colors

~/.cache/wallpaper-colors/
└── <hash>.json              # Cached colors per wallpaper
```

If you use `--compat wal`, it also writes to `~/.cache/wal/`.

---

## Credits

The algorithm is mine, but the idea of extracting colors from wallpapers obviously isn't new. Inspired by pywal, matugen, and every rice on r/unixporn that does live theming.

---

## License

MIT. Do whatever.

---
