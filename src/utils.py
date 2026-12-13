import shutil


def missing_tools():
    """Returns the required programs that are not available on PATH."""
    return [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
