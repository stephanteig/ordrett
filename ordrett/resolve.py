"""Everything that talks to DaVinci Resolve.

Resolve renders timeline audio only through the Deliver queue, and doing so changes
the open project: the render settings, the page, and the timeline's in/out marks.
`_preserved` puts all of that back, whatever happens in between.
"""

import html
import os
import re
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .config import TMP, OrdrettError, Progress
from .timecode import shift, true_fps

API = "/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules"


def connect() -> Any:
    sys.path.insert(0, os.environ.get("RESOLVE_SCRIPT_API_MODULES", API))
    try:
        import DaVinciResolveScript
    except ImportError as e:
        raise OrdrettError("DaVinci Resolve's scripting module was not found. Is Resolve installed?") from e
    resolve = DaVinciResolveScript.scriptapp("Resolve")
    if not resolve:
        raise OrdrettError(
            "Could not reach DaVinci Resolve. Open it, and set Preferences > System > General > "
            "External scripting using to Local."
        )
    return resolve


def current(resolve: Any) -> tuple[Any, Any]:
    project = resolve.GetProjectManager().GetCurrentProject()
    timeline = project and project.GetCurrentTimeline()
    if not timeline:
        raise OrdrettError("No timeline is open in DaVinci Resolve.")
    return project, timeline


def _marked(timeline: Any, length: int) -> tuple[int, int] | None:
    """The in and out marks, in frames from the start of the timeline.

    Resolve's out is the last frame included, ours is the one after it. A missing mark means the start
    or the end.
    """
    marks = timeline.GetMarkInOut() or {}
    mark = marks.get("audio") or marks.get("video")
    if not mark:
        return None
    first, end = mark.get("in", 0), mark.get("out", length - 1) + 1
    return (first, end) if 0 <= first < end <= length else None


def describe(project: Any, timeline: Any) -> dict[str, Any]:
    fps = float(str(timeline.GetSetting("timelineFrameRate")).split()[0])
    start, end = timeline.GetStartFrame(), timeline.GetEndFrame()
    start_tc = timeline.GetStartTimecode()
    marked = _marked(timeline, end - start)
    tracks = [
        {
            "index": i,
            "name": timeline.GetTrackName("audio", i),
            "enabled": bool(timeline.GetIsTrackEnabled("audio", i)),
            "clips": len(timeline.GetItemListInTrack("audio", i) or []),
        }
        for i in range(1, timeline.GetTrackCount("audio") + 1)
    ]
    return {
        "project": project.GetName(),
        "timeline": timeline.GetName(),
        "fps": fps,
        "start_frame": start,
        "end_frame": end,  # exclusive
        "start_timecode": start_tc,
        "end_timecode": shift(start_tc, end - start, fps),
        "duration": (end - start) / true_fps(fps),
        "in_timecode": shift(start_tc, marked[0], fps) if marked else None,
        "out_timecode": shift(start_tc, marked[1], fps) if marked else None,  # exclusive, as end_timecode
        "tracks": tracks,
    }


def clips(timeline: Any) -> list[list[dict[str, Any]]]:
    """The clips on each audio track, in frames from the start of the timeline."""
    first = timeline.GetStartFrame()
    return [
        [
            {"start": int(c.GetStart()) - first, "length": int(c.GetDuration()), "name": c.GetName()}
            for c in timeline.GetItemListInTrack("audio", i) or []
        ]
        for i in range(1, timeline.GetTrackCount("audio") + 1)
    ]


def _restore_marks(timeline: Any, marks: dict[str, Any]) -> None:
    timeline.ClearMarkInOut("all")
    last = timeline.GetEndFrame() - timeline.GetStartFrame() - 1  # marks count from the start
    for kind in ("video", "audio"):
        mark = marks.get(kind) or {}
        if mark:
            timeline.SetMarkInOut(mark.get("in", 0), mark.get("out", last), kind)


def _target_dir(resolve: Any, preset: str) -> str | None:
    """The output folder in a saved preset: empty when none is chosen, None when it cannot be read.

    A render job shows it too, but adding one without a folder opens a dialog, and Resolve then stops
    answering until someone closes it.
    """
    TMP.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        file = Path(tmp) / "export" / f"{preset}.xml"  # Resolve makes the folder and puts the file in it
        if not resolve.ExportRenderPreset(preset, str(file.parent)) or not file.exists():
            return None
        text = file.read_text(encoding="utf-8", errors="replace")
    found = re.search(r"<RecordTargetDir>(.*?)</RecordTargetDir>|<RecordTargetDir\s*/>", text, re.DOTALL)
    return html.unescape(found[1] or "") if found else None


@contextmanager
def _preserved(resolve: Any, project: Any, timeline: Any) -> Iterator[None]:
    page, mode = resolve.GetCurrentPage(), project.GetCurrentRenderMode()
    marks = timeline.GetMarkInOut() or {}
    preset = f"_ordrett_restore_{os.getpid()}"
    if not project.SaveAsNewRenderPreset(preset):
        raise OrdrettError("Could not back up your render settings in Resolve, so nothing was exported.")
    problems = []
    target = None

    def attempt(label: str, action: Callable[[], Any]) -> None:
        try:
            if action() is False:
                problems.append(label)
        except Exception:
            problems.append(label)

    try:
        target = _target_dir(resolve, preset)
        if target is None:
            problems.append("output folder")
        yield
    finally:
        attempt("render settings", lambda: project.LoadRenderPreset(preset))
        attempt("temporary preset", lambda: project.DeleteRenderPreset(preset))
        attempt("render mode", lambda: project.SetCurrentRenderMode(mode))
        if target:  # Resolve does not accept an empty folder, so none cannot be put back
            attempt("output folder", lambda: project.SetRenderSettings({"TargetDir": target}))
        # On the Deliver page Resolve loses the out mark, so leave it before the marks are put back.
        away = "edit" if page == "deliver" and any(marks.values()) else page
        if away and resolve.GetCurrentPage() != away:
            attempt("page", lambda: resolve.OpenPage(away))
        attempt("in/out marks", lambda: _restore_marks(timeline, marks))
        if page != away:
            attempt("page", lambda: resolve.OpenPage(page))
        if problems:
            print("Warning: could not restore in Resolve: " + ", ".join(problems), file=sys.stderr)


def export_audio(
    resolve: Any,
    project: Any,
    timeline: Any,
    folder: Path,
    first: int,
    last: int,
    progress: Progress = lambda f: None,
) -> Path:
    """Render frames first..last (inclusive) of the timeline mix to a WAV in folder."""
    if project.IsRenderingInProgress():
        raise OrdrettError("Resolve is already rendering. Try again when it has finished.")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "timeline.wav"
    job = None
    with _preserved(resolve, project, timeline):
        try:
            ok = (
                project.LoadRenderPreset("Audio Only")
                and project.SetCurrentRenderMode(1)
                and project.SetRenderSettings(
                    {
                        "SelectAllFrames": False,
                        "MarkIn": first,
                        "MarkOut": last,
                        "TargetDir": str(folder),
                        "CustomName": out.stem,
                        "ExportVideo": False,
                        "ExportAudio": True,
                        "AudioFormat": "wav",
                        "AudioCodec": "lpcm",
                        "AudioBitDepth": 16,
                        "AudioSampleRate": 48000,
                    }
                )
            )
            job = project.AddRenderJob() if ok else None
            queued: dict[str, Any] = next(
                (j for j in project.GetRenderJobList() or [] if j["JobId"] == job), {}
            )
            if job and queued.get("TimelineName") != timeline.GetName():
                raise OrdrettError(
                    "The open timeline changed in Resolve, so nothing was exported. Load it again."
                )
            if not job or not project.StartRendering([job], False):
                raise OrdrettError("Resolve refused the audio render.")
            while project.IsRenderingInProgress():
                progress((project.GetRenderJobStatus(job).get("CompletionPercentage") or 0) / 100)
                time.sleep(0.3)
            status = project.GetRenderJobStatus(job)
            if status.get("JobStatus") != "Complete" or not out.exists():
                raise OrdrettError(
                    f"Resolve's audio render ended as {status.get('JobStatus')}. "
                    f"{status.get('Error', '')}".strip()
                )
        finally:
            if job:
                if project.GetRenderJobStatus(job).get("JobStatus") == "Rendering":
                    project.StopRendering()
                    while project.IsRenderingInProgress():
                        time.sleep(0.2)
                project.DeleteRenderJob(job)
    return out


def find_timeline(resolve: Any, project_name: str, timeline_name: str) -> tuple[Any, Any]:
    project = resolve.GetProjectManager().GetCurrentProject()
    if not project or project.GetName() != project_name:
        raise OrdrettError(f"Open the project {project_name} in DaVinci Resolve first.")
    for i in range(1, project.GetTimelineCount() + 1):  # names are unique within a project
        timeline = project.GetTimelineByIndex(i)
        if timeline.GetName() == timeline_name:
            return project, timeline
    raise OrdrettError(f"The timeline {timeline_name} is no longer in the project {project_name}.")


def _subtitles(timeline: Any) -> dict[str, Any]:
    return {
        item.GetUniqueId(): item
        for i in range(1, timeline.GetTrackCount("subtitle") + 1)
        for item in timeline.GetItemListInTrack("subtitle", i) or []
    }


def add_subtitle_track(project: Any, timeline: Any, srt: Path, first: int, count: int) -> tuple[int, bool]:
    """Place an SRT on a new subtitle track with its first cue at frame `first`.

    AppendToTimeline ignores track and position for subtitles: it puts them after whatever
    is on the first unlocked subtitle track. MoveItems then takes them where they belong.
    Returns the track number and whether the track is on. On failure everything is undone.
    """
    if project.IsRenderingInProgress():
        raise OrdrettError("Resolve is rendering. Try again when it has finished.")
    pool = project.GetMediaPool()
    previous = project.GetCurrentTimeline()
    switched = not previous or previous.GetUniqueId() != timeline.GetUniqueId()
    if switched and not project.SetCurrentTimeline(timeline):
        raise OrdrettError(f"Could not open the timeline {timeline.GetName()} in Resolve.")
    before, track = set(_subtitles(timeline)), None
    clips: list[Any] = []

    def added() -> list[Any]:
        return [item for key, item in _subtitles(timeline).items() if key not in before]

    try:
        if not timeline.AddTrack("subtitle"):
            raise OrdrettError("Resolve could not add a subtitle track.")
        track = timeline.GetTrackCount("subtitle")
        timeline.SetTrackName("subtitle", track, "Ordrett")
        clips = pool.ImportMedia([str(srt)]) or []
        if not clips:
            raise OrdrettError("Resolve could not import the subtitles.")
        pool.AppendToTimeline([clips[0]])
        items = added()
        if len(items) != count:
            raise OrdrettError(
                f"Resolve placed {len(items)} of {count} subtitles, so they were removed again."
            )
        timeline.MoveItems(items, {"trackIndex": track, "startFrame": first})
        placed = timeline.GetItemListInTrack("subtitle", track) or []
        if len(placed) != count or min(i.GetStart() for i in placed) != first:
            raise OrdrettError("Resolve could not move the subtitles into place, so they were removed again.")
        return track, bool(timeline.GetIsTrackEnabled("subtitle", track))
    except BaseException:
        leftovers = added()
        if leftovers:
            timeline.DeleteClips(leftovers)
        if track:
            timeline.DeleteTrack("subtitle", track)
        if switched and previous:
            project.SetCurrentTimeline(previous)
        raise
    finally:
        if clips:  # the subtitles on the timeline do not depend on the imported file
            pool.DeleteClips(clips)
