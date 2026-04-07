import sys
import os
import json
import time
import pygame

# ---------------------------------------------------------------------------
# CONTROLLER BUTTON INDICES
# Run the script once and check the startup printout, then fix these if needed.
# ---------------------------------------------------------------------------
BTN_A     = 1    # face buttons
BTN_B     = 0
BTN_X     = 3
BTN_Y     = 2
BTN_L     = 4    # left shoulder (bumper)
BTN_R     = 5    # right shoulder (bumper)
BTN_ZL    = 6    # left trigger
BTN_ZR    = 7    # right trigger
BTN_MINUS = 8
BTN_PLUS  = 9
BTN_L3    = 10   # left stick click
BTN_R3    = 11   # right stick click

AXIS_LX   = 0    # left stick horizontal: left=-1, right=+1
AXIS_LY   = 1    # left stick vertical:   up=-1,   down=+1
AXIS_ZL   = 4    # left trigger:  released=-1, pressed=+1  (adjust if needed)
AXIS_ZR   = 5    # right trigger: released=-1, pressed=+1  (adjust if needed)
HAT_DPAD  = 0

TRIGGER_THRESHOLD = 0.5   # axis value above this = pressed

STICK_DEADZONE = 0.5

FACE_BUTTONS = {BTN_A, BTN_B, BTN_X, BTN_Y}

# ---------------------------------------------------------------------------
# SAMPLE MAP  (button_index, stick_direction) → wav filename
# stick_direction: "neutral" | "up" | "down" | "left" | "right"
# ---------------------------------------------------------------------------
SAMPLE_MAP = {
    (BTN_A, "neutral"): "kick.wav",
    (BTN_A, "up"):      "kick2.wav",
    (BTN_A, "down"):    "kick3.wav",
    (BTN_A, "left"):    "kick4.wav",
    (BTN_A, "right"):   "openhat.wav",

    (BTN_B, "neutral"): "snare.wav",
    (BTN_B, "up"):      "snare2.wav",
    (BTN_B, "down"):    "rimshot.wav",
    (BTN_B, "left"):    "clap.wav",
    (BTN_B, "right"):   "snap.wav",

    (BTN_X, "neutral"): "closedhat.wav",
    (BTN_X, "up"):      "pedalhat.wav",
    (BTN_X, "down"):    "hatroll.wav",
    (BTN_X, "left"):    "shaker.wav",
    (BTN_X, "right"):   "tambourine.wav",

    (BTN_Y, "neutral"): "crash.wav",
    (BTN_Y, "up"):      "ride.wav",
    (BTN_Y, "down"):    "tomhi.wav",
    (BTN_Y, "left"):    "tommid.wav",
    (BTN_Y, "right"):   "tomlow.wav",
}

SOUNDS_DIR = "./sounds/"
SAVES_DIR  = "./saves/"

# ---------------------------------------------------------------------------
# SEQUENCER
# ---------------------------------------------------------------------------

class Sequencer:
    def __init__(self):
        self.loop_length = 2.0      # seconds (set by tap tempo)
        self.playing     = False
        self.recording   = False
        self._loop_start = 0.0
        self._loop_iter  = 0
        self.layers      = []       # [ [(loop_pos, filename), ...], ... ]
        self._cur_layer  = []       # events being recorded this layer
        self._played     = []       # set() per layer of event indices fired this iter
        self.tap_times   = []
        self.metronome   = False
        self._metro_beat = -1

    # ---- internal timing ----

    def _pos(self):
        return (time.perf_counter() - self._loop_start) % self.loop_length

    def _iter(self):
        return int((time.perf_counter() - self._loop_start) / self.loop_length)

    def _restart_loop(self):
        self._loop_start = time.perf_counter()
        self._loop_iter  = 0
        self._played     = [set() for _ in self.layers]
        self._metro_beat = -1

    # ---- transport ----

    def toggle_play(self):
        if self.playing:
            self.playing   = False
            self.recording = False
            self._cur_layer = []
        else:
            self.playing = True
            self._restart_loop()
        self._print_status()

    def toggle_record(self):
        if not self.recording:
            self.recording  = True
            self._cur_layer = []
            if not self.playing:
                self.playing = True
                self._restart_loop()
        else:
            # commit current layer
            self.recording = False
            if self._cur_layer:
                self.layers.append(self._cur_layer)
                self._played.append(set())
            self._cur_layer = []
        self._print_status()

    def undo(self):
        if self.recording:
            # discard in-progress layer without committing
            self.recording  = False
            self._cur_layer = []
            print("Undo — discarded in-progress layer")
        elif self.layers:
            self.layers.pop()
            self._played = [set() for _ in self.layers]
            print(f"Undo — {len(self.layers)} layer(s) remaining")
        else:
            print("Nothing to undo")

    # ---- tap tempo ----

    def tap(self):
        now = time.perf_counter()
        self.tap_times.append(now)
        if len(self.tap_times) > 5:
            self.tap_times = self.tap_times[-5:]
        if len(self.tap_times) >= 2:
            intervals = [self.tap_times[i+1] - self.tap_times[i]
                         for i in range(len(self.tap_times) - 1)]
            self.loop_length = sum(intervals) / len(intervals)
            bpm = 60.0 / self.loop_length
            print(f"Tap tempo: {bpm:.1f} BPM  (loop = {self.loop_length:.3f}s)")
            if self.playing:
                self._restart_loop()

    # ---- record a pad hit ----

    def record_hit(self, filename):
        if self.recording and self.playing:
            self._cur_layer.append((self._pos(), filename))

    # ---- tick — call every frame ----

    def tick(self, sounds):
        if not self.playing:
            return

        pos      = self._pos()
        cur_iter = self._iter()

        if cur_iter != self._loop_iter:
            self._loop_iter  = cur_iter
            self._played     = [set() for _ in self.layers]
            self._metro_beat = -1

        # playback layers
        for li, layer in enumerate(self.layers):
            for ei, (epos, fname) in enumerate(layer):
                if ei not in self._played[li] and pos >= epos:
                    s = sounds.get(fname)
                    if s:
                        s.play()
                    self._played[li].add(ei)

        # metronome — 4 clicks per loop
        if self.metronome:
            beat = int(pos / self.loop_length * 4)
            if beat != self._metro_beat:
                self._metro_beat = beat
                s = sounds.get("click.wav")
                if s:
                    s.play()

    # ---- save / load ----

    def save(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w") as f:
            json.dump({"loop_length": self.loop_length, "layers": self.layers}, f)
        print(f"Saved → {path}  ({len(self.layers)} layers)")

    def load(self, path):
        try:
            with open(path) as f:
                data = json.load(f)
            self.loop_length = data["loop_length"]
            self.layers      = [list(map(tuple, layer)) for layer in data["layers"]]
            self._played     = [set() for _ in self.layers]
            print(f"Loaded ← {path}  ({len(self.layers)} layers, {self.loop_length:.2f}s)")
        except FileNotFoundError:
            print(f"No save file at {path}")

    def _print_status(self):
        p = "PLAY" if self.playing  else "STOP"
        r = "REC"  if self.recording else "---"
        print(f"[{p}][{r}]  layers={len(self.layers)}  loop={self.loop_length:.2f}s  "
              f"metro={'ON' if self.metronome else 'off'}")


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def get_stick_dir(joy):
    x  = joy.get_axis(AXIS_LX)
    y  = joy.get_axis(AXIS_LY)
    ax, ay = abs(x), abs(y)
    if ax < STICK_DEADZONE and ay < STICK_DEADZONE:
        return "neutral"
    if ax >= ay:
        return "right" if x > 0 else "left"
    else:
        return "up" if y < 0 else "down"   # Y axis inverted on most controllers


def scan_banks():
    """Root sounds/ dir first, then any subdirectories (alphabetical)."""
    banks = [SOUNDS_DIR]
    try:
        for e in sorted(os.scandir(SOUNDS_DIR), key=lambda e: e.name.lower()):
            if e.is_dir():
                banks.append(e.path.replace("\\", "/") + "/")
    except FileNotFoundError:
        pass
    return banks


def load_sounds(directory, sample_map):
    filenames = set(sample_map.values()) | {"click.wav"}
    sounds = {}
    missing = []
    for fname in filenames:
        path = os.path.join(directory, fname)
        try:
            sounds[fname] = pygame.mixer.Sound(path)
        except Exception:
            missing.append(fname)
    if missing:
        print(f"  (missing in {directory}: {', '.join(sorted(missing))})")
    return sounds


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    pygame.mixer.pre_init(44100, -16, 2, 256)
    pygame.init()
    pygame.joystick.init()

    if pygame.joystick.get_count() == 0:
        print("Error: no joystick/gamepad detected.")
        sys.exit(1)

    joy = pygame.joystick.Joystick(0)
    joy.init()

    print(f"\nController : {joy.get_name()}")
    print(f"Buttons={joy.get_numbuttons()}  Axes={joy.get_numaxes()}  Hats={joy.get_numhats()}\n")
    print("Button index list (adjust BTN_* constants at top of drum.py if needed):")
    for i in range(joy.get_numbuttons()):
        print(f"  [{i:2d}]")
    print()

    banks    = scan_banks()
    bank_idx = 0
    sounds   = load_sounds(banks[bank_idx], SAMPLE_MAP)
    print(f"Kit bank 0: {banks[bank_idx]}  ({len(banks)} bank(s) found)\n")

    seq = Sequencer()
    trigger_state = {AXIS_ZL: False, AXIS_ZR: False}  # track press/release edges

    pygame.display.set_mode((420, 110))
    pygame.display.set_caption("Pocket Drums")

    print("─" * 44)
    print(" ZR          Record toggle")
    print(" ZL          Play / Stop")
    print(" R bumper    Undo last layer")
    print(" L bumper    Tap tempo")
    print(" L3 (click)  Metronome toggle  (4 beats/loop)")
    print(" D↑ / D↓     Kit bank up / down")
    print(" D←          Save loop")
    print(" D→          Load loop")
    print(" Plus        (unassigned — edit BTN_PLUS handler)")
    print("─" * 44)
    print("Ready.\n")

    clock = pygame.time.Clock()

    try:
        while True:
            seq.tick(sounds)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return

                elif event.type == pygame.JOYBUTTONDOWN:
                    btn = event.button
                    print(f"BUTTON {btn}")

                    if   btn == BTN_R:
                        seq.undo()
                    elif btn == BTN_L:
                        seq.tap()
                    elif btn == BTN_L3:
                        seq.metronome = not seq.metronome
                        print(f"Metronome {'ON' if seq.metronome else 'OFF'}")
                    elif btn == BTN_PLUS:
                        pass  # TODO: assign Plus
                    elif btn in FACE_BUTTONS:
                        direction = get_stick_dir(joy)
                        fname = SAMPLE_MAP.get((btn, direction)) \
                             or SAMPLE_MAP.get((btn, "neutral"))
                        if fname:
                            s = sounds.get(fname)
                            if s:
                                s.play()
                            seq.record_hit(fname)

                elif event.type == pygame.JOYAXISMOTION:
                    axis, val = event.axis, event.value
                    print(f"AXIS {axis}  val={val:.3f}")
                    if axis in trigger_state:
                        pressed = val > TRIGGER_THRESHOLD
                        if pressed and not trigger_state[axis]:  # rising edge only
                            if axis == AXIS_ZR:
                                print(f"  ZR → {'start REC' if not seq.recording else 'stop REC'}")
                                seq.toggle_record()
                            elif axis == AXIS_ZL:
                                print(f"  ZL → {'PLAY' if not seq.playing else 'STOP'}")
                                seq.toggle_play()
                        trigger_state[axis] = pressed

                elif event.type == pygame.JOYHATMOTION and event.hat == HAT_DPAD:
                    hx, hy = event.value
                    if hy == 1:         # D-pad up — next bank
                        bank_idx = (bank_idx + 1) % len(banks)
                        sounds = load_sounds(banks[bank_idx], SAMPLE_MAP)
                        print(f"Kit bank {bank_idx}: {banks[bank_idx]}")
                    elif hy == -1:      # D-pad down — prev bank
                        bank_idx = (bank_idx - 1) % len(banks)
                        sounds = load_sounds(banks[bank_idx], SAMPLE_MAP)
                        print(f"Kit bank {bank_idx}: {banks[bank_idx]}")
                    elif hx == -1:      # D-pad left — save
                        seq.save(SAVES_DIR + "loop.json")
                    elif hx == 1:       # D-pad right — load
                        seq.load(SAVES_DIR + "loop.json")

            clock.tick(500)             # 500 Hz → ~2 ms timing resolution

    except KeyboardInterrupt:
        pass
    finally:
        pygame.quit()
        print("\nBye!")


if __name__ == "__main__":
    main()
