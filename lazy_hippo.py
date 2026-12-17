"""Utility for manipulating video files without re-encoding"""

import contextlib
import json
import logging
import shutil
import tempfile
from collections.abc import Sequence
from pathlib import Path
from shlex import quote
from subprocess import CalledProcessError, CompletedProcess, run
from typing import TypedDict

import click
from click.core import ParameterSource


class StreamInfo(TypedDict, total=False):
    codec_type: str
    codec_name: str
    height: int
    width: int
    avg_frame_rate: str
    r_frame_rate: str
    nb_frames: str


class FormatInfo(TypedDict, total=False):
    filename: str
    duration: str
    size: str
    bit_rate: str


class ProbeMetadata(TypedDict):
    format: FormatInfo
    streams: list[StreamInfo]


log = logging.getLogger(__name__)
log_handler = logging.StreamHandler()
log_handler.setFormatter(logging.Formatter('%(levelname)s:%(funcName)s:%(message)s'))
log.addHandler(log_handler)
log.setLevel(logging.CRITICAL)
log.propagate = False  # Keeps our messages out of the root logger.


class TimeStamp(click.ParamType):
    name = 'timestamp'
    MAX_COMPONENTS = 3  # HH:MM:SS

    def convert(self, value, param, ctx):
        """Convert various timestamp formats to seconds.

        Accepts:
        - Integer (seconds, or -1 for auto-detect)
        - String in format 'SS', 'MM:SS', or 'HH:MM:SS'
        """
        if isinstance(value, int):
            if value < -1:
                self.fail(
                    f'{value} must be non-negative or -1 for auto-detect', param, ctx
                )
            return value

        if not isinstance(value, str):
            self.fail(f'{value!r} must be a string or integer', param, ctx)

        value = value.strip()
        if value == '':
            self.fail(f'{value!r} is not a valid timestamp string', param, ctx)

        components = value.split(':')

        if len(components) > self.MAX_COMPONENTS:
            self.fail(
                f'{value!r} has too many components (max {self.MAX_COMPONENTS})',
                param,
                ctx,
            )

        try:
            # Validate and convert each component
            int_components = []
            for component in components:
                val = int(component)
                if val < 0:
                    self.fail(
                        f'timestamp component cannot be negative: {component!r}',
                        param,
                        ctx,
                    )
                int_components.append(val)

            # Convert to seconds (reverse the list: SS, MM:SS, HH:MM:SS)
            total_seconds = sum(
                val * (60**idx) for idx, val in enumerate(reversed(int_components))
            )
            return total_seconds

        except ValueError:
            self.fail(f'{value!r} is not a valid timestamp string', param, ctx)


TIME_STAMP = TimeStamp()


def locate_binary(command: str) -> str:
    """Attempt to locate a binary using the system PATH.

    :param command: The unix command to find by name
    :type command: str
    :returns: Full path to binary (if found)
    :rtype: str
    :raises: click.UsageError
    """
    path = shutil.which(command)
    if not path:
        raise click.UsageError(f'Unable to locate {command}. Is it installed?')
    log.info(path)
    return path


def probe_metadata(video_file: Path, short: bool = True) -> ProbeMetadata:
    """Use `ffprobe` to extract video metadata

    :param video_file: Path to video file
    :type video_file: pathlib.Path
    :param short: Only return `format` info (Default: True)
    :type short: bool
    :returns: Output of `ffprobe`
    :rtype: dict
    :raises: subprocess.CalledProcessError
    """
    ffprobe = locate_binary('ffprobe')
    if short:
        cmd = [
            ffprobe,
            '-v',
            'quiet',
            '-print_format',
            'json',
            '-show_format',
            str(video_file),
        ]
    else:
        cmd = [
            ffprobe,
            '-v',
            'quiet',
            '-print_format',
            'json',
            '-show_format',
            '-show_streams',
            str(video_file),
        ]
    video_metadata = run_cmd(cmd)
    return json.loads(video_metadata.stdout)


def run_cmd(cmd: Sequence[str] | str) -> CompletedProcess:
    """Run a command without a shell and capture its output.

    :param cmd: ffmpeg or ffprobe command to run
    :type cmd: list[str] | str
    :returns: CompletedProcess Object from `subprocess.run()`
    :rtype: CompletedProcess
    :raises: subprocess.CalledProcessError
    """
    log.info(cmd)
    process = run(cmd, shell=False, capture_output=True, text=True)
    log.debug(process)
    process.check_returncode()
    return process


def format_command_error(exc: CalledProcessError) -> str:
    """Format a CalledProcessError into a concise, informative message.

    Prefer returning cleaned `stderr` when available; fall back to exit
    code text otherwise.
    """
    stderr = getattr(exc, 'stderr', None)
    if stderr:
        # Prefer to show stderr lines up to a reasonable length.
        text = stderr.strip()
        if text:
            # show only first useful line but keep whole stderr when in debug
            if log.level <= logging.DEBUG:
                return text
            first_line = text.splitlines()[0]
            return first_line
    return f'Command failed with exit code {exc.returncode}'


def format_hms(seconds: float) -> str:
    total_seconds = max(0, round(seconds))
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60
    if hours:
        return f'{hours}:{minutes:02d}:{secs:02d}'
    return f'{minutes}:{secs:02d}'


def draw_timestamp_on_image(image_path: Path, timestamp: str) -> None:
    from PIL import Image, ImageDraw, ImageFont

    with Image.open(image_path) as image:
        image = image.convert('RGB')
        draw = ImageDraw.Draw(image)
        font_size = max(24, image.height // 20)
        try:
            font = ImageFont.truetype('DejaVuSans-Bold.ttf', font_size)
        except OSError:
            try:
                font = ImageFont.truetype('Arial.ttf', font_size)
            except OSError:
                font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), timestamp, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        x = (image.width - text_width) // 2
        padding = max(8, font_size // 4)
        bottom_offset = 10
        y = image.height - text_height - padding - bottom_offset
        draw.rectangle(
            [
                x - padding,
                y - padding,
                x + text_width + padding,
                y + text_height + padding,
            ],
            fill=(0, 0, 0),
        )
        draw.text((x, y), timestamp, fill='white', font=font)
        image.save(image_path, quality=95)


def get_frame_rate(stream: StreamInfo) -> float:
    rate = stream.get('avg_frame_rate') or stream.get('r_frame_rate') or '0/1'
    if isinstance(rate, str) and '/' in rate:
        try:
            num, denom = rate.split('/')
            return float(num) / float(denom) if float(denom) != 0 else 0.0
        except (ValueError, ZeroDivisionError):
            return 0.0
    try:
        return float(rate)
    except (ValueError, TypeError):
        return 0.0


@click.group(name='lazy-hippo')
@click.version_option()
@click.option('--debug', '-d', is_flag=True, help='Enable Debug Mode')
@click.option('--verbose', '-v', count=True, help='Increase debug verbosity')
@click.pass_context
def cli(ctx: click.Context, debug: bool, verbose: int):
    """Easily work with video files"""
    ctx.ensure_object(dict)
    ctx.obj['debug'] = debug
    if debug:
        log.setLevel(logging.INFO)
    if verbose > 0:
        log.setLevel(logging.DEBUG)


@cli.command('split', short_help='Split a video file')
@click.option(
    '--chunk',
    '-C',
    nargs=2,
    multiple=True,
    type=TimeStamp(),
    help='Start/Stop timestamps of video to extract',
)
@click.option('--every', '-E', type=int, default=0, help='Length of each chunk')
@click.argument('file', type=click.Path(exists=True, dir_okay=False, path_type=Path))
def cli_split(file: Path, every: int, chunk: tuple[tuple[int, int], ...]):
    """Chop a video into smaller videos based on timestamps or every N seconds"""
    ffmpeg = locate_binary('ffmpeg')
    if every > 0 and len(chunk) > 0:
        raise click.UsageError('Multiple operations are not supported')

    input_file = str(file)
    if len(chunk) > 0:
        for idx, time_range in enumerate(chunk):
            start_time, end_time = time_range
            if end_time < start_time:
                raise click.UsageError(
                    f'Chunk {idx} end time {end_time} is before start time {start_time}'
                )
            click.echo(f'Processing chunk {idx} from {start_time} to {end_time}...')
            new_file = str(file.with_name(f'{file.stem}-{idx}{file.suffix}'))
            cmd = [
                ffmpeg,
                '-y',
                '-ss',
                str(start_time),
                '-to',
                str(end_time),
                '-i',
                input_file,
                '-c',
                'copy',
                new_file,
            ]
            try:
                run_cmd(cmd)
            except CalledProcessError as exc:
                raise click.ClickException(
                    f'ffmpeg returned non-zero status: {format_command_error(exc)}'
                ) from exc
    elif every > 0:
        click.secho(f'Splitting video every {every} seconds...')
        new_file = str(file.with_name(f'{file.stem}-%03d{file.suffix}'))
        cmd = [
            ffmpeg,
            '-i',
            input_file,
            '-c',
            'copy',
            '-map',
            '0',
            '-f',
            'segment',
            '-segment_time',
            str(every),
            '-reset_timestamps',
            '1',
            '-segment_format_options',
            'movflags=+faststart',
            new_file,
        ]
        try:
            run_cmd(cmd)
        except CalledProcessError as exc:
            raise click.ClickException(
                f'ffmpeg returned non-zero status: {format_command_error(exc)}'
            ) from exc
        else:
            click.secho(f'Split of file {input_file} completed...', fg='green')


@cli.command('join', short_help='Join video files')
@click.option(
    'output',
    '-o',
    type=click.Path(exists=False, dir_okay=False, path_type=Path),
    required=True,
    help='Path to output file',
)
@click.argument(
    'file', nargs=-1, type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
def cli_join(output: Path, file: tuple[Path, ...]):
    """Join multiple files into a single file without re-encoding"""
    ffmpeg = locate_binary('ffmpeg')
    if len(file) == 0:
        raise click.UsageError('At least one input file is required')
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as tf:
        for f in file:
            tf.write(f'file {quote(str(f))}\n')
    new_file = str(output)
    cmd = [ffmpeg, '-y', '-f', 'concat', '-i', tf.name, '-c', 'copy', new_file]
    try:
        run_cmd(cmd)
    except CalledProcessError as exc:
        raise click.ClickException(
            f'ffmpeg returned non-zero status: {format_command_error(exc)}'
        ) from exc
    else:
        click.secho(f'Joined {len(file)} files into {output}', fg='green')
    finally:
        # Use Path.unlink with missing_ok to avoid race conditions
        Path(tf.name).unlink(missing_ok=True)


@cli.command('info', short_help='Get Video Metadata')
@click.option(
    '--format',
    '-f',
    type=click.Choice(['txt', 'json']),
    default='txt',
    help='Format of output',
)
@click.argument(
    'file', nargs=1, type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
def cli_info(file: Path, format: str):
    """Get video stream and format metadata from a file using 'ffprobe'"""
    try:
        video_info = probe_metadata(file, short=False)
    except CalledProcessError as exc:
        exc.add_note('ffprobe failed when obtaining video metadata')
        raise click.ClickException(
            f'ffprobe returned non-zero status: {format_command_error(exc)}'
        ) from exc
    if format == 'json':
        click.echo(json.dumps(video_info, indent=2))
        return

    def format_field(key: str, val: str | None) -> str:
        if val is None:
            return 'N/A'
        match key:
            case 'size':
                return f'{round(int(val) / (1024 * 1024))}MB'
            case 'duration':
                return f'{round(float(val))}s'
            case 'bit_rate':
                return f'{round(int(val) / 1000)}kb/s'
            case _:
                return str(val)

    format_entries = ['filename', 'duration', 'size', 'bit_rate']
    fmt = video_info.get('format', {})
    for k in format_entries:
        click.echo(f'{k}: {format_field(k, fmt.get(k))}')

    video_streams = [
        s for s in video_info.get('streams', []) if s.get('codec_type') == 'video'
    ]
    if not video_streams:
        click.echo('No video stream found')
        return
    vs = video_streams[0]
    stream_entries: tuple[tuple[str, str | int | None], ...] = (
        ('codec_name', vs.get('codec_name')),
        ('height', vs.get('height')),
        ('width', vs.get('width')),
    )
    for key, value in stream_entries:
        if value is not None:
            click.echo(f'{key}: {value}')


@cli.command('repack', short_help='Change Media Container')
@click.option(
    '--format',
    '-f',
    type=click.Choice(['mkv', 'mp4', 'm4a']),
    default='mp4',
    help='Format of output',
)
@click.argument(
    'file', nargs=1, type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
def cli_repack(file: Path, format: str):
    """Repackage video or audio without re-encoding."""
    ffmpeg = locate_binary('ffmpeg')
    input_file = str(file)
    new_file = str(file.with_suffix('.' + format))
    if format == 'm4a':
        try:
            media_info = probe_metadata(file, short=False)
        except CalledProcessError as exc:
            exc.add_note('ffprobe failed while checking streams for M4A repacking')
            raise click.ClickException(
                f'ffprobe returned non-zero status: {format_command_error(exc)}'
            ) from exc
        streams = media_info.get('streams', [])
        if any(stream.get('codec_type') == 'video' for stream in streams):
            raise click.UsageError(
                'M4A output is audio-only; video-containing inputs cannot be repacked to M4A'
            )
        if not any(stream.get('codec_type') == 'audio' for stream in streams):
            raise click.ClickException(f'No audio stream found in {file}')
        cmd = [ffmpeg, '-i', input_file, '-map', '0:a', '-vn', '-c:a', 'copy', new_file]
    else:
        cmd = [ffmpeg, '-i', input_file, '-c:v', 'copy', '-c:a', 'copy', new_file]
    try:
        run_cmd(cmd)
    except CalledProcessError as exc:
        # Ensure partial output is removed if ffmpeg failed
        with contextlib.suppress(Exception):
            Path(new_file).unlink(missing_ok=True)
        exc.add_note('ffmpeg failed during repackaging')
        raise click.ClickException(
            f'ffmpeg returned non-zero status: {format_command_error(exc)}'
        ) from exc
    click.secho(f'Repackaged: {file} to: {new_file}', fg='green')


@cli.command('gif-preview', short_help='Create a GIF')
@click.option('--start', default=0, type=TimeStamp(), help='Starting timestamp')
@click.option('--stop', default=-1, type=TimeStamp(), help='Ending timestamp')
@click.option('--step', default=60, help='Seconds between extraction')
@click.option('--length', default=3, help='Seconds to extract')
@click.option('--fps', default=5, help='Frames Per Second')
@click.option('--scale', default=320, help='Height of GIF in pixels')
@click.argument('file', type=click.Path(exists=True, dir_okay=False, path_type=Path))
def cli_gif_preview(
    file: Path, start: int, stop: int, step: int, length: int, fps: int, scale: int
):
    """Generate a GIF from a video"""
    ctx = click.get_current_context()
    debug_mode = (ctx.obj or {}).get('debug', False)
    ffmpeg = locate_binary('ffmpeg')
    input_file = file
    output_file = file.with_suffix('.gif')

    if start < 0:
        raise click.UsageError('--start must be non-negative')
    if stop != -1 and stop < 0:
        raise click.UsageError('--stop must be non-negative or -1')
    if step <= 0:
        raise click.UsageError('--step must be greater than zero')
    if length <= 0:
        raise click.UsageError('--length must be greater than zero')
    if fps <= 0:
        raise click.UsageError('--fps must be greater than zero')
    if scale <= 0:
        raise click.UsageError('--scale must be greater than zero')

    video_filter = f'fps={fps},scale={scale}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse'
    if stop == -1:
        try:
            video_info = probe_metadata(file)
        except CalledProcessError as err:
            raise click.BadArgumentUsage(
                'Unable to determine duration of video file. Please specify --stop manually'
            ) from err
        stop = round(float(video_info['format']['duration']))
    if start >= stop:
        raise click.BadOptionUsage('start', '--start must be before --stop')
    gif_count = (stop - start + step - 1) // step
    if output_file.exists():
        if click.confirm(f'{output_file} exists. Overwrite?'):
            output_file.unlink(missing_ok=True)
        else:
            raise click.Abort()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        log.info(f'Generating gif previews in: {tmp_dir}')
        with (
            open(tmp_dir / 'files.txt', 'w') as tmp_file,
            click.progressbar(
                length=gif_count, label='Generating gifs', hidden=debug_mode
            ) as bar,
        ):
            while start < stop:
                gif_file = tmp_dir / f'{start}.gif'
                tmp_file.write(f'file {quote(str(gif_file))}\n')
                cmd = [
                    ffmpeg,
                    '-i',
                    str(input_file),
                    '-ss',
                    str(start),
                    '-t',
                    str(length),
                    '-vf',
                    video_filter,
                    '-loop',
                    '1',
                    str(gif_file),
                ]
                try:
                    run_cmd(cmd)
                except CalledProcessError as exc:
                    exc.add_note('ffmpeg failed while generating GIF segments')
                    raise click.ClickException(
                        f'ffmpeg returned non-zero status building gifs: {format_command_error(exc)}'
                    ) from exc
                log.info(f'Wrote: {gif_file}')
                start += step
                bar.update(1)
        log.info('Combining gif previews into single file')
        cmd = [
            ffmpeg,
            '-f',
            'concat',
            '-safe',
            '0',
            '-i',
            tmp_file.name,
            '-ignore_loop',
            '1',
            str(output_file),
        ]
        try:
            run_cmd(cmd)
        except CalledProcessError as exc:
            exc.add_note('ffmpeg failed while concatenating GIF previews')
            raise click.ClickException(
                f'ffmpeg returned non-zero status combining gifs: {format_command_error(exc)}'
            ) from exc
        click.secho(f'Created preview GIF: {output_file}', fg='green')


@cli.command('extract', short_help='Extract frames or audio')
@click.option(
    '--mode',
    type=click.Choice(['frames', 'audio']),
    default='frames',
    help='Extract frames (default) or audio',
)
@click.option('--step', '-s', default=60, help='Seconds between frames')
@click.option(
    '--every-frame',
    default=False,
    is_flag=True,
    help='Extract every frame (ignores --step)',
)
@click.option(
    '--timestamp/--no-timestamp',
    is_flag=True,
    default=True,
    help='Include timestamp on frame',
)
@click.option(
    '--output',
    '-o',
    default=Path('extracted_frames'),
    type=click.Path(file_okay=False, exists=False, path_type=Path),
    help='Frame output directory',
)
@click.option(
    '--audio-output',
    type=click.Path(file_okay=True, dir_okay=False, exists=False, path_type=Path),
    help='Audio output file (default: <input-stem>_audio.mka next to the input)',
)
@click.argument('file', type=click.Path(exists=True, dir_okay=False, path_type=Path))
def cli_extract(
    file: Path,
    mode: str,
    output: Path,
    audio_output: Path | None,
    timestamp: bool,
    every_frame: bool,
    step: int,
):
    """Extract frames or audio from a video file."""
    ctx = click.get_current_context()
    debug_mode = (ctx.obj or {}).get('debug', False)
    if mode == 'audio':
        frame_options = ('step', 'every_frame', 'timestamp', 'output')
        supplied_options = [
            option
            for option in frame_options
            if ctx.get_parameter_source(option) != ParameterSource.DEFAULT
        ]
        if supplied_options:
            options = ', '.join(
                f'--{option.replace("_", "-")}' for option in supplied_options
            )
            raise click.UsageError(f'{options} can only be used when --mode is frames')
    elif audio_output is not None:
        raise click.UsageError('--audio-output can only be used when --mode is audio')

    ffmpeg = locate_binary('ffmpeg')
    try:
        video_info = probe_metadata(file, short=False)
    except CalledProcessError as err:
        raise click.ClickException(
            f'Unable to determine input streams: {format_command_error(err)}'
        ) from err

    streams = video_info.get('streams', [])
    if mode == 'audio':
        audio_stream = next(
            (stream for stream in streams if stream.get('codec_type') == 'audio'), None
        )
        if audio_stream is None:
            raise click.ClickException(f'No audio stream found in {file}')
        audio_output = audio_output or file.with_name(f'{file.stem}_audio.mka')
        audio_output.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            ffmpeg,
            '-i',
            str(file),
            '-map',
            '0:a:0',
            '-vn',
            '-c:a',
            'copy',
            str(audio_output),
        ]
        try:
            run_cmd(cmd)
        except CalledProcessError as exc:
            exc.add_note('ffmpeg failed while extracting audio')
            raise click.ClickException(
                f'ffmpeg returned non-zero status while extracting audio: {format_command_error(exc)}'
            ) from exc
        click.secho(f'Wrote audio to: {audio_output}', fg='green')
        return

    video_stream = next(
        (stream for stream in streams if stream.get('codec_type') == 'video'), None
    )
    if video_stream is None:
        raise click.ClickException(f'No video stream found in {file}')

    other_opts = ['-q:v', '2']
    if every_frame:
        total_frames = int(video_stream.get('nb_frames', 0))
        click.echo(f'Extracting every frame will create a {total_frames} files.')
        if not click.confirm('Do you wish to continue?', default=False):
            raise click.Abort()
        video_filter = ''
    else:
        if step <= 0:
            raise click.UsageError('--step must be greater than zero')
        video_length = round(float(video_info['format']['duration']))
        total_frames = video_length // step
        video_filter = f'fps=1/{step}'

    cmd = [ffmpeg, '-i', str(file)]
    if video_filter:
        cmd.extend(['-vf', video_filter])
    cmd.extend(other_opts)
    cmd.append(f'{output}/img%03d.jpg')
    log.info('Creating output directory')
    output.mkdir(parents=True, exist_ok=True)
    log.info('Extracting frames')
    with click.progressbar(
        label=f'Extracting {total_frames} frames',
        length=total_frames,
        hidden=debug_mode,
    ) as bar:
        try:
            run_cmd(cmd)
        except CalledProcessError as exc:
            exc.add_note('ffmpeg failed while extracting frames')
            raise click.ClickException(
                f'ffmpeg returned non-zero status: {format_command_error(exc)}'
            ) from exc
        bar.update(n_steps=total_frames)

    if timestamp:
        frame_files = sorted(output.glob('img*.jpg'))
        frame_rate = get_frame_rate(video_stream) if every_frame else 0.0
        for idx, frame_file in enumerate(frame_files):
            if every_frame:
                timestamp_text = format_hms(idx / frame_rate if frame_rate > 0 else idx)
            else:
                timestamp_text = format_hms(idx * step)
            draw_timestamp_on_image(frame_file, timestamp_text)

    click.secho(f'Wrote screencaps to: {output}/', fg='green')
