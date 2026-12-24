![logo](./logo.png "Lazy Hippo")

[![CI](https://github.com/isaiah1112/lazy-hippo/actions/workflows/lint-and-test.yml/badge.svg)](https://github.com/isaiah1112/lazy-hippo/actions/workflows/lint-and-test.yml)
[![PyPI version](https://img.shields.io/pypi/v/lazy-hippo.svg)](https://pypi.org/project/lazy-hippo/)
[![Python versions](https://img.shields.io/pypi/pyversions/lazy-hippo.svg)](https://pypi.org/project/lazy-hippo/)
[![License](https://img.shields.io/github/license/isaiah1112/lazy-hippo.svg)](./LICENSE)
[![Architecture diagram](https://gitdiagram.com/diagram-badge.svg)](https://gitdiagram.com/isaiah1112/lazy-hippo?utm_source=readme&utm_medium=badge)

# lazy-hippo

`lazy-hippo` is a small command-line utility for manipulating video files without re-encoding, built on top of `ffmpeg` and `ffprobe`.

## Table of Contents
- Getting Started
- Installation
- Dependencies
- Usage
  - info
  - split
  - join
  - repack
  - gif-preview
  - extract
- Contributing
- Releasing
- License
- Supported Python Versions

## Getting Started
Before using lazy-hippo, install the native tools it depends on:

- ffmpeg — https://ffmpeg.org
- ffprobe — included with ffmpeg

On macOS you can install with Homebrew:
```bash
brew install ffmpeg
```

## Installation
Recommended (uses the repository Makefile to create a venv with `uv`):

```bash
make install
```

Skip virtualenv creation:

```bash
make install UV_INSTALL=0
```

Alternatively, install with pip in an existing venv:

```bash
pip install -e .
```

## Dependencies
- ffmpeg
- ffprobe

## Shell completion
If you install the project using `pip install -e .` or another packaging tool producing the `lazy-hippo` console script, Click can generate shell completion for bash, zsh, and fish.

Enable it in your current shell:

```bash
# bash
eval "$(_LAZY_HIPPO_COMPLETE=bash_source lazy-hippo)"

# zsh
eval "$(_LAZY_HIPPO_COMPLETE=zsh_source lazy-hippo)"

# fish
_LAZY_HIPPO_COMPLETE=fish_source lazy-hippo | source
```

The built-in completion hook is automatically wired up when the installed command name is `lazy-hippo`.

## Usage
Run `lazy-hippo --help` or any subcommand with `--help` for full options.

Subcommands:
- info — print video metadata
- split — extract chunks from a video
- join — concatenate multiple files
- repack — change container (no re-encoding)
- gif-preview — generate a preview GIF
- extract — save periodic frames or copy audio from a video

### Info
Get basic human-readable metadata (use `-f json` for full JSON output):

```bash
lazy-hippo info my-video.mp4
```

Example:
```
filename: my-video.mp4
duration: 1816s
size: 327MB
bit_rate: 1509kb/s
codec_name: h264
height: 480
```

### Split
Specify chunks using start/stop pairs. Times may be seconds (e.g., `25 50`) or timecodes (`1:25 3:45`). Supports hh:mm:ss.

Single chunk:
```bash
lazy-hippo split -C 5 25 my-video.mp4
# -> my-video-0.mp4
```

Multiple chunks (order doesn't matter):
```bash
lazy-hippo split -C 5 25 -C 3:30 4:55 -C 1:00 2:00 test.m4v
# -> test-0.m4v, test-1.m4v, test-2.m4v
```

Fixed-length chunks:
```bash
lazy-hippo split -E 6 my-video.mp4
# splits video into 6-second segments
```

Notes:
- Uses stream-copying (no re-encode) where possible.
- Filenames preserve the original suffix by default.

### Join
Concatenate multiple files into one (container-compatible inputs):

```bash
lazy-hippo join -o joined-video.mp4 part1.mp4 part2.mp4 part3.mp4
```

### Repack
Change the container without re-encoding. Video can be repacked between MKV and MP4, and audio-only Matroska files can be repacked to M4A:

```bash
lazy-hippo repack -f mp4 input.mkv
# -> input.mp4
```

```bash
lazy-hippo repack -f m4a input_audio.mka
# -> input_audio.m4a
```

M4A output is audio-only; video-containing inputs are rejected rather than silently dropping video. Repacking copies audio without re-encoding. If the source codec is not supported by the M4A container, FFmpeg reports the error.

### GIF-Preview
Create a preview GIF composed of short clips across the video. Defaults: 3s clips, 5 fps, 320px height, 60s intervals.

```bash
lazy-hippo gif-preview input.mp4
```

Options include `--start`, `--stop`, `--length`, `--fps`, `--scale`, and `--step`. Use `--help` for details.

### Extract
Extract frames at specified intervals into an `extracted_frames/` directory by default. You can specify a custom output directory with `-o`, including nested paths:

```bash
lazy-hippo extract input.mp4
```

```bash
lazy-hippo extract -o outputs/frames input.mp4
```

To extract the first audio stream without re-encoding, use `--mode audio`. By default, the audio is written beside the input as `<input-stem>_audio.mka`:

```bash
lazy-hippo extract --mode audio input.mp4
```

Specify a different audio output file with `--audio-output`:

```bash
lazy-hippo extract --mode audio --audio-output outputs/sound.mka input.mp4
```

Audio extraction uses stream copy, so the output container must support the source audio codec. The default Matroska Audio (`.mka`) container supports a broad range of audio codecs. Frame-only options such as `--step` and `--every-frame` are not accepted in audio mode.

## Contributing
- Create a feature branch from `master`, add tests, and open a PR targeting `master`.
- Run unit tests with your preferred test runner (project uses unittest).
- Keep changes small and focused; update README and add usage examples for new features.

## Releasing
- Merge release-ready changes into `master`; CI must pass before creating a release tag.
- Versions come from tags named `vMAJOR.MINOR.PATCH` (for example, `v2.2.0`).
- To stage a development build, manually run the **Publish to TestPyPI** workflow on `master`.
- Push a `vMAJOR.MINOR.PATCH` tag that points to `master` to trigger the PyPI release workflow. It publishes to PyPI, then creates a GitHub Release with generated notes.

## License
MIT License

## Supported Python Versions
This project supports Python 3.11 through 3.15. See the [Python Developer's
Guide](https://devguide.python.org/versions/) for release lifecycle details.

## Contact / Support
Open an issue on the repository for bugs and feature requests.
