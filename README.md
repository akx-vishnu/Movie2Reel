# 🎬 Movie2Reel

[![tests](https://github.com/akx-vishnu/Movie2Reel/actions/workflows/tests.yml/badge.svg)](https://github.com/akx-vishnu/Movie2Reel/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![FFmpeg](https://img.shields.io/badge/requires-FFmpeg-green)

Turn a long video into ready-to-post **9:16 vertical reels** for TikTok, Instagram Reels and YouTube Shorts, with your title, part numbers and your own watermark. Use it from a web page or the command line. Everything runs on your own computer.

![Movie2Reel web interface](docs/web.jpg)

## ✨ Features

- **Web interface** with drag and drop, a live preview, a reel-count estimate and zip download
- **Automatic splitting** into parts of 59 seconds (or any length), evening out a very short last part
- **Three vertical styles:** blurred background, fill the screen, or black bars
- **Your watermark:** type your own handle, or leave it empty
- **Trim** intros and credits with start and end times
- **Organise** reels into batch folders, so you know what you've uploaded
- **Resume** an interrupted run (command line)

## 🚀 Quick start

You need **Python 3.8+** and **FFmpeg** (both `ffmpeg` and `ffprobe` on your `PATH`).

| System | Install FFmpeg |
|---|---|
| Windows | `winget install ffmpeg` |
| macOS | `brew install ffmpeg` |
| Linux | `sudo apt install ffmpeg` |

```bash
git clone https://github.com/akx-vishnu/Movie2Reel.git
cd Movie2Reel
pip install -r requirements.txt
python main.py web
```

The page opens at `http://127.0.0.1:8765`. Choose a video, type a title, click **Create reels**.

## 🌐 Web interface

1. Drop in a video (MP4, MKV, MOV, AVI, WEBM, up to 20 GB).
2. Type a title and, if you like, your handle.
3. Pick a background and reel length.
4. Optionally group the reels into folders. The zip then contains one folder per batch.
5. Download everything as a zip, or one reel at a time.

Reels are kept under `output_reels/web/`. Delete that folder when you're done.

> **Local use only.** The server listens on `127.0.0.1` and has no logins or usage limits. Do not expose it to a network or host it publicly.

## ⌨️ Command line

Run `python main.py` with no arguments for a guided, question-by-question mode.

### Split

```bash
python main.py split -i video.mp4 -t "My Travel Vlog"
python main.py split -i gameplay.mkv -t "Funny Moments" -d 45 -w "@yourname" --start 1:30
```

| Option | Meaning | Default |
|---|---|---|
| `-i`, `--input` | Video file (required) | |
| `-t`, `--title` | Title shown on each reel (required) | |
| `-w`, `--watermark` | Your handle (`-c` and `--copyright` also work) | `WATERMARK_TEXT` variable, else none |
| `-d`, `--duration` | Seconds per reel | `59` |
| `-b`, `--background` | `blur`, `crop` or `black` | `blur` |
| `--start`, `--end` | Seconds, `MM:SS` or `HH:MM:SS` | whole video |
| `-r`, `--resolution` | `WIDTHxHEIGHT` | `1080x1920` |
| `-o`, `--output` | Output folder | `output_reels` |
| `-f`, `--font` | TTF font file | bundled Quattrocento Bold |
| `--resume` | Keep reels that already exist (use the same settings) | off |

Reels are named `My_Travel_Vlog_movie_part_1.mp4`, `..._part_2.mp4` and so on.

### Organise

```bash
python main.py organize                      # 15 reels per folder
python main.py organize --dir my_folder --batch-size 10
```

Creates folders such as `My_Travel_Vlog_batch_1`. Only reels made by this tool are moved, existing files are never overwritten, and running it again tops up the last batch.

## 📁 Project structure

```text
Movie2Reel/
├── main.py              # Command line and interactive mode
├── src/
│   ├── movie2reel.py    # Splitting and FFmpeg filters
│   ├── filesplitter.py  # Batch folders
│   ├── web.py           # Local web server
│   ├── index.html       # Web page
│   └── utils.py
├── assets/              # Default font (Quattrocento, SIL Open Font License)
├── tests/
└── docs/
```

## ✅ Tests

```bash
python -m unittest discover tests
```

## ⚖️ Use your own footage

Only use videos you own or are licensed to use. Posting parts of other people's films or shows is copyright infringement, and a watermark does not change that.

## 🤝 Contributing

Issues and pull requests are welcome.

## 📜 Usage terms

Free to use. Not for resale or redistribution. The bundled Quattrocento font is licensed separately under the [SIL Open Font License](https://openfontlicense.org).

## Author

Built by [Akshaj V Nair](https://akshajvnair.vercel.app).

[![GitHub: akx-vishnu](https://img.shields.io/badge/GitHub-akx--vishnu-181717?logo=github)](https://github.com/akx-vishnu)
