const video          = document.getElementById("player");
const captionReader  = document.getElementById("caption-reader");
const liveSubtitle   = document.getElementById("live-subtitle");

// player instance made global so nav/loop functions can read the active caption track
let player = null;

// ── NEW: tracks whether SR announcements are enabled ──
let srAnnouncementsEnabled = true;
function htmlToText(html) {
    const div = document.createElement("div");
    div.innerHTML = html;
    return div.textContent || "";
}
function toggleSRAnnouncements(enabled) {
    srAnnouncementsEnabled = enabled;
    // If turned off, clear any current announcement immediately
    if (!enabled) {
        captionReader.textContent = "";
    }
}
// ── END NEW ──

// ── NEW: subtitle-line navigation + loop state ──
// Instead of trusting Plyr's currentTrack index (unreliable, can lag or
// report -1), we track the actual active track/cue straight from the
// cuechange events that already fire for every track. This is what
// drives liveSubtitle, so it's always accurate to what's on screen.
let lastActiveTrack = null;
let lastActiveCue   = null;

let loopEnabled = false;
let loopSegment = null; // { startTime, endTime } of the block being looped

function noteActiveCue(track, cue) {
    lastActiveTrack = track;
    lastActiveCue = cue;
}

function getSortedCues(track) {
    if (!track || !track.cues) return [];
    return Array.from(track.cues).sort((a, b) => a.startTime - b.startTime);
}

// Best-effort resolution of "the track currently showing captions",
// used as a fallback when no cuechange has fired yet (e.g. right at start).
function resolveActiveTrack() {
    if (lastActiveTrack) return lastActiveTrack;

    for (let i = 0; i < video.textTracks.length; i++) {
        const t = video.textTracks[i];
        if (t.mode === "showing" && t.cues && t.cues.length > 0) return t;
    }

    return video.textTracks.length > 0 ? video.textTracks[0] : null;
}

function jumpToPreviousLine() {
    const track = resolveActiveTrack();
    const cues = getSortedCues(track);

    if (cues.length === 0) {
        alert("No subtitle track is active yet. Make sure captions are showing, then try again.");
        return;
    }

    const t = video.currentTime;
    let target = null;

    // small buffer so pressing "previous" while mid-line goes to the start
    // of that same line's predecessor, not back to the current line's own start
    for (let i = cues.length - 1; i >= 0; i--) {
        if (cues[i].startTime < t - 0.35) {
            target = cues[i];
            break;
        }
    }

    video.currentTime = target ? target.startTime : cues[0].startTime;
}

function jumpToNextLine() {
    const track = resolveActiveTrack();
    const cues = getSortedCues(track);

    if (cues.length === 0) {
        alert("No subtitle track is active yet. Make sure captions are showing, then try again.");
        return;
    }

    const t = video.currentTime;
    const target = cues.find(c => c.startTime > t + 0.05);

    video.currentTime = target ? target.startTime : cues[cues.length - 1].startTime;
}

function toggleLoopLine(enabled) {
    loopEnabled = enabled;

    if (!enabled) {
        loopSegment = null;
        return;
    }

    const track = resolveActiveTrack();
    const cues = getSortedCues(track);

    if (cues.length === 0) {
        alert("No subtitle line is currently showing. Play until a line appears, then enable loop.");
        loopEnabled = false;
        const toggle = document.getElementById("loopLineToggle");
        if (toggle) toggle.checked = false;
        return;
    }

    // Find the index of the cue currently on screen. Prefer the exact
    // cue object from the last cuechange event; fall back to matching by time.
    let currentIndex = -1;

    if (lastActiveTrack === track && lastActiveCue) {
        currentIndex = cues.indexOf(lastActiveCue);
    }

    if (currentIndex === -1) {
        const t = video.currentTime;
        currentIndex = cues.findIndex(c => c.startTime <= t && c.endTime >= t);
    }

    if (currentIndex === -1) {
        alert("No subtitle line is currently showing. Play until a line appears, then enable loop.");
        loopEnabled = false;
        const toggle = document.getElementById("loopLineToggle");
        if (toggle) toggle.checked = false;
        return;
    }

    const countInput = document.getElementById("loopCountInput");
    let requested = parseInt(countInput ? countInput.value : "1", 10);
    if (!Number.isFinite(requested) || requested < 1) requested = 1;

    // cap so we never reach before the first available line
    const n = Math.min(requested, currentIndex + 1);
    const startIndex = currentIndex - (n - 1);

    loopSegment = {
        startTime: cues[startIndex].startTime,
        endTime: cues[currentIndex].endTime
    };
}
// ── END NEW ──


// INIT PLAYER
if (video) {

    player = new Plyr('#player', {
        controls: [
            'play-large', 'restart', 'rewind', 'play', 'fast-forward',
            'progress', 'current-time', 'duration', 'mute', 'volume',
            'captions', 'settings', 'pip', 'fullscreen'
        ],
        settings: ['captions', 'speed'],
        speed: {
            selected: 1,
            options: [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]
        },
        captions: { active: true, update: true },
        keyboard: { focused: true, global: true }
    });

    setupAccessibility();

    // ── NEW: loop-segment enforcement ──
    video.addEventListener("timeupdate", () => {
        if (loopEnabled && loopSegment) {
            if (video.currentTime >= loopSegment.endTime - 0.05) {
                video.currentTime = loopSegment.startTime;
            }
        }
    });
    // ── END NEW ──
}


// ACCESSIBILITY FUNCTION
function setupAccessibility() {

    for (let i = 0; i < video.textTracks.length; i++) {

        const track = video.textTracks[i];
        track.mode = "showing";

        track.addEventListener("cuechange", () => {

            const cue = track.activeCues[0];

            if (cue) {
                // Always update the visible subtitle
                liveSubtitle.innerHTML = cue.text;

                // Track this as the actual active line for nav/loop ── NEW
                noteActiveCue(track, cue);

                // Only announce to screen reader when enabled ── MODIFIED
                if (srAnnouncementsEnabled) {
                    captionReader.textContent = htmlToText(cue.text);
                }
            }
        });
    }
}


// EXTERNAL SUBTITLE UPLOAD
async function uploadSubtitle() {

    const fileInput = document.getElementById("subtitleInput");
    const file = fileInput.files[0];

    if (!file) {
        alert("Select subtitle file");
        return;
    }

    const formData = new FormData();
    formData.append("subtitle", file);

    const response = await fetch("/upload_subtitle", {
        method: "POST",
        body: formData
    });

    const data = await response.json();

    const track      = document.createElement("track");
    track.kind       = "subtitles";
    track.label      = data.lang;
    track.srclang    = data.lang;
    track.src        = "/static/subtitles/" + data.file;
    track.default    = true;

    video.appendChild(track);

    track.addEventListener("load", () => {

        const textTrack = video.textTracks[video.textTracks.length - 1];
        textTrack.mode  = "showing";

        textTrack.addEventListener("cuechange", () => {

            const cue = textTrack.activeCues[0];

            if (cue) {
                // Always update the visible subtitle
                liveSubtitle.innerHTML = cue.text;

                // Track this as the actual active line for nav/loop ── NEW
                noteActiveCue(textTrack, cue);

                // Only announce to screen reader when enabled ── MODIFIED
                if (srAnnouncementsEnabled) {
                    captionReader.textContent = cue.text;
                }
            }
        });
    });

    alert("Subtitle Added");
}
