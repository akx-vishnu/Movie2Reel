import argparse
import os
import sys
from src.utils import check_ffmpeg
from src.movie2reel import split_video
from src.filesplitter import split_files_into_folders

# --- Configuration Defaults ---
DEFAULT_FONT_PATH = os.path.join("assets", "Quattrocento-Bold.ttf")
DEFAULT_OUTPUT_DIR = "output_reels"
DEFAULT_RESOLUTION = "1080x1920"
DEFAULT_PART_DURATION = 59
DEFAULT_COPYRIGHT = "@z_moviehub"
DEFAULT_FILES_PER_FOLDER = 15

def get_args():
    parser = argparse.ArgumentParser(description="Movie2Reel: Split a movie into 9:16 vertical reels and organize them.")
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # Command: split
    split_parser = subparsers.add_parser("split", help="Split a video into reels")
    split_parser.add_argument("-i", "--input", required=True, help="Path to input video file")
    split_parser.add_argument("-t", "--title", required=True, help="Title of the movie to display on the reels")
    split_parser.add_argument("-o", "--output", default=DEFAULT_OUTPUT_DIR, help=f"Output directory (default: {DEFAULT_OUTPUT_DIR})")
    split_parser.add_argument("-f", "--font", default=DEFAULT_FONT_PATH, help=f"Path to TTF font file (default: {DEFAULT_FONT_PATH})")
    split_parser.add_argument("-c", "--copyright", default=os.getenv("COPYRIGHT_TEXT", DEFAULT_COPYRIGHT), help="Copyright text to overlay")
    split_parser.add_argument("-d", "--duration", type=int, default=DEFAULT_PART_DURATION, help=f"Duration of each reel in seconds (default: {DEFAULT_PART_DURATION})")
    split_parser.add_argument("-r", "--resolution", default=DEFAULT_RESOLUTION, help=f"Resolution 'WIDTHxHEIGHT' (default: {DEFAULT_RESOLUTION})")

    # Command: organize
    org_parser = subparsers.add_parser("organize", help="Organize reels into batches")
    org_parser.add_argument("-d", "--dir", default=DEFAULT_OUTPUT_DIR, help=f"Directory containing the generated reels (default: {DEFAULT_OUTPUT_DIR})")
    org_parser.add_argument("-b", "--batch-size", type=int, default=DEFAULT_FILES_PER_FOLDER, help=f"Number of files per sub-folder instance (default: {DEFAULT_FILES_PER_FOLDER})")

    return parser

def interactive_mode():
    print("🎬 Welcome to Movie2Reel Interactive Mode!")
    print("What would you like to do?")
    print("  1: Split a video into reels")
    print("  2: Organize existing reels into folders")
    
    choice = input("Enter 1 or 2: ").strip()
    
    if choice == "1":
        print("\n--- Split Video ---")
        input_file = input("Enter path to input video file (e.g., input.mp4): ").strip()
        title = input("Enter movie title: ").strip()
        
        # Optional arguments with defaults
        output = input(f"Enter output directory (Press Enter for '{DEFAULT_OUTPUT_DIR}'): ").strip() or DEFAULT_OUTPUT_DIR
        font = input(f"Enter font path (Press Enter for '{DEFAULT_FONT_PATH}'): ").strip() or DEFAULT_FONT_PATH
        duration_str = input(f"Enter reel duration in seconds (Press Enter for {DEFAULT_PART_DURATION}): ").strip()
        duration = int(duration_str) if duration_str.isdigit() else DEFAULT_PART_DURATION
        resolution = input(f"Enter resolution (Press Enter for '{DEFAULT_RESOLUTION}'): ").strip() or DEFAULT_RESOLUTION
        copyright_text = input(f"Enter copyright text (Press Enter for '{DEFAULT_COPYRIGHT}'): ").strip() or DEFAULT_COPYRIGHT

        # Proceed directly like the CLI split command
        if not check_ffmpeg():
            print("❌ Error: ffmpeg is not installed or not available in the system PATH.")
            print("Please install ffmpeg from https://ffmpeg.org/download.html and add it to your PATH.")
            sys.exit(1)

        absolute_input = os.path.abspath(input_file)
        absolute_output = os.path.abspath(output)
        absolute_font = os.path.abspath(font)

        if not os.path.exists(absolute_input):
            print(f"❌ Input file not found: {absolute_input}")
            sys.exit(1)
        
        if not os.path.exists(absolute_font):
            print(f"❌ Font file not found: {absolute_font}")
            sys.exit(1)

        try:
            width, height = map(int, resolution.lower().split("x"))
        except ValueError:
            print("❌ Invalid resolution format. Use WIDTHxHEIGHT (e.g., 1080x1920)")
            sys.exit(1)

        split_video(
            input_file=absolute_input,
            output_dir=absolute_output,
            font_path=absolute_font,
            reel_width=width,
            reel_height=height,
            part_duration=duration,
            movie_title=title,
            copyright_text=copyright_text
        )

    elif choice == "2":
        print("\n--- Organize Reels ---")
        output_dir = input(f"Enter directory to organize (Press Enter for '{DEFAULT_OUTPUT_DIR}'): ").strip() or DEFAULT_OUTPUT_DIR
        batch_size_str = input(f"Enter number of files per folder (Press Enter for {DEFAULT_FILES_PER_FOLDER}): ").strip()
        batch_size = int(batch_size_str) if batch_size_str.isdigit() else DEFAULT_FILES_PER_FOLDER
        
        absolute_dir = os.path.abspath(output_dir)
        split_files_into_folders(absolute_dir, batch_size)
    else:
        print("Invalid choice. Exiting.")
        sys.exit(1)


def main():
    parser = get_args()
    
    # If no arguments are provided, launch interactive mode
    if len(sys.argv) == 1:
        interactive_mode()
        sys.exit(0)

    args = parser.parse_args()

    # Determine command or show help (for unexpected cases)
    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "split":
        if not check_ffmpeg():
            print("❌ Error: ffmpeg is not installed or not available in the system PATH.")
            print("Please install ffmpeg from https://ffmpeg.org/download.html and add it to your PATH.")
            sys.exit(1)

        absolute_input = os.path.abspath(args.input)
        absolute_output = os.path.abspath(args.output)
        absolute_font = os.path.abspath(args.font)

        if not os.path.exists(absolute_input):
            print(f"❌ Input file not found: {absolute_input}")
            sys.exit(1)
        
        if not os.path.exists(absolute_font):
            print(f"❌ Font file not found: {absolute_font}")
            sys.exit(1)

        try:
            width, height = map(int, args.resolution.lower().split("x"))
        except ValueError:
            print("❌ Invalid resolution format. Use WIDTHxHEIGHT (e.g., 1080x1920)")
            sys.exit(1)

        split_video(
            input_file=absolute_input,
            output_dir=absolute_output,
            font_path=absolute_font,
            reel_width=width,
            reel_height=height,
            part_duration=args.duration,
            movie_title=args.title,
            copyright_text=args.copyright
        )

    elif args.command == "organize":
        absolute_dir = os.path.abspath(args.dir)
        split_files_into_folders(absolute_dir, args.batch_size)

if __name__ == "__main__":
    main()
