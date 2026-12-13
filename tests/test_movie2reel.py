"""Run with: python -m unittest discover tests"""
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile
import urllib.error
import urllib.parse
import urllib.request

from src.filesplitter import split_files_into_folders
from src.movie2reel import Options, ReelError, parse_resolution, parse_time, plan_parts, safe_name, split_video
from src.utils import missing_tools
from src.web import create_server, group_reels


def touch(*parts):
    open(os.path.join(*parts), "w").close()


class HelperTests(unittest.TestCase):
    def test_safe_name_stays_in_the_output_folder(self):
        for title in ("../escaped", "..\\..\\x", "Face/Off", "Who Am I?", "..."):
            name = safe_name(title)
            self.assertEqual(os.path.basename(name), name)
            self.assertFalse(set(name) & set('<>:"/\\|?*'))
            self.assertFalse(name.startswith("."))

    def test_bad_values_are_rejected(self):
        for bad in ("1080", "1081x1920", "0x0", "axb"):
            with self.assertRaises(ReelError):
                parse_resolution(bad)
        with self.assertRaises(ReelError):
            parse_time("-5")
        self.assertEqual(parse_time("1:02:03"), 3723)

    def test_tiny_last_part_is_evened_out(self):
        parts = plan_parts(0, 120, 59)
        self.assertEqual(len(parts), 3)
        self.assertTrue(all(10 < length <= 59 for _, length in parts))
        self.assertAlmostEqual(sum(length for _, length in parts), 120)


class OrganizeTests(unittest.TestCase):
    def test_web_grouping(self):
        self.assertEqual(group_reels("A B", ["1", "2", "3"], 2),
                         [{"name": "A_B_batch_1", "files": ["1", "2"]}, {"name": "A_B_batch_2", "files": ["3"]}])
        self.assertEqual(group_reels("A", ["1"], 0), [{"name": "", "files": ["1"]}])

    def test_only_reels_are_moved_and_reruns_top_up(self):
        with tempfile.TemporaryDirectory() as folder:
            touch(folder, "holiday_video.mp4")
            for number in (1, 2, 3):
                touch(folder, f"a_movie_part_{number}.mp4")
            self.assertEqual(split_files_into_folders(folder, 2), 3)
            touch(folder, "a_movie_part_4.mp4")
            touch(folder, "a_movie_part_1.mp4")
            self.assertEqual(split_files_into_folders(folder, 2), 1)
            self.assertIn("holiday_video.mp4", os.listdir(folder))
            self.assertIn("a_movie_part_1.mp4", os.listdir(folder))
            self.assertEqual(sorted(os.listdir(os.path.join(folder, "a_batch_2"))),
                             ["a_movie_part_3.mp4", "a_movie_part_4.mp4"])

    def test_zero_batch_size(self):
        with self.assertRaises(ValueError):
            split_files_into_folders(".", 0)


@unittest.skipIf(missing_tools(), "ffmpeg not installed")
class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.video = os.path.join(cls.temp.name, "in.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=2",
                        "-f", "lavfi", "-i", "sine=d=2", "-shortest", cls.video], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def split(self, title, **extra):
        out = tempfile.mkdtemp(dir=self.temp.name)
        options = Options(input_file=self.video, title=title, output_dir=out, resolution="360x640", **extra)
        return out, split_video(options)

    def test_difficult_titles(self):
        for title in ("Ocean's Eleven", "Dune: Part Two", "100% Wolf", "Who Am I?", "../up",
                      "a',negate,drawtext=text='b", "%{localtime}", "A very long title " * 6):
            with self.subTest(title=title):
                out, (created, failures) = self.split(title, watermark="@me's: 100%")
                self.assertEqual(failures, [])
                self.assertEqual(os.listdir(out), created)

    def test_backgrounds_and_resume(self):
        for background in ("blur", "crop", "black"):
            out, (created, failures) = self.split("x", background=background)
            self.assertEqual((len(created), failures), (1, []))
        options = Options(input_file=self.video, title="x", output_dir=out, resolution="360x640", resume=True)
        self.assertEqual(split_video(options), ([], []))

    def test_playlist_is_rejected(self):
        playlist = os.path.join(self.temp.name, "evil.mp4")
        with open(playlist, "w") as handle:
            handle.write("ffconcat version 1.0\nfile in.mp4\n")
        with self.assertRaises(ReelError):
            split_video(Options(input_file=playlist, title="x", output_dir=self.temp.name))

    def test_web_upload_and_protection(self):
        server = create_server(os.path.join(self.temp.name, "out"), 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}"
        query = urllib.parse.urlencode({"filename": "in.mp4", "title": "Web", "resolution": "360x640",
                                        "duration": "1", "batch": "1"})
        with open(self.video, "rb") as handle:
            body = handle.read()

        def status(path, data=None, headers={}):
            try:
                with urllib.request.urlopen(urllib.request.Request(base + path, data, headers)) as reply:
                    return reply.status, reply.read()
            except urllib.error.HTTPError as error:
                with error:
                    return error.code, error.read()

        self.assertEqual(status(f"/api/jobs?{query}", body)[0], 403)
        self.assertEqual(status("/", headers={"Host": "evil.example"})[0], 403)

        code, reply = status(f"/api/jobs?{query}", body, {"X-Token": server.token})
        self.assertEqual(code, 202)
        job_id = json.loads(reply)["id"]
        for _ in range(300):
            job = json.loads(status(f"/api/jobs/{job_id}")[1])
            if job["state"] != "running":
                break
            time.sleep(0.2)
        self.assertEqual(job["state"], "done", job["error"])
        self.assertEqual(status(f"/files/{job_id}/{job['files'][0]}")[0], 200)
        code, archive = status(f"/files/{job_id}/reels.zip")
        self.assertEqual(code, 200)
        self.assertEqual(sorted(zipfile.ZipFile(io.BytesIO(archive)).namelist()),
                         ["Web_batch_1/Web_movie_part_1.mp4", "Web_batch_2/Web_movie_part_2.mp4"])
        self.assertEqual(status(f"/files/{job_id}/..%2F..%2Fmain.py")[0], 404)


if __name__ == "__main__":
    unittest.main()
