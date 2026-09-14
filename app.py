from flask import Flask, render_template, request, jsonify
import os
import subprocess
import json
import pysubs2

app = Flask(__name__)

UPLOAD_FOLDER = "static/uploads"
SUBTITLE_FOLDER = "static/subtitles"
OUTPUT_FOLDER = "static/output"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(SUBTITLE_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024 * 1024


# GET AUDIO STREAMS

def get_audio_streams(video_path):

    command = [

        "ffprobe",
        "-v", "error",
        "-select_streams", "a",
        "-show_entries",
        "stream=index:stream_tags=language",
        "-of", "json",
        video_path

    ]

    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    data = json.loads(result.stdout)

    return data.get("streams", [])


# GET SUBTITLE STREAMS

def get_subtitle_streams(video_path):
    """Return subtitle streams with codec/language/title information."""
    command = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "s",
        "-show_entries",
        "stream=index,codec_name,codec_long_name:stream_tags=language,title",
        "-of", "json",
        video_path
    ]

    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if result.returncode != 0:
        print("ffprobe subtitle error:")
        print(result.stderr)
        return []

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return []

    return data.get("streams", [])


# EXTRACT SUBTITLE

def extract_subtitle(video_path, stream_index, output_file):
    """Extract a text subtitle stream as SRT."""
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-i", video_path,
        "-map", f"0:{stream_index}",
        "-c:s", "srt",
        output_file,
        "-y"
    ]

    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if result.returncode != 0:
        print(f"Subtitle extraction failed for stream {stream_index}:")
        print(result.stderr)
        return False

    if not os.path.exists(output_file) or os.path.getsize(output_file) == 0:
        print(f"Subtitle extraction produced an empty file for stream {stream_index}.")
        return False

    return True


def extract_subtitle_as_vtt(video_path, stream_index, output_file):
    """Extract a WebVTT subtitle stream directly."""
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-i", video_path,
        "-map", f"0:{stream_index}",
        "-c:s", "webvtt",
        output_file,
        "-y"
    ]

    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if result.returncode != 0:
        print(f"WebVTT extraction failed for stream {stream_index}:")
        print(result.stderr)
        return False

    return os.path.exists(output_file) and os.path.getsize(output_file) > 0


# CONVERT TO VTT

def convert_to_vtt(input_file, output_file):
    """Convert a known SRT file to WebVTT."""
    try:
        if not os.path.exists(input_file) or os.path.getsize(input_file) == 0:
            print(f"Cannot convert empty/missing subtitle: {input_file}")
            return False

        subs = pysubs2.load(input_file, format_="srt")
        subs.save(output_file, format_="vtt")

        return os.path.exists(output_file) and os.path.getsize(output_file) > 0

    except Exception as e:
        print(f"Subtitle conversion failed for {input_file}: {e}")
        return False


def convert_uploaded_subtitle_to_vtt(input_file, output_file, ext):
    """Convert an uploaded text subtitle to WebVTT."""
    format_map = {
        ".srt": "srt",
        ".ass": "ass",
        ".ssa": "ssa"
    }

    format_name = format_map.get(ext)
    if not format_name:
        return False

    try:
        if not os.path.exists(input_file) or os.path.getsize(input_file) == 0:
            return False

        subs = pysubs2.load(input_file, format_=format_name)
        subs.save(output_file, format_="vtt")

        return os.path.exists(output_file) and os.path.getsize(output_file) > 0

    except Exception as e:
        print(f"Uploaded subtitle conversion failed: {e}")
        return False


# CREATE VIDEO WITH SELECTED AUDIO

def create_selected_audio_video(

    video_path,

    audio_index,

    output_path

):

    command = [

        "ffmpeg",

        "-i", video_path,

        "-map", "0:v:0",

        "-map", f"0:a:{audio_index}",

        "-c:v", "copy",

        "-c:a", "copy",

        output_path,

        "-y"

    ]

    subprocess.run(command)


@app.route("/", methods=["GET", "POST"])
def index():

    video_file = None

    output_video = None

    subtitle_tracks = []

    audio_tracks = []

    if request.method == "POST":

        video = request.files.get("video")

        selected_audio = request.form.get("audio_track")

        if video:

            # CLEAR OLD FILES

            for folder in [

                UPLOAD_FOLDER,

                SUBTITLE_FOLDER,

                OUTPUT_FOLDER

            ]:

                for file in os.listdir(folder):

                    os.remove(
                        os.path.join(
                            folder,
                            file
                        )
                    )

            # SAVE VIDEO

            video_path = os.path.join(

                UPLOAD_FOLDER,

                video.filename

            )

            video.save(video_path)

            video_file = video.filename

            # GET AUDIO TRACKS

            audio_streams = get_audio_streams(video_path)

            for i, stream in enumerate(
                audio_streams
            ):

                language = stream.get(

                    "tags",

                    {}

                ).get(

                    "language",

                    f"audio{i}"

                )

                audio_tracks.append({

                    "index": i,

                    "lang": language

                })

            # FIRST TIME ONLY:
            # SHOW TRACKS

            if selected_audio is None:

                return render_template(

                    "index.html",

                    video_uploaded=True,

                    video_file=video_file,

                    audio_tracks=audio_tracks

                )

            # CREATE VIDEO USING
            # SELECTED AUDIO

            output_name = "selected_audio.mp4"

            output_path = os.path.join(

                OUTPUT_FOLDER,

                output_name

            )

            create_selected_audio_video(

                video_path,

                selected_audio,

                output_path

            )

            output_video = output_name

            # SUBTITLE EXTRACTION
            #
            # Only text subtitle codecs are converted.
            # PGS/DVD image subtitles are skipped because they are not
            # text subtitles and cannot be parsed by pysubs2.

            subtitle_streams = get_subtitle_streams(video_path)

            supported_codecs = {
                "subrip",
                "ass",
                "ssa",
                "webvtt"
            }

            for i, stream in enumerate(subtitle_streams):

                codec = (
                    stream.get("codec_name", "")
                    .strip()
                    .lower()
                )

                tags = stream.get("tags", {})

                language = tags.get("language") or f"sub{i}"
                title = tags.get("title", "").strip()

                if codec not in supported_codecs:
                    print(
                        f"Skipping subtitle stream {stream.get('index')}: "
                        f"codec={codec or 'unknown'}"
                    )
                    continue

                display_name = language
                if title:
                    display_name = f"{language} - {title}"

                srt_name = f"{language}_{i}.srt"
                vtt_name = f"{language}_{i}.vtt"

                srt_path = os.path.join(SUBTITLE_FOLDER, srt_name)
                vtt_path = os.path.join(SUBTITLE_FOLDER, vtt_name)

                if codec == "webvtt":
                    success = extract_subtitle_as_vtt(
                        video_path,
                        stream["index"],
                        vtt_path
                    )
                else:
                    success = extract_subtitle(
                        video_path,
                        stream["index"],
                        srt_path
                    )

                    if success:
                        success = convert_to_vtt(
                            srt_path,
                            vtt_path
                        )

                if not success:
                    print(
                        f"Skipping subtitle stream {stream.get('index')} "
                        f"because extraction/conversion failed."
                    )
                    continue

                subtitle_tracks.append({
                    "file": vtt_name,
                    "lang": display_name
                })


    return render_template(

        "index.html",

        output_video=output_video,
                    video_file=video_file,

        subtitle_tracks=subtitle_tracks,

        audio_tracks=audio_tracks

    )


@app.route("/upload_subtitle", methods=["POST"])
def upload_subtitle():

    subtitle = request.files.get("subtitle")

    input_path = os.path.join(

        SUBTITLE_FOLDER,

        subtitle.filename

    )

    subtitle.save(input_path)

    base_name = os.path.splitext(

        subtitle.filename

    )[0]

    vtt_name = base_name + ".vtt"

    vtt_path = os.path.join(

        SUBTITLE_FOLDER,

        vtt_name

    )

    ext = os.path.splitext(subtitle.filename)[1].lower()

    if ext == ".vtt":
        try:
            with open(input_path, "r", encoding="utf-8-sig") as f:
                content = f.read()

            if not content.lstrip().startswith("WEBVTT"):
                return jsonify({
                    "error": "The uploaded .vtt file is not valid WebVTT."
                }), 400

            with open(vtt_path, "w", encoding="utf-8") as f:
                f.write(content)

        except UnicodeDecodeError:
            return jsonify({
                "error": "Could not read the VTT file as UTF-8."
            }), 400

    elif ext in {".srt", ".ass", ".ssa"}:
        success = convert_uploaded_subtitle_to_vtt(
            input_path,
            vtt_path,
            ext
        )

        if not success:
            return jsonify({
                "error": "Could not convert the uploaded subtitle."
            }), 400

    else:
        return jsonify({
            "error": "Unsupported subtitle format."
        }), 400


    return jsonify({

        "file": vtt_name,

        "lang": base_name

    })


if __name__ == "__main__":

    app.run(debug=True)
