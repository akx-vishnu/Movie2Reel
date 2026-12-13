import argparse
import os
import sys

from src.filesplitter import split_files_into_folders
from src.movie2reel import BACKGROUNDS, DEFAULT_FONT_PATH, Options, ReelError, split_video
from src.utils import missing_tools
from src.web import serve

DEFAULT_OUTPUT_DIR = "output_reels"
DEFAULT_FILES_PER_FOLDER = 15
DEFAULT_PORT = 8765


def positive_int(text):
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def get_args():
    parser = argparse.ArgumentParser(description="Movie2Reel: Split a video into 9:16 vertical reels and organize them.")
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")
    env_watermark = os.getenv("WATERMARK_TEXT") or os.getenv("COPYRIGHT_TEXT", "")

    split = subparsers.add_parser("split", help="Split a video into reels")
    split.add_argument("-i", "--input", required=True, help="Path to input video file")
    split.add_argument("-t", "--title", required=True, help="Title to display on the reels")
    split.add_argument("-w", "--watermark", "-c", "--copyright", dest="watermark", default=env_watermark,
                       help="Your handle, e.g. @yourname (default: none)")
    split.add_argument("-o", "--output", default=DEFAULT_OUTPUT_DIR, help=f"Output directory (default: {DEFAULT_OUTPUT_DIR})")
    split.add_argument("-f", "--font", default=DEFAULT_FONT_PATH, help="Path to a TTF font file")
    split.add_argument("-d", "--duration", type=positive_int, default=59, help="Seconds per reel (default: 59)")
    split.add_argument("-r", "--resolution", default="1080x1920", help="WIDTHxHEIGHT (default: 1080x1920)")
    split.add_argument("-b", "--background", choices=BACKGROUNDS, default="blur", help="Fill around the video (default: blur)")
    split.add_argument("--start", default="", help="Skip everything before this time (seconds or HH:MM:SS)")
    split.add_argument("--end", default="", help="Stop at this time (seconds or HH:MM:SS)")
    split.add_argument("--resume", action="store_true", help="Keep reels that already exist")

    organize = subparsers.add_parser("organize", help="Organize reels into batches")
    organize.add_argument("-d", "--dir", default=DEFAULT_OUTPUT_DIR, help=f"Folder with the reels (default: {DEFAULT_OUTPUT_DIR})")
    organize.add_argument("-b", "--batch-size", type=positive_int, default=DEFAULT_FILES_PER_FOLDER,
                          help=f"Files per folder (default: {DEFAULT_FILES_PER_FOLDER})")

    web = subparsers.add_parser("web", help="Open the web interface on this computer")
    web.add_argument("-p", "--port", type=positive_int, default=DEFAULT_PORT, help=f"Port (default: {DEFAULT_PORT})")
    web.add_argument("-o", "--output", default=DEFAULT_OUTPUT_DIR, help="Output directory")
    web.add_argument("--no-browser", action="store_true", help="Do not open a browser")
    return parser


def require_ffmpeg():
    missing = missing_tools()
    if missing:
        print(f"❌ Not found on your PATH: {', '.join(missing)}.")
        print("Install ffmpeg from https://ffmpeg.org/download.html and add it to your PATH.")
        sys.exit(1)


def run_split(options):
    """Runs a split with a progress bar. Returns the process exit code."""
    from tqdm import tqdm

    require_ffmpeg()
    bar = None

    def progress(done, total):
        nonlocal bar
        if bar is None:
            bar = tqdm(total=total, desc="Overall progress", ncols=80)
        bar.update(done - bar.n)

    try:
        created, failures = split_video(options, on_progress=progress)
    except ReelError as error:
        print(f"❌ {error}")
        return 1
    finally:
        if bar is not None:
            bar.close()

    for number, message in failures:
        print(f"\n⚠️ ffmpeg failed on part {number}:\n{message}")
    if failures:
        print(f"\n❌ {len(failures)} part(s) failed, {len(created)} created.")
        return 1
    print(f"\n✅ Done. {len(created)} reel(s) saved to {os.path.abspath(options.output_dir)}")
    return 0


def ask(prompt, default=""):
    # Windows "Copy as path" wraps paths in quotes.
    return input(prompt).strip().strip('"') or default


def ask_int(prompt, default):
    while True:
        answer = ask(prompt)
        if not answer:
            return default
        if answer.isdigit() and int(answer) > 0:
            return int(answer)
        print("Please enter a whole number greater than 0.")


def interactive_mode():
    print("🎬 Welcome to Movie2Reel Interactive Mode!")
    print("  1: Split a video into reels")
    print("  2: Organize existing reels into folders")
    print("  3: Open the web interface")
    choice = ask("Enter 1, 2 or 3: ")

    if choice == "1":
        print("\n--- Split Video ---")
        options = Options(
            input_file=ask("Path to the video file: "),
            title=input("Title: ").strip(),
            watermark=input("Your watermark / handle, e.g. @yourname (Enter for none): ").strip(),
            output_dir=ask(f"Output directory (Enter for '{DEFAULT_OUTPUT_DIR}'): ", DEFAULT_OUTPUT_DIR),
            duration=ask_int("Seconds per reel (Enter for 59): ", 59),
            background=ask("Background: blur, crop or black (Enter for blur): ", "blur").lower(),
            resolution=ask("Resolution (Enter for '1080x1920'): ", "1080x1920"),
        )
        return run_split(options)
    if choice == "2":
        print("\n--- Organize Reels ---")
        folder = ask(f"Directory to organize (Enter for '{DEFAULT_OUTPUT_DIR}'): ", DEFAULT_OUTPUT_DIR)
        split_files_into_folders(os.path.abspath(folder), ask_int("Files per folder (Enter for 15): ", DEFAULT_FILES_PER_FOLDER))
        return 0
    if choice == "3":
        require_ffmpeg()
        serve(DEFAULT_OUTPUT_DIR, DEFAULT_PORT)
        return 0
    print("Invalid choice. Exiting.")
    return 1


def main():
    # A redirected Windows console cannot encode every character we print.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    parser = get_args()
    if len(sys.argv) == 1:
        return interactive_mode()

    args = parser.parse_args()
    if args.command == "split":
        return run_split(Options(
            input_file=args.input, title=args.title, watermark=args.watermark,
            output_dir=args.output, font_path=args.font, duration=args.duration,
            resolution=args.resolution, background=args.background,
            start=args.start, end=args.end, resume=args.resume,
        ))
    if args.command == "organize":
        split_files_into_folders(os.path.abspath(args.dir), args.batch_size)
        return 0
    if args.command == "web":
        require_ffmpeg()
        serve(args.output, args.port, open_browser=not args.no_browser)
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
