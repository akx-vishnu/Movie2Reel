import os
import subprocess
from tqdm import tqdm
import math

def get_video_duration(input_file):
    """Get total duration of video in seconds."""
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", input_file
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return float(result.stdout.strip())
    except Exception as e:
        print(f"❌ Failed to get duration: {e}")
        return 0

def split_video(input_file, output_dir, font_path, reel_width, reel_height, part_duration, movie_title, copyright_text):
    """Split video into vertical reels with text overlays."""
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    total_duration = get_video_duration(input_file)
    if total_duration == 0:
        print("❌ Unable to read video duration. Aborting.")
        return

    total_parts = math.ceil(total_duration / part_duration)
    print(f"\n🎬 Creating 9:16 reels for: {movie_title}")
    print(f"Total parts expected: {total_parts}\n")

    # Format font path for ffmpeg filter complex on Windows
    # FFmpeg filters require escaping colons and backslashes
    escaped_font_path = font_path.replace("\\", "/").replace(":", r"\:")

    for i in tqdm(range(total_parts), desc="Overall progress", ncols=80):
        start_time = i * part_duration
        output_file = os.path.join(output_dir, f"{movie_title.replace(' ', '_')}_movie_part_{i+1}.mp4")

        # FFmpeg filter chain
        filter_complex = (
            f"scale={reel_width}:{int(reel_height*0.316)}:force_original_aspect_ratio=decrease,"
            f"pad={reel_width}:{reel_height}:(ow-iw)/2:(oh-ih)/2,"
            f"drawtext=fontfile='{escaped_font_path}':text='{movie_title}':"
            f"fontcolor=white:fontsize=62:x=(w-text_w)/2:y=500,"
            f"drawtext=fontfile='{escaped_font_path}':text='Part {i+1}':"
            f"fontcolor=white:fontsize=48:x=(w-text_w)/2:y=h-500,"
            f"drawtext=fontfile='{escaped_font_path}':text='{copyright_text}':"
            f"fontcolor=red:fontsize=42:x=(w-text_w)/2:y=h-150"
        )

        cmd = [
            "ffmpeg",
            "-ss", str(start_time),
            "-t", str(part_duration),
            "-i", input_file,
            "-vf", filter_complex,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-y",  # overwrite
            output_file
        ]

        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        if result.returncode != 0:
            print(f"\n⚠️ ffmpeg failed on part {i+1}.")
            print("──────────── ffmpeg stderr ────────────")
            print(result.stderr.strip())
            print("───────────────────────────────────────\n")

    print(f"\n✅ Splitting complete! Output saved to {output_dir}")
