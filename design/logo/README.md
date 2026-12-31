# Ordrett logo

Sound bars on the left become text on the right. The O is the first letter of the name.

![Overview](overview.png)

## Which file to use

| Use | File |
|---|---|
| Main logo: website, presentations, store banners | `stacked` |
| Headers, navigation, email signatures | `horizontal` |
| Avatars and places where the name is nearby | `symbol` |
| Tight spaces where the symbol is already visible | `wordmark` |
| 32 px and smaller, watermarks | `submark` |

Each one is in `svg/`, `pdf/` and `png/` (transparent) in four versions:

- `colour` for light backgrounds
- `reversed` for dark backgrounds, the main look
- `black` and `white` in one colour, for stamps, watermarks and orange backgrounds

## Colours

| | Hex | RGB |
|---|---|---|
| Orange | `#fd4b01` | 253, 75, 1 |
| Black | `#1a1c22` | 26, 28, 34 |
| White | `#f6f3f0` | 246, 243, 240 |

## App icons

`primary` is the main icon. `orange-on-black` and `black-on-orange` are alternates a user could choose.

| Platform | Files in `app-icon/` |
|---|---|
| Mac | `apple/Ordrett-*.icns`, with rounding and margin included |
| Xcode, Mac and iOS | `apple/Assets.xcassets`, with dark and tinted icons for iOS |
| App Store | `apple/square-1024-*.png`, without rounding because Apple adds it |
| Android | `android/res`: foreground, background and monochrome layers. `play-store-512.png` for Google Play |
| Web | `web/`: favicon, touch icon, manifest and the lines for `<head>` |
| Vector | `svg/` |

There are no tvOS files, because Ordrett is not made for TV.

## Rules

- The files include the smallest empty space the logo needs. Do not crop it.
- Only the O is orange next to black or white. Do not recolour other parts.
- Do not stretch, tilt or add shadows.
- Use `submark` when the symbol would be 32 px or smaller.

## Changing it

Everything is drawn in `build.py`. Edit it there and run `uv run design/logo/build.py` on a Mac. It replaces `svg`, `pdf`, `png` and `app-icon`, and the logo files in `ordrett/web`. Earlier ideas are in `exploration/`.
